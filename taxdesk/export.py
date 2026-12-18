from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .tax import CLASS_NAMES, ORIGINS, POLICY, VERSION, ZERO, displacement, subtotals


DETAIL_HEADERS = (
    "状态", "车架号", "机动车发票号", "车系", "车型", "订单日期", "开票日期", "纳税义务日期",
    "制造日期", "车辆来源", "计税车型", "排量（mL）", "车款原金额", "车款不含税金额",
    "装潢计入金额", "金融费计入金额", "挂牌费计入金额", "计税金额", "基础税率", "加征税率",
    "基础税额", "加征税额", "逐车税额", "判断依据", "政策", "销售来源", "开票来源", "厂家来源", "更正备注",
    "各项收费及换算口径", "批次确认所属月", "本笔税款所属月", "所属月依据",
    "车型识别依据", "排量取值", "标识补全来源", "进口日期",
)
MONEY = '#,##0.00;[Red](#,##0.00);0.00'


def append(sheet, values):
    sheet.append(list(values))
    for cell in sheet[sheet.max_row]:
        # Excel identifiers and user-controlled text are values, including strings starting with "=".
        if cell.data_type == "f":
            cell.data_type = "s"


def source_text(result, kind):
    source = result.sources["selected"].get(kind)
    if (kind == "invoices" and result.red_review) or (
            len(result.sources[kind]) > 1 and not result.override.get(
                {"sales": "sale_source", "invoices": "invoice_source", "factory": "factory_source"}[kind])):
        return "；".join(row.label for row in result.sources[kind])
    return source.label if source else "；".join(row.label for row in result.sources[kind])


def detail_row(result):
    sale = result.sale
    charges = {charge.title: charge for charge in result.charges}
    base_line = next((line for line in result.lines if line.name != "超豪华小汽车"), None)
    luxury_line = next((line for line in result.lines if line.name == "超豪华小汽车"), None)
    editable_note = result.override.get("note", "")
    fee_by_name = {charge.title: charge.net if charge.included else ZERO for charge in result.charges}
    breakdown = "；".join(
        f"{charge.title} {charge.amount} 元"
        + (f"含增值税 {charge.vat:.0%}" if charge.gross else "（不含增值税）")
        + ("" if charge.included else "，未计入")
        for charge in result.charges
    )
    return (
        result.status, sale.get("vin"), sale.get("invoice"), sale.get("series"), sale.get("model"),
        sale.get("order_date"), result.invoice_date or None, result.liability_date or None, result.manufacture,
        ORIGINS.get(result.origin, result.origin), CLASS_NAMES.get(result.vehicle.get("kind")),
        result.vehicle.get("cc"), charges["车款"].amount if "车款" in charges else None,
        charges["车款"].net if "车款" in charges else None,
        *(fee_by_name.get(name) for name in ("装潢", "金融服务费", "挂牌费")),
        result.base, base_line.rate if base_line else None, luxury_line.rate if luxury_line else None,
        base_line.amount if base_line else None, luxury_line.amount if luxury_line else None, result.amount,
        "；".join(result.issue) if result.issue else result.reason, result.policy,
        *(source_text(result, kind) for kind in ("sales", "invoices", "factory")),
        editable_note, breakdown, result.batch_period or None, result.period, result.period_basis,
        result.vehicle.get("basis"), displacement(result.vehicle), result.identifier_basis or None,
        result.import_date or None,
    )


def write_report(path, period, results):
    book = Workbook()
    summary = book.active
    summary.title = "分税目税率汇总"
    detail = book.create_sheet("逐车明细")
    review = book.create_sheet("待复核")
    pending = sum(bool(row.issue) for row in results)
    accepted = sum(row.amount is not None for row in results)
    separate = sum(row.status == "已确认另行处理" for row in results)
    groups = subtotals(results)
    total = sum((group[-1] for group in groups), ZERO) if accepted else None
    detail_total = sum((row.amount for row in results if row.amount is not None), ZERO) if accepted else None
    append(summary, ("税款所属月", period, "规则版本", VERSION, "导出时间", datetime.now().strftime("%Y-%m-%d %H:%M")))
    append(summary, ("销售笔数", len(results), "已确认笔数", accepted, "待复核笔数", pending))
    append(summary, ("已确认金额（元）", total, "逐车税额合计（元）", detail_total,
                     "汇总舍入差额（元）", total - detail_total if accepted else None))
    append(summary, ("底稿状态", "存在待复核记录，暂仅汇总已确认金额" if pending else "正常新车零售底稿",
                     "汇总口径", "分税目汇总税基后乘税率", "已确认另行处理笔数", separate))
    append(summary, ("政策依据", "第31号公告", "第25号公告", "税务总局即问即答", "2025年第3号公告"))
    for coordinate, url in (
        ("B5", POLICY["2026年第31号公告"]),
        ("C5", "https://sichuan.chinatax.gov.cn/art/2026/12/14/art_19973_21953.html"),
        ("D5", "https://www.chinatax.gov.cn/chinatax/c102414/c5254277/content.html"),
        ("E5", POLICY["2025年第3号公告"]),
    ):
        summary[coordinate].hyperlink = url
        summary[coordinate].style = "Hyperlink"
    append(summary, ("税目", "税率", "笔数", "不含增值税税基（元）", "应纳消费税（元）"))
    for group in groups:
        append(summary, group)
    for cell in ("B3", "D3", "F3"):
        summary[cell].number_format = MONEY

    append(detail, DETAIL_HEADERS)
    append(review, ("车架号", "机动车发票号", "车系", "车型", "复核事项", "销售来源", "开票来源", "厂家来源",
                    "更正备注", "税款所属月", "状态"))
    for result in results:
        append(detail, detail_row(result))
        if result.issue or result.special_confirmed:
            source_values = tuple(source_text(result, kind) for kind in ("sales", "invoices", "factory"))
            append(review, tuple(result.sale.get(field) for field in ("vin", "invoice", "series", "model"))
                   + ("；".join(result.issue) or result.reason, *source_values, result.override.get("note", ""),
                      result.period, result.status))

    for sheet, header, widths in (
        (summary, 6, (30, 24, 24, 42, 29, 24)),
        (detail, 1, (13, 23, 25, 26, 22, 15, 15, 16, 15, 15, 21, 15, 18, 20, 18, 18, 18, 19,
                     13, 13, 18, 18, 18, 49, 24, 44, 44, 44, 38, 65, 19, 19, 19, 46, 20, 24, 15)),
        (review, 1, (23, 25, 26, 22, 62, 44, 44, 44, 38, 16, 20)),
    ):
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = f"{'C' if sheet == detail else 'A'}{header + 1}"
        sheet.auto_filter.ref = f"A{header}:{sheet.cell(max(header, sheet.max_row), len(widths)).coordinate}"
        sheet.row_dimensions[header].height = 28
        for column, width in enumerate(widths, 1):
            sheet.column_dimensions[sheet.cell(header, column).column_letter].width = width
        for cell in sheet[header]:
            cell.fill = PatternFill("solid", fgColor="19485B")
            cell.font = Font(name="Microsoft YaHei", size=10, color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for index, row in enumerate(sheet.iter_rows(min_row=header + 1), header + 1):
            for cell in row:
                cell.font = Font(name="Microsoft YaHei", size=10, color="24333D")
                if index % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F2F7F8")

    for row in detail.iter_rows(min_row=2):
        for column in (*range(13, 19), 21, 22, 23):
            row[column - 1].number_format = MONEY
        for column in (19, 20):
            row[column - 1].number_format = "0%"
        if row[0].value == "待复核":
            row[0].fill = PatternFill("solid", fgColor="FFF0D4")
    for row in summary.iter_rows(min_row=7):
        row[1].number_format = "0%"
        row[3].number_format = row[4].number_format = MONEY

    path = Path(path)
    # Write a complete workbook first, then replace the target atomically.
    with NamedTemporaryFile(prefix=".tax-report-", suffix=".xlsx", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        book.save(temporary_path)
        temporary_path.replace(path)
    finally:
        book.close()
        temporary_path.unlink(missing_ok=True)
    return total, pending
