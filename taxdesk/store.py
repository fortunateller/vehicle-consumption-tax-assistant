from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import InvalidOperation
import json
import sqlite3

from .tax import Result, as_date, calculate, decimal, model_key, month_bounds, normalized, valid_vin
from .profiles import VehicleCatalog
from .workbooks import SPECS, parse_rows, signature


def serialized(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Source:
    id: int
    file: str
    sheet: str
    row: int
    period: str
    data: dict
    period_confirmed: bool = False

    @property
    def label(self):
        return f"{self.file} / {self.sheet} / 第{self.row}行"


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS imports(
                id INTEGER PRIMARY KEY, digest TEXT NOT NULL, file TEXT NOT NULL,
                sheet TEXT NOT NULL, kind TEXT NOT NULL, period TEXT NOT NULL, header INTEGER NOT NULL,
                mapping TEXT NOT NULL, added TEXT NOT NULL, period_confirmed INTEGER NOT NULL DEFAULT 0,
                UNIQUE(digest, sheet)
            );
            CREATE TABLE IF NOT EXISTS rows(
                id INTEGER PRIMARY KEY AUTOINCREMENT, import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
                src_row INTEGER NOT NULL, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mappings(
                signature TEXT PRIMARY KEY, kind TEXT NOT NULL, columns TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS profiles(key TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS overrides(key TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS history(
                id INTEGER PRIMARY KEY, period TEXT NOT NULL, exported TEXT NOT NULL, file TEXT NOT NULL,
                version TEXT NOT NULL, total TEXT NOT NULL, pending INTEGER NOT NULL
            );
        """)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in self.db.execute("PRAGMA table_info(imports)")}
            if "period_confirmed" not in columns:
                self.db.execute("ALTER TABLE imports ADD COLUMN period_confirmed INTEGER NOT NULL DEFAULT 0")

    def close(self):
        self.db.close()

    def insert_sheet(self, digest, filename, sheet, header, kind, mapping, period, *, confirm_period=False):
        records = parse_rows(sheet, header, kind, mapping)
        columns = dict(sheet.rows)[header]
        if not records:
            raise ValueError("选定的表头下没有可导入的明细")
        confirmed = kind == "sales" and confirm_period
        if confirmed and not month_bounds(period):
            raise ValueError("请选择有效的税款所属月")
        with self.db:
            cursor = self.db.execute("""
                INSERT OR IGNORE INTO imports(digest,file,sheet,kind,period,header,mapping,added,period_confirmed)
                VALUES(?,?,?,?,?,?,?,?,?)
            """, (digest, filename, sheet.name, kind, period, header, serialized(mapping), now(), confirmed))
            if cursor.rowcount == 0:
                if confirmed:
                    self.db.execute("""
                        UPDATE imports SET period=?,period_confirmed=1
                        WHERE digest=? AND sheet=? AND kind='sales' AND period_confirmed=0
                    """, (period, digest, sheet.name))
                return None
            self.db.executemany(
                "INSERT INTO rows(import_id,src_row,payload) VALUES(?,?,?)",
                [(cursor.lastrowid, number, serialized(data)) for number, data in records],
            )
            self.db.execute("""
                INSERT INTO mappings VALUES(?,?,?)
                ON CONFLICT(signature) DO UPDATE SET kind=excluded.kind,columns=excluded.columns
            """, (signature(columns), kind, serialized(mapping)))
        return len(records)

    def remove_import(self, import_id):
        with self.db:
            self.db.execute("DELETE FROM imports WHERE id=?", (import_id,))

    def confirm_sales_period(self, import_id, period):
        if not month_bounds(period):
            raise ValueError("请选择有效的税款所属月")
        with self.db:
            self.db.execute(
                "UPDATE imports SET period=?,period_confirmed=1 WHERE id=? AND kind='sales'",
                (period, import_id),
            )

    def has_imported(self, digest):
        return self.db.execute("SELECT 1 FROM imports WHERE digest=? LIMIT 1", (digest,)).fetchone() is not None

    def mappings(self):
        return {
            row["signature"]: (row["kind"], json.loads(row["columns"]))
            for row in self.db.execute("SELECT * FROM mappings")
        }

    def imports(self):
        return list(self.db.execute("""
            SELECT imports.*, COUNT(rows.id) AS entries FROM imports
            LEFT JOIN rows ON rows.import_id=imports.id GROUP BY imports.id ORDER BY imports.id DESC
        """))

    def setting(self, key, default=None):
        row = self.db.execute("SELECT payload FROM preferences WHERE key=?", (key,)).fetchone()
        return json.loads(row["payload"]) if row else default

    def set_setting(self, key, payload):
        with self.db:
            self.db.execute("REPLACE INTO preferences VALUES(?,?)", (key, serialized(payload)))

    def profiles(self):
        return {
            row["key"]: json.loads(row["payload"])
            for row in self.db.execute("SELECT * FROM profiles")
        }

    def save_profile(self, profile):
        key = model_key(profile["series"], profile["model"])
        with self.db:
            self.db.execute("REPLACE INTO profiles VALUES(?,?)", (key, serialized(profile)))

    def use_default_profile(self, series, model):
        with self.db:
            self.db.execute("DELETE FROM profiles WHERE key=?", (model_key(series, model),))

    def save_override(self, key, data):
        with self.db:
            self.db.execute("REPLACE INTO overrides VALUES(?,?)", (key, serialized(data)))

    def log_export(self, period, file, version, amount, pending):
        with self.db:
            self.db.execute(
                "INSERT INTO history(period,exported,file,version,total,pending) VALUES(?,?,?,?,?,?)",
                (period, now(), file, version, str(amount), pending),
            )

    def history(self):
        return list(self.db.execute("SELECT * FROM history ORDER BY id DESC"))

    def records(self):
        result = defaultdict(list)
        for row in self.db.execute("""
            SELECT rows.id, file, sheet, src_row, period, payload, kind, period_confirmed
            FROM rows JOIN imports ON imports.id=rows.import_id ORDER BY rows.id
        """):
            result[row["kind"]].append(Source(
                row["id"], row["file"], row["sheet"], row["src_row"], row["period"], json.loads(row["payload"]),
                bool(row["period_confirmed"]),
            ))
        return result

    def results(self):
        overrides = {
            row["key"]: json.loads(row["payload"])
            for row in self.db.execute("SELECT * FROM overrides")
        }
        return match_and_calculate(self.records(), self.profiles(), overrides, self.setting("fees", {}))


def grouped(records, field):
    groups = defaultdict(list)
    for source in records:
        key = source.data.get(field)
        if key:
            groups[key].append(source)
    return groups


def compare(data, field):
    value = data.get(field, "")
    if field in ("price", "finance", "registration", "decoration"):
        try:
            return decimal(value or "0")
        except InvalidOperation:
            pass
    return normalized(value)


def pick(rows, explicit, fields):
    if explicit is not None:
        return next((row for row in rows if row.id == explicit), None)
    if not rows:
        return None
    for field in fields:
        # A missing optional description can be supplemented. Blank fee cells mean zero.
        values = {
            compare(row.data, field) for row in rows
            if row.data.get(field, "") != "" or field in ("finance", "registration", "decoration")
        }
        if len(values) > 1:
            return None
    return max(rows, key=lambda source: sum(bool(source.data.get(field)) for field in fields))


def merge_fields(rows, preferred, explicit):
    if not preferred:
        return {}
    if explicit is not None:
        return dict(preferred.data)
    data = {}
    for source in rows:
        data.update(source.data)
    data.update(preferred.data)
    return data


def assign_period(result, candidates, source, manual, invoice_date):
    edit = result.override
    confirmed = [row for row in candidates if row.period_confirmed]
    if source and source.period_confirmed:
        result.batch_period = source.period
    elif confirmed:
        result.batch_period = confirmed[0].period
    manual_month = manual.isoformat()[:7] if manual else ""
    invoice_month = invoice_date.isoformat()[:7] if invoice_date else ""
    if edit.get("period"):
        result.period, result.period_basis = edit["period"], "单笔确认"
    elif result.batch_period:
        result.period, result.period_basis = result.batch_period, "批次确认"
        if not edit.get("sale_source") and len({row.period for row in confirmed}) > 1:
            result.issue.append("同一销售的多个批次确认了不同所属月，请单笔确认")
    elif manual_month:
        result.period, result.period_basis = manual_month, "单笔确认日期"
    elif invoice_month:
        result.period, result.period_basis = invoice_month, "历史开票日期"
    else:
        result.period_basis = "待确认"
        result.issue.append("请在导入记录中确认销售批次的税款所属月")

    if manual and manual_month != result.period:
        result.issue.append("确认的纳税义务日期与税款所属月不一致")
    elif manual:
        result.liability_date = manual.isoformat()
    elif invoice_date and invoice_month == result.period:
        result.liability_date = invoice_date.isoformat()
    if invoice_date:
        result.invoice_date = invoice_date.isoformat()
        verified = edit.get("checked_invoice_month") == [result.invoice_date, result.period]
        if invoice_month != result.period and not verified:
            result.issue.append(f"开票月 {invoice_month} 与税款所属月 {result.period} 不一致，请单笔核对")


def match_and_calculate(records, profiles, overrides, settings):
    sales = defaultdict(list)
    for source in records["sales"]:
        invoice = source.data.get("invoice")
        key = "invoice:" + invoice if invoice else f"row:{source.id}"
        sales[key].append(source)
    invoices = grouped(records["invoices"], "invoice")
    by_vin = grouped(records["invoices"], "vin")
    catalog = VehicleCatalog(profiles, records["factory"])
    red_invoices = grouped(
        (row for row in records["invoices"] if row.data.get("transaction") == "red"), "original_invoice",
    )
    factories = grouped(records["factory"], "vin")
    factory_fields = ("manufacture", "origin", "import_date", "certificate", *SPECS)
    sale_fields = ("vin", "series", "model", "price", "finance", "registration", "decoration", "transaction", "origin",
                   "manufacture", "import_date", "invoice_date", *SPECS)
    invoice_fields = ("invoice_date", "vin", "transaction")
    results = []
    sold_invoices = defaultdict(set)
    sold_numbers = defaultdict(set)
    selections = []
    for key, candidates in sales.items():
        edit = overrides.get(key, {})
        source = pick(candidates, edit.get("sale_source"), sale_fields)
        sale = merge_fields(candidates, source, edit.get("sale_source"))
        if not source:
            sale = dict(candidates[0].data)
        sale.update(edit.get("identifiers", {}))
        # Only fill missing identifiers from unambiguous blue invoices.
        from_invoice = ""
        if not sale.get("invoice") and valid_vin(sale.get("vin", "")):
            options = by_vin.get(sale["vin"], [])
            field = "invoice"
        elif sale.get("invoice") and not sale.get("vin"):
            options = invoices.get(sale["invoice"], [])
            field = "vin"
        else:
            options = []
        if options and all(not row.data.get("input_issue") and
                           row.data.get("transaction", "") in ("", "retail") for row in options):
            values = {row.data.get(field) for row in options}
            if len(values) == 1 and all(values):
                value = values.pop()
                if field == "invoice" or valid_vin(value):
                    sale[field] = value
                    from_invoice = "开票明细补全" + ("车架号" if field == "vin" else "发票号")
        if sale.get("vin") and sale.get("invoice"):
            sold_invoices[sale["vin"]].add(sale["invoice"])
            sold_numbers[sale["invoice"]].add(key)
        selections.append((key, candidates, edit, source, sale, from_invoice))
    for key, candidates, edit, source, sale, from_invoice in selections:
        vin, number = sale.get("vin", ""), sale.get("invoice", "")
        invoice_rows = invoices[number]
        factory_rows = factories[vin]
        invoice_source = pick(invoice_rows, edit.get("invoice_source"), invoice_fields)
        factory_source = pick(factory_rows, edit.get("factory_source"), factory_fields)
        invoice = merge_fields(invoice_rows, invoice_source, edit.get("invoice_source"))
        factory = merge_fields(factory_rows, factory_source, edit.get("factory_source"))
        for field in ("model", "series"):
            if not sale.get(field) and factory.get(field):
                sale[field] = factory[field]
        selected = {"sales": source, "invoices": invoice_source, "factory": factory_source}
        related_red = [row for row in red_invoices[number] if row not in invoice_rows]
        result = Result(key, candidates[0].period, sale, {
            "sales": candidates, "invoices": invoice_rows + related_red, "factory": factory_rows, "selected": selected,
        }, edit)
        result.identifier_basis = from_invoice
        result.red_review = bool(related_red)
        invoice_mismatch = invoice.get("vin") and invoice["vin"] != vin
        invoice_date = None if invoice_mismatch or invoice.get("input_issue") else as_date(invoice.get("invoice_date"))
        sale_date = as_date(sale.get("invoice_date"))
        if not invoice_rows:
            invoice_date = sale_date
        elif invoice_date and sale_date and invoice_date != sale_date and not edit.get("invoice_source"):
            result.issue.append("销售表与开票明细的开票日期不一致，请在匹配来源中核实并选择开票记录")
            invoice_date = None
        assign_period(result, candidates, source, as_date(edit.get("liability_date")), invoice_date)
        if not source:
            result.issue.append("同一发票号匹配到多条不一致的销售记录，请选择正确记录")
        if not number:
            result.issue.append("缺少机动车发票号")
        if not valid_vin(vin):
            result.issue.append("车架号缺失或格式无效，应为17位")
        if len(sold_invoices[vin]) > 1:
            result.issue.append("同一车架号对应多个销售发票号，请核查重复销售、退车或红冲")
        if len(sold_numbers[number]) > 1:
            result.issue.append("更正后与另一条销售使用同一发票号，请核对原始资料")
        if invoice_rows and not invoice_source:
            result.issue.append("发票号匹配到多条不一致的开票记录，请选择正确记录")
        if invoice_mismatch:
            result.issue.append("开票明细与销售明细的车架号不一致")
        for data in (sale, invoice, factory):
            if data.get("input_issue"):
                result.issue.append(data["input_issue"])
        if sale.get("transaction") not in ("", None, "retail", "red") and edit.get("transaction") == "retail":
            result.issue.append("原销售记录含特殊交易标记，请核对数据来源")

        profile = catalog.resolve(sale, factory)
        if edit.get("vehicle"):
            profile = dict(edit["vehicle"], basis="单笔核实")
        if factory_rows and not factory_source and any(
                row.data.get(field) for row in factory_rows for field in ("capacity", "liters", "power", "kind")):
            profile["conflict"] = "厂家资料有多条不一致的车辆记录，请选择正确记录"
        factory_error = "厂家资料有多条不一致的车辆记录，请选择正确记录" if factory_rows and not factory_source else ""
        for field in ("manufacture", "import_date"):
            if sale.get(field) and not factory.get(field):
                factory[field] = sale[field]
            elif (sale.get(field) and factory[field] != sale[field] and not edit.get(field)
                  and result.period >= "2027-01"):
                caption = "制造日期" if field == "manufacture" else "进口日期"
                result.issue.append(f"销售表与厂家资料的{caption}不一致，请核实后补录")
        if (sale.get("origin") and factory.get("origin") and sale["origin"] != factory["origin"]
                and not edit.get("origin") and result.period >= "2027-01"):
            result.issue.append("销售表与厂家资料的车辆来源不一致，请核实国产或进口")
        results.append(calculate(result, invoice, factory, profile, settings, factory_error))
    return results
