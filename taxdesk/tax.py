from calendar import monthrange
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
import unicodedata


VERSION = "2026.12.18.2"
FIRST_POLICY = date(2016, 12, 1)
REFORM = date(2027, 1, 1)
LUXURY_UPDATE = date(2025, 7, 20)
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
LUXURY_RATE = Decimal("0.10")
POLICY = {
    "2026年第31号公告": "https://hainan.chinatax.gov.cn/xxgk_6_1/14168973.html",
    "2025年第3号公告": "https://szs.mof.gov.cn/zhengcefabu/202507/t20250717_3968027.htm",
    "财税〔2016〕129号": "https://hainan.chinatax.gov.cn/gzcy_2_4/01160419.html",
}
NEW_POLICY = "2026年第31号公告"
VAT = {"price": "13", "decoration": "13", "finance": "6", "registration": "6"}
CHARGES = {
    "price": "车款", "decoration": "装潢", "finance": "金融服务费", "registration": "挂牌费",
}
CLASS_NAMES = {"passenger": "乘用车", "bus": "中轻型商用客车", "outside": "其他车辆"}
ORIGINS = {"domestic": "国产", "import": "一般进口", "special": "特殊进口"}
TRANSACTIONS = {
    "retail": "正常新车首次零售", "red": "红冲或退车", "used": "二手车",
    "self": "试驾或其他自用", "other": "其他非正常零售",
}
BRACKETS = (
    (1000, "≤1.0 L", "0.01"), (1500, "1.0–1.5 L", "0.03"), (2000, "1.5–2.0 L", "0.05"),
    (2500, "2.0–2.5 L", "0.09"), (3000, "2.5–3.0 L", "0.12"),
    (4000, "3.0–4.0 L", "0.25"), (None, ">4.0 L", "0.40"),
)

# Configuration names shown at initial setup.
MODEL_NAMES = (
    ("2.0T PRM+ 2WD 6P E", "第五代胜达"),
    ("1.5T LUX 8AT2", "第五代 途胜L"),
    ("1.5 GLX 8AT", "第十一代索纳塔"),
    ("1.5L CVT GLX", "第七代伊兰特"),
    ("1.5T LUX", "KU 20"),
    ("620 MAX+ EXT V2", "艾尼氪V"),
    ("540 MAX STD", "艾尼氪V"),
    ("1.5T GLX N Line 8AT2", "第五代 途胜L"),
    ("520 MAX+ STD V2", "艾尼氪V"),
    ("1.5L CVT LUX", "第七代伊兰特"),
    ("1.5T GLX 8AT2", "第五代 途胜L"),
    ("1.5 GLS 8AT", "第十一代索纳塔"),
)


def normalized(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))).upper()


def model_key(series, model):
    return normalized(series) + "|" + normalized(model)


def standard_profile(series, model):
    name = normalized(model)
    result = {"series": series or "", "model": model or ""}
    if name == "艾尼氪V":
        return dict(result, kind="passenger", power="electric", cc=0, basis="本店纯电车型")
    # The store's series labels are nominal litres, never certificate measurements.
    known = name in {"第五代胜达", "第五代途胜L", "第七代伊兰特", "第十代索纳塔", "第十一代索纳塔",
                     "库斯途", "KU20", "沐飒"}
    if known:
        result["kind"] = "passenger"
    nominal_ml = series_cc(series)
    if nominal_ml:
        result.update(power="engine", nominal_cc=nominal_ml, basis="车系标识")
    return result if known or nominal_ml else {}


def series_cc(series):
    text = unicodedata.normalize("NFKC", str(series or "")).upper().strip()
    text = next((s.upper() for s, _ in MODEL_NAMES if normalized(s) == normalized(text)), text)
    markers = re.findall(r"(?<![\d.])([0-6]\.\d)\s*(?:T(?:GDI)?|L|升)(?![A-Z])", text)
    front = re.match(r"^([0-6]\.\d)(?=\s|$)", text)
    if front:
        markers.append(front[1])
    if len(set(markers)) != 1 or any(word in text for word in ("纯电", "BEV", "无排量")):
        return None
    value = int(Decimal(markers[0]) * 1000)
    return value if value >= 500 else None


def engine_size(profile):
    return profile.get("cc", profile.get("nominal_cc"))


def profile_ready(profile):
    return profile.get("kind") == "outside" or (
        profile.get("kind") in ("passenger", "bus") and engine_size(profile) is not None
        and not profile.get("conflict")
    )


def displacement(profile):
    if "cc" in profile:
        return "无排量" if profile["cc"] == 0 else f"{profile['cc']} mL"
    if profile.get("nominal_cc"):
        return f"{profile['nominal_cc'] / 1000:.1f} L（标称）"
    return "—"


def as_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def month_bounds(period):
    first = as_date(period + "-01")
    if first and period == first.isoformat()[:7]:
        return first, first.replace(day=monthrange(first.year, first.month)[1])
    return None


def rounded(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def decimal(value):
    amount = Decimal(str(value).replace(",", "").strip())
    if not amount.is_finite():
        raise InvalidOperation
    return amount


def cash(value):
    return "—" if value is None else f"{value:,.2f}"


def rate_label(value):
    return "—" if value is None else f"{value * 100:g}%"


def valid_vin(vin):
    return bool(re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin))


def nominal(series):
    value = series_cc(series)
    return f"{value / 1000:.1f} L（车系标识）" if value else ""


@dataclass(frozen=True)
class Charge:
    title: str
    amount: Decimal
    vat: Decimal
    gross: bool
    included: bool
    net: Decimal


@dataclass(frozen=True)
class TaxLine:
    name: str
    rate: Decimal
    base: Decimal

    @property
    def amount(self):
        return rounded(self.rate * self.base)


@dataclass
class Result:
    key: str
    period: str
    sale: dict
    sources: dict
    override: dict
    issue: list[str] = field(default_factory=list)
    batch_period: str = ""
    period_basis: str = ""
    identifier_basis: str = ""
    import_date: str = ""
    invoice_date: str = ""
    liability_date: str = ""
    manufacture: str = ""
    origin: str = ""
    vehicle: dict = field(default_factory=dict)
    charges: list[Charge] = field(default_factory=list)
    base: Decimal | None = None
    threshold: Decimal | None = None
    lines: list[TaxLine] = field(default_factory=list)
    reason: str = ""
    policy: str = ""
    red_review: bool = False
    special_confirmed: bool = False

    @property
    def status(self):
        if self.issue:
            return "待复核"
        if self.special_confirmed:
            return "已确认另行处理"
        return "应纳税" if self.lines else "无需缴纳"

    @property
    def amount(self):
        return None if self.issue or self.special_confirmed else sum((line.amount for line in self.lines), ZERO)


def calculate(result, invoice, factory, profile, settings, factory_error):
    sale, edit = result.sale, result.override
    result.vehicle = profile or {}
    result.manufacture = edit.get("manufacture") or factory.get("manufacture", "")
    result.import_date = edit.get("import_date") or factory.get("import_date", "")
    result.origin = edit.get("origin") or factory.get("origin", "") or sale.get("origin", "")
    if not result.origin and valid_vin(sale.get("vin", "")) and sale["vin"].startswith("L"):
        result.origin = "domestic"
    transaction = edit.get("transaction") or sale.get("transaction") or "retail"
    invoice_type = invoice.get("transaction", "")
    try:
        negative_sale = decimal(sale.get("price") or "0") < 0
    except InvalidOperation:
        negative_sale = False
    result.red_review = result.red_review or negative_sale or "red" in (sale.get("transaction"), transaction, invoice_type)
    if result.red_review:
        result.special_confirmed = bool(edit.get("confirm_red"))
        result.reason = "红冲或退车已核对，另行处理" if result.special_confirmed else ""
        if not result.special_confirmed:
            result.issue.append("涉及红冲或退车，请单笔核对")
    if invoice_type and invoice_type not in ("retail", "red"):
        result.issue.append(TRANSACTIONS.get(invoice_type, "发票状态需核对"))
    if transaction not in ("retail", "red"):
        label = TRANSACTIONS.get(transaction, "交易类型需核对")
        if label not in result.issue:
            result.issue.append(label)
    if result.origin == "special":
        result.issue.append("特殊进口业务需人工核对")
    if result.red_review:
        return result

    for name, label in CHARGES.items():
        rule = settings.get(name, {})
        changed = edit.get("charges", {}).get(name, {})
        try:
            raw_amount = changed.get("amount", sale.get(name, ""))
            amount = rounded(decimal(raw_amount or "0"))
            vat = decimal(changed.get("vat", rule.get("vat", VAT[name]))) / 100
            if not ZERO <= amount <= Decimal("99999999999.99") or not ZERO <= vat <= 1:
                raise InvalidOperation
            if name == "price" and amount == ZERO:
                raise InvalidOperation
        except InvalidOperation:
            result.issue.append(f"{label}金额或增值税率无效")
            continue
        gross = changed.get("gross", rule.get("gross", True))
        included = name == "price" or changed.get("included", rule.get("included", True))
        net = rounded(amount / (1 + vat)) if gross else amount
        result.charges.append(Charge(label, amount, vat, gross, included, net))

    if len(result.charges) != len(CHARGES):
        return result
    result.base = sum((charge.net for charge in result.charges if charge.included), ZERO)
    bounds = month_bounds(result.period)
    if not bounds or result.issue:
        return result
    first, last = bounds
    day = as_date(result.liability_date)
    if (day or first) < FIRST_POLICY:
        result.issue.append("销售日期早于本软件覆盖的政策期间")
        return result
    if day:
        return apply_policy(result, factory, factory_error, day, day)
    if first < LUXURY_UPDATE <= last:
        # Only sales whose results can change need a day in July 2025.
        return calculate_midmonth(result, factory, factory_error, first, last)
    return apply_policy(result, factory, factory_error, first, last)


def calculate_midmonth(result, factory, factory_error, first, last):
    earlier = apply_policy(replace(result, issue=[], lines=[]), factory, factory_error, first, last)
    later = apply_policy(replace(result, issue=[], lines=[]), factory, factory_error, last, last)
    if (earlier.issue, earlier.lines) != (later.issue, later.lines):
        result.issue.append("2025-07-20起超豪华车政策调整，请核对该笔纳税义务日期")
        return result
    later.reason += "（当月政策调整前后结果一致）" if later.reason else ""
    return later


def apply_policy(result, factory, factory_error, date_of_tax, latest_possible_date):
    edit = result.override
    result.policy = NEW_POLICY if date_of_tax >= REFORM else (
        "2025年第3号公告" if date_of_tax >= LUXURY_UPDATE else "财税〔2016〕129号"
    )
    result.threshold = Decimal(900000 if date_of_tax >= LUXURY_UPDATE else 1300000)
    price = result.charges[0].net
    luxury = result.base >= result.threshold
    if price < result.threshold <= result.base:
        decision = edit.get("luxury", "")
        if decision not in ("yes", "no"):
            result.issue.append("购车相关费用使金额跨过超豪华门槛，请确认零售价格认定")
            return result
        luxury = decision == "yes"

    kind = result.vehicle.get("kind")
    cc = engine_size(result.vehicle)
    conflict = result.vehicle.get("conflict")
    if kind in ("passenger", "bus") and cc == 0 and not luxury and not conflict:
        result.reason = "无气缸容量且低于超豪华小汽车门槛"
        return result
    if date_of_tax >= REFORM:
        if result.origin == "domestic":
            if factory_error and not edit.get("manufacture"):
                result.issue.append(factory_error)
            boundary = as_date(result.manufacture)
            if boundary is None and not any("制造日期" in item for item in result.issue):
                result.issue.append("缺少厂家制造日期，请导入已售车辆资料或按合格证补录")
        elif result.origin == "import":
            if factory_error and not edit.get("import_date"):
                result.issue.append(factory_error)
            boundary = as_date(result.import_date)
            if boundary is None:
                result.issue.append("缺少按报关资料确认的进口日期")
        else:
            result.issue.append("请确认国产、一般进口或特殊进口")
            boundary = None
        if boundary and boundary > latest_possible_date:
            result.issue.append("制造或进口日期晚于纳税义务日期或所属月月末")
        if result.issue:
            return result
        if boundary < REFORM:
            if luxury and kind != "outside":
                result.issue.append("跨年超豪华库存车，请结合旧环节完税凭证复核")
            else:
                result.reason = "改革前制造或进口的普通库存车，本店零售不再征收"
            return result
    elif not luxury:
        result.reason = "2027年以前的普通新车，本店零售环节无需缴纳"
        return result

    if conflict:
        result.issue.append(conflict)
        return result
    if kind == "outside":
        result.reason = "确认的车辆类别不在小汽车消费税征收范围"
        return result
    if kind not in ("passenger", "bus") or cc is None:
        missing = []
        if not kind:
            missing.append("计税车型")
        if cc is None:
            missing.append("动力或合格证排量")
        result.issue.append("新车型待确认，请补充" + "、".join(missing))
        return result

    if date_of_tax >= REFORM and cc > 0:
        if kind == "passenger":
            _, bracket, rate = next(item for item in BRACKETS if item[0] is None or cc <= item[0])
            result.lines.append(TaxLine(f"乘用车（{bracket}）", Decimal(rate), result.base))
        else:
            result.lines.append(TaxLine("中轻型商用客车", Decimal("0.05"), result.base))
    if luxury:
        if cc == 0 and date_of_tax < LUXURY_UPDATE:
            result.issue.append("2025年7月20日前的无排量超豪华车，请核对历史政策")
            return result
        result.lines.append(TaxLine("超豪华小汽车", LUXURY_RATE, result.base))
    if result.lines:
        result.reason = "正常首次零售，按不含增值税计税金额计算"
    return result


def subtotals(results):
    groups = {}
    for result in results:
        if result.issue:
            continue
        for line in result.lines:
            key = line.name, line.rate
            count, base = groups.get(key, (0, ZERO))
            groups[key] = count + 1, base + line.base
    return [
        (name, rate, count, base, rounded(rate * base))
        for (name, rate), (count, base) in groups.items()
    ]
