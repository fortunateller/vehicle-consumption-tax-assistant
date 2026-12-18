from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
import re

from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel
import xlrd

from .tax import normalized, ORIGINS


KINDS = {"sales": "销售明细", "factory": "厂家车辆资料", "invoices": "开票明细"}
LABELS = {
    "vin": "车架号", "invoice": "机动车发票号", "original_invoice": "原蓝字发票号",
    "series": "车系 / 配置", "model": "车型",
    "price": "实际售价", "order_date": "订单日期",
    "finance": "金融服务费", "registration": "挂牌费", "decoration": "装潢费",
    "invoice_date": "开票日期", "manufacture": "制造日期", "origin": "车辆来源",
    "import_date": "确认的进口日期", "declaration_date": "报关单申报日期",
    "arrival_date": "报关单进口日期", "transaction": "交易类型 / 红蓝票", "invoice_status": "发票状态",
    "capacity": "排量（mL 或带单位）", "liters": "排量（升）", "power": "动力类型", "kind": "计税车型",
    "ocn": "OCN", "certificate_model": "整车型号", "certificate": "合格证号",
}
ALIASES = {
    "vin": ("车架号", "车辆识别码", "车辆识别代号", "VIN", "车辆识别代号(VIN)", "车辆识别代码",
            "车架号(VIN)", "车辆识别码(VIN)", "VIN码", "VIN号", "车架号码"),
    "invoice": ("机动车发票号", "机动车发票号码", "机动车销售统一发票号码", "发票号码",
                "发票号", "数电发票号码", "全电发票号码", "电子发票号码"),
    "original_invoice": ("原发票号码", "原发票号", "原蓝字发票号码", "蓝字发票号码"),
    "series": ("车系", "销售配置", "车款"), "model": ("车型", "车型名称", "车种名称"),
    "price": ("售价（含税）", "含税售价", "含税价", "实际售价", "成交价", "销售价格", "售价", "售价（不含税）"),
    "order_date": ("订单日期", "下单日期"),
    "finance": ("金融服务费", "金融手续费"), "registration": ("挂牌", "挂牌费", "上牌费"),
    "decoration": ("装潢", "装潢费", "装饰配件", "精品费"),
    "invoice_date": ("开票日期", "开票时间", "发票开具日期"),
    "manufacture": ("车辆制造日期", "制造日期", "生产日期", "整车制造日期", "车辆生产日期", "合格证制造日期"),
    "origin": ("车辆来源", "国产/进口", "国产进口", "产地类型"),
    "import_date": ("认定进口日期", "确认进口日期"),
    "declaration_date": ("报关单申报日期", "申报日期"), "arrival_date": ("报关单进口日期", "进口日期"),
    "transaction": ("交易类型", "业务类型", "发票性质", "正负数发票", "红蓝票标志"),
    "invoice_status": ("发票状态",),
    "ocn": ("OCN", "OCN码"), "certificate_model": ("厂牌型号", "整车型号", "车辆型号"),
    "certificate": ("合格证号", "整车出厂合格证编号"),
    "capacity": ("排量", "排量(mL)", "排量ml", "排量(cc)", "发动机排量", "发动机排量(mL)", "实际排量",
                 "实际排量(mL)", "气缸容量", "气缸容量(mL)", "排量(毫升)", "排量(cm³)", "证载排量(mL)"),
    "liters": ("排量(L)", "排量(升)", "发动机排量(L)", "实际排量(L)", "气缸容量(L)"),
    "power": ("动力类型", "能源类型", "燃料种类", "燃料类型", "动力形式", "能源种类"),
    "kind": ("计税车型", "消费税车型", "车辆类别", "车辆类型", "车辆分类", "汽车类别", "消费税税目"),
}
SPECS = ("capacity", "liters", "kind", "power", "ocn", "certificate_model")
VEHICLE_DATES = ("manufacture", "import_date", "declaration_date", "arrival_date")
FIELDS = {
    "sales": ("vin", "invoice", "series", "model", "price", "order_date", "invoice_date",
              "decoration", "finance", "registration", "transaction", "invoice_status", "origin",
              *VEHICLE_DATES, *SPECS),
    "factory": ("vin", *VEHICLE_DATES, "origin", *SPECS, "certificate", "series", "model"),
    "invoices": ("invoice", "invoice_date", "vin", "transaction", "invoice_status", "original_invoice"),
}
REQUIRED = {"sales": ("price",), "factory": ("vin",), "invoices": ("invoice", "invoice_date")}
DATES = {"order_date", "invoice_date", "manufacture", "import_date", "declaration_date", "arrival_date"}
IDENTIFIERS = {"vin", "invoice", "original_invoice", "certificate", "ocn"}


@dataclass(frozen=True)
class Sheet:
    name: str
    rows: list
    epoch: datetime


def read_file(path):
    path = Path(path)
    digest = sha256(path.read_bytes()).hexdigest()
    if path.suffix.lower() == ".xlsx":
        sheets = []
        with (
            path.open("rb") as file,
            path.open("rb") as formula_file,
            closing(load_workbook(file, read_only=True, data_only=True, keep_links=False)) as book,
            closing(load_workbook(formula_file, read_only=True, keep_links=False)) as formulas,
        ):
            for sheet in book.worksheets:
                rows = []
                cells = zip_longest(sheet.iter_rows(), formulas[sheet.title].iter_rows(), fillvalue=())
                for number, (row, formula_row) in enumerate(cells, 1):
                    values = [cell.value for cell in row]
                    for i, (data, raw) in enumerate(zip(row, formula_row)):
                        if data.value is None and raw.data_type == "f":
                            values[i] = "#公式未保存计算值"
                    # Preserve an explicitly displayed leading-zero identifier.
                    for i, cell in enumerate(row):
                        if isinstance(cell.value, int) and re.fullmatch(r"0{2,30}", cell.number_format or ""):
                            values[i] = str(cell.value).zfill(len(cell.number_format))
                    if any(value is not None for value in values):
                        rows.append((number, values))
                if rows:
                    sheets.append(Sheet(sheet.title, rows, book.epoch))
        return digest, sheets
    if path.suffix.lower() != ".xls":
        raise ValueError("请选择 .xls 或 .xlsx 文件")
    book = xlrd.open_workbook(str(path), on_demand=True)
    sheets = []
    try:
        for sheet in book.sheets():
            rows = []
            for number in range(sheet.nrows):
                values = [
                    xlrd.xldate_as_datetime(cell.value, book.datemode) if cell.ctype == xlrd.XL_CELL_DATE
                    else None if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK)
                    else f"#Excel错误{cell.value}" if cell.ctype == xlrd.XL_CELL_ERROR
                    else cell.value
                    for cell in sheet.row(number)
                ]
                if any(value is not None and value != "" for value in values):
                    rows.append((number + 1, values))
            if rows:
                epoch = datetime(1904, 1, 1) if book.datemode else datetime(1899, 12, 30)
                sheets.append(Sheet(sheet.name, rows, epoch))
    finally:
        book.release_resources()
    return digest, sheets


def signature(headers):
    return sha256("\x1f".join(normalized(v) for v in headers).encode()).hexdigest()


def suggest(headers, kind):
    names = [normalized(value).strip("*:") for value in headers]
    mapping = {}
    for field in FIELDS[kind]:
        matches = [
            index for index, name in enumerate(names)
            if name in {normalized(alias) for alias in ALIASES[field]}
        ]
        if len(matches) == 1:
            mapping[field] = matches[0]
    if kind == "factory" and names.count("车种名称") == 1 and names.count("车型") == 1:
        mapping["model"] = names.index("车种名称")
        if "车系" not in names and "销售配置" not in names:
            mapping["series"] = names.index("车型")
    return mapping


def valid_mapping(kind, mapping):
    if not all(field in mapping for field in REQUIRED[kind]):
        return False
    if kind == "sales" and not ("vin" in mapping or "invoice" in mapping):
        return False
    if kind == "factory" and not (
        "manufacture" in mapping or "import_date" in mapping
        or {"declaration_date", "arrival_date"} <= mapping.keys()
        or any(key in mapping for key in ("capacity", "liters", "power", "kind"))
    ):
        return False
    return len(set(mapping.values())) == len(mapping)


def detect(sheet, saved):
    options = []
    for row, headers in sheet.rows[:40]:
        if signature(headers) in saved:
            kind, mapping = saved[signature(headers)]
            if valid_mapping(kind, mapping):
                mapping = dict(mapping)
                extras = suggest(headers, kind)
                for key, col in extras.items():
                    if key in (*SPECS, *VEHICLE_DATES, "invoice_date") and key not in mapping and col not in mapping.values():
                        mapping[key] = col
                names = [normalized(v) for v in headers]
                if (kind == "factory" and "model" not in mapping and "车种名称" in names
                        and "车型" in names and "车款" in names and mapping.get("series") == names.index("车款")
                        and all(k in extras and extras[k] not in mapping.values() for k in ("model", "series"))):
                    mapping.update({k: extras[k] for k in ("model", "series")})
                return row, kind, mapping
        for kind in KINDS:
            mapping = suggest(headers, kind)
            if valid_mapping(kind, mapping):
                # An invoice sheet can also contain a price and vehicle parameters.
                if kind == "sales" and {"invoice", "invoice_date"} <= mapping.keys() and not (
                    {"order_date", "decoration", "finance", "registration", "series"} & mapping.keys()
                    or "售价" in str(headers[mapping["price"]])
                ):
                    continue
                options.append((len(mapping), row, kind, mapping))
    if not options:
        return None
    _, row, kind, mapping = max(options, key=lambda item: (item[2] == "sales", item[2] == "invoices",
                                                          item[0], -item[1]))
    return row, kind, mapping


def date_text(value, epoch):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)) and 20000 <= value < 90000:
        return from_excel(value, epoch).date().isoformat()
    value = str(value).strip()
    match = re.fullmatch(r"(\d{4})[-/.年]?(\d{1,2})[-/.月]?(\d{1,2})(?:日)?(?:[ T].*)?", value)
    if match:
        try:
            return date(*(int(part) for part in match.groups())).isoformat()
        except ValueError:
            pass
    return value


def transaction_label(value):
    if not value:
        return ""
    if value in ("未红冲", "未冲红", "蓝字发票", "正常发票", "已开票"):
        return "retail"
    if any(word in value for word in ("红", "负数", "退车", "退货", "作废", "冲销")):
        return "red"
    if "二手" in value:
        return "used"
    if any(word in value for word in ("自用", "试驾")):
        return "self"
    if any(word in value for word in ("批发", "非零售", "出口")):
        return "other"
    if value in ("蓝字", "蓝票", "正数", "正常", "零售", "有效", "已开具", "新车", "正常新车首次零售"):
        return "retail"
    return value


def origin_label(value):
    if value in ORIGINS:
        return value
    if any(word in value for word in ("优惠", "免税", "特殊", "跨境", "个人自用")):
        return "special"
    if "进口" in value:
        return "import"
    if "国产" in value or value == "中国":
        return "domestic"
    return value


def parse_rows(sheet, header, kind, mapping):
    records = []
    for number, cells in sheet.rows:
        if number <= header:
            continue
        if any(normalized(cell) in ("合计", "总计", "小计") for cell in cells[:4]):
            continue
        raw = {key: cells[index] if index < len(cells) else None for key, index in mapping.items()}
        keys = {"sales": ("vin", "invoice", "price"), "factory": ("vin",), "invoices": ("invoice", "invoice_date")}[kind]
        if not any(raw.get(key) is not None and raw.get(key) != "" for key in keys):
            continue
        data = {}
        errors = []
        for key, value in raw.items():
            if value is None or value == "":
                continue
            if key in DATES:
                data[key] = date_text(value, sheet.epoch)
            elif key in IDENTIFIERS:
                if isinstance(value, (int, float)) and abs(value) >= 10**15:
                    errors.append(f"{LABELS[key]}以超过15位的数字保存，请按文本重新导出")
                data[key] = normalized(str(int(value)) if isinstance(value, float) and value.is_integer() else value)
            elif isinstance(value, (float, int, Decimal)):
                data[key] = str(value)
            else:
                data[key] = str(value).strip()
        if "origin" in data:
            data["origin"] = origin_label(data["origin"])
        transaction = transaction_label(data.get("transaction", ""))
        invoice_status = transaction_label(data.pop("invoice_status", ""))
        if invoice_status and (invoice_status != "retail" or not transaction):
            transaction = invoice_status if transaction != "red" else transaction
        if transaction:
            data["transaction"] = transaction
        if data.get("declaration_date") and data.get("arrival_date") and not data.get("import_date"):
            try:
                data["import_date"] = max(
                    date.fromisoformat(data["declaration_date"]), date.fromisoformat(data["arrival_date"])
                ).isoformat()
                data.setdefault("origin", "import")
            except ValueError:
                pass
        if data.get("import_date"):
            data.setdefault("origin", "import")
        if errors:
            data["input_issue"] = "；".join(errors)
        if data:
            records.append((number, data))
    return records
