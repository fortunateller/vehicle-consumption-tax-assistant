from collections import Counter
from datetime import date
from hashlib import file_digest, sha256
from pathlib import Path
import re

from PySide6.QtCore import QDate, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QHeaderView, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
    QStackedLayout, QTabWidget, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from .appearance import AMBER, ARRIVAL, INK, LOGO, MUTED, STYLE, TEAL, artwork, icon
from .export import detail_row, write_report
from .tax import (
    CHARGES, CLASS_NAMES, MODEL_NAMES, ORIGINS, POLICY, TRANSACTIONS, VAT, VERSION, ZERO,
    as_date, cash, decimal, displacement, model_key, profile_ready, rate_label, series_cc, standard_profile,
    subtotals, valid_vin,
)
from .workbooks import FIELDS, KINDS, LABELS, REQUIRED, detect, read_file, suggest, valid_mapping


def label(text, role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if role:
        widget.setObjectName(role)
    return widget


def glyph(name, color=TEAL, size=20):
    item = label("")
    item.setPixmap(icon(name, color).pixmap(QSize(size, size), 2.0))
    item.setFixedSize(size, size)
    return item


def button(text, callback, primary=False, *, symbol=None, role=""):
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    if primary or role:
        widget.setObjectName("primary" if primary else role)
    if symbol:
        widget.setIcon(icon(symbol, "white" if primary else TEAL))
        widget.setIconSize(QSize(18, 18))
    return widget


def divider():
    line = QFrame()
    line.setObjectName("line")
    line.setFixedHeight(1)
    return line


def combo(options, current=None):
    widget = QComboBox()
    for value, text in options:
        widget.addItem(text, value)
    index = widget.findData(current)
    if index >= 0:
        widget.setCurrentIndex(index)
    return widget


def tab_layout(parent):
    result = QVBoxLayout(parent)
    result.setContentsMargins(16, 15, 16, 15)
    result.setSpacing(11)
    return result


def page():
    panel = QFrame()
    panel.setObjectName("paper")
    return panel, tab_layout(panel)


def fit_dialog(dialog, width, height):
    bounds = dialog.screen().availableGeometry()
    dialog.resize(min(width, bounds.width() - 28), min(height, bounds.height() - 54))


class LedgerTable(QTableWidget):
    """Keep headers visible while explaining an empty result or a filter with no matches."""
    def __init__(self, headers, widths, numbers, stretch):
        super().__init__(0, len(headers))
        self.numbers = numbers
        self.setHorizontalHeaderLabels(headers)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(38)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        head = self.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        head.setMinimumSectionSize(78)
        for column, width in enumerate(widths):
            self.setColumnWidth(column, width)
        if stretch is None:
            head.setStretchLastSection(True)
        else:
            head.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
        for column in numbers:
            self.horizontalHeaderItem(column).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.blank = label("", "muted", True)
        self.blank.setParent(self.viewport())
        self.blank.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.blank.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "blank"):
            self.blank.setGeometry(self.viewport().rect())


def table(headers, widths, numbers=(), stretch=None):
    return LedgerTable(headers, widths, numbers, stretch)


def populate(widget, rows, empty="暂无记录", *, pick_first=False):
    previous = selected(widget)
    widget.setUpdatesEnabled(False)
    widget.clearContents()
    widget.setRowCount(len(rows))
    chosen = 0 if rows and pick_first else -1
    for index, (key, values) in enumerate(rows):
        if previous is not None and key == previous:
            chosen = index
        for column, value in enumerate(values):
            item = QTableWidgetItem("" if value is None else str(value))
            if column == 0:
                item.setData(Qt.ItemDataRole.UserRole, key)
            item.setToolTip(item.text())
            if column in widget.numbers:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if value in ("待复核", "待确认"):
                item.setForeground(QColor(AMBER))
            elif value in ("无需缴纳", "已确认"):
                item.setForeground(QColor(TEAL))
            widget.setItem(index, column, item)
    widget.blank.setText(empty)
    widget.blank.setGeometry(widget.viewport().rect())
    widget.blank.setVisible(not rows)
    if chosen >= 0:
        widget.setCurrentCell(chosen, 0)
    else:
        widget.setCurrentCell(-1, -1)
    widget.setUpdatesEnabled(True)


def selected(widget):
    item = widget.item(widget.currentRow(), 0)
    return item.data(Qt.ItemDataRole.UserRole) if item else None


def scroll(layout):
    content = QWidget()
    content.setObjectName("sheet")
    content.setLayout(layout)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(content)
    return area


def dialog_buttons(dialog, callback, caption="保存"):
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    save = buttons.button(QDialogButtonBox.StandardButton.Save)
    save.setText(caption)
    save.setObjectName("primary")
    save.setDefault(True)
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
    buttons.accepted.connect(callback)
    buttons.rejected.connect(dialog.reject)
    return buttons


def local_excel(mime):
    return [url.toLocalFile() for url in mime.urls()
            if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in (".xls", ".xlsx")]


class DropArea(QFrame):
    dropped = Signal(list)

    def __init__(self, callback):
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("drop")
        self.stack = QStackedLayout(self)
        self.stack.setSizeConstraint(QStackedLayout.SizeConstraint.SetNoConstraint)
        start = QWidget()
        body = QVBoxLayout(start)
        body.setContentsMargins(18, 12, 18, 12)
        body.setSpacing(10)
        center = Qt.AlignmentFlag.AlignHCenter
        body.addStretch()
        art = label("")
        art.setPixmap(artwork(ARRIVAL, 294, 140))
        body.addWidget(art, alignment=center)
        self.heading = label("", "hero")
        body.addWidget(self.heading, alignment=center)
        body.addWidget(label("将销售表拖到这里，也可以一次选择多个 Excel 文件。", "muted"), alignment=center)
        body.addSpacing(5)
        self.choose = button("选择 Excel 文件", callback, primary=True, symbol="folder")
        self.choose.setMinimumSize(177, 44)
        body.addWidget(self.choose, alignment=center)
        body.addWidget(label("支持 .xls 和 .xlsx", "small"), alignment=center)
        body.addStretch()
        body.addWidget(divider())
        self.hint = label("", "muted", True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.hint)
        self.stack.addWidget(start)
        more = QWidget()
        row = QHBoxLayout(more)
        row.setContentsMargins(15, 9, 12, 9)
        row.addWidget(glyph("upload"))
        row.addWidget(label("可继续拖入销售表、车辆资料或开票明细（选传）", "muted", True), 1)
        row.addWidget(button("补充资料", callback, symbol="folder"))
        self.stack.addWidget(more)

    def sync(self, period, loaded, has_vehicle_data):
        self.heading.setText(f"导入 {period[:4]} 年 {int(period[5:])} 月销售明细")
        vehicle = "车辆资料已保存，导入销售表后按车架号匹配。" if has_vehicle_data else "可同时导入已售车辆资料。"
        self.hint.setText(vehicle + "开票明细选传，仅用于对账。")
        self.stack.setCurrentIndex(int(loaded))
        self.setMaximumHeight(68 if loaded else 16777215)

    def minimumSizeHint(self):
        return self.stack.currentWidget().minimumSizeHint()

    def sizeHint(self):
        return self.stack.currentWidget().sizeHint()

    def highlight(self, active):
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def dragEnterEvent(self, event):
        if local_excel(event.mimeData()):
            self.highlight(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.highlight(False)
        event.accept()

    def dropEvent(self, event):
        self.highlight(False)
        paths = local_excel(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.dropped.emit(paths)


class MonthPicker(QFrame):
    """Allow a single click for adjacent months and direct input for older periods."""
    def __init__(self, period):
        super().__init__()
        self.setObjectName("monthBox")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(1)
        self.editor = QDateEdit()
        self.editor.setObjectName("month")
        self.editor.setAccessibleName("税款所属月")
        self.editor.setToolTip("点击年或月即可输入，也可以用两侧箭头切换月份")
        self.editor.setDisplayFormat("yyyy-MM")
        self.editor.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.editor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.editor.setKeyboardTracking(False)
        self.editor.setMinimumDate(QDate(2016, 12, 1))
        self.editor.setMaximumDate(QDate(2099, 12, 31))
        self.editor.setDate(QDate.fromString(period + "-01", "yyyy-MM-dd"))
        self.editor.setFixedWidth(90)
        self.back = button("", lambda: self.move_month(-1), symbol="left")
        self.forward = button("", lambda: self.move_month(1), symbol="right")
        for control, name in ((self.back, "上个月"), (self.forward, "下个月")):
            control.setAccessibleName(name)
            control.setToolTip(name)
            control.setAutoDefault(False)
            control.setFixedWidth(30)
        layout.addWidget(self.back)
        layout.addWidget(self.editor)
        layout.addWidget(self.forward)
        self.editor.dateChanged.connect(self.update_arrows)
        self.update_arrows()

    def move_month(self, step):
        self.editor.setDate(self.editor.date().addMonths(step))

    def update_arrows(self):
        self.back.setEnabled(self.editor.date() > self.editor.minimumDate())
        self.forward.setEnabled(self.editor.date().toString("yyyy-MM") < "2099-12")


class AutoExport(QWidget):
    """Require the operator to choose a destination once before unattended writes."""
    def __init__(self, parent, db, *, immediate=False):
        super().__init__(parent)
        self.db, self.immediate = db, immediate
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.enable = QCheckBox("无待复核时自动导出")
        self.enable.setToolTip("导入、补充或复核完成后自动保存 Excel，保留旧文件。")
        layout.addWidget(self.enable)
        self.location = label("", "small")
        self.location.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.location, 1)
        self.change = button("选择文件夹", self.choose, role="link")
        self.change.setAutoDefault(False)
        layout.addWidget(self.change)
        self.reload()
        self.enable.clicked.connect(self.toggle)

    def reload(self):
        self.folder = self.db.setting("auto_dir", "")
        self.enable.setChecked(bool(self.folder))
        self.update_label()

    def update_label(self):
        self.location.setText((Path(self.folder).name or self.folder) if self.enable.isChecked() else "")
        self.location.setToolTip(self.folder)
        self.change.setText("更换文件夹" if self.enable.isChecked() else "选择文件夹")

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, "选择自动保存底稿的文件夹",
                                                  self.folder or self.db.setting("output_dir", ""))
        if folder:
            self.folder = folder
            self.enable.setChecked(True)
        elif not self.folder:
            self.enable.setChecked(False)
        self.update_label()
        if self.immediate:
            self.commit()

    def toggle(self, checked):
        if checked and not self.folder:
            self.choose()
        else:
            self.update_label()
            if self.immediate:
                self.commit()

    def commit(self):
        self.db.set_setting("auto_dir", self.folder if self.enable.isChecked() else "")


class BatchDialog(QDialog):
    def __init__(self, parent, period, files):
        super().__init__(parent)
        self.setWindowTitle("确认销售批次")
        self.setFixedWidth(508)
        layout = tab_layout(self)
        row = QHBoxLayout()
        row.addWidget(label("这批销售的税款所属月为", "heading"), 1)
        self.picker = MonthPicker(period)
        row.addWidget(self.picker)
        layout.addLayout(row)
        layout.addWidget(label("整批只需确认一次。月份有误时可在上方直接修改。", "muted"))
        names = list(dict.fromkeys(files))
        if len(names) == 1:
            filename = label(names[0], "strong", True)
            filename.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(filename)
        else:
            listing = QTextBrowser()
            listing.setPlainText("\n".join(names))
            listing.setFixedHeight(min(135, len(names) * 23 + 20))
            layout.addWidget(listing)
        self.auto = AutoExport(self, parent.db)
        layout.addWidget(self.auto)
        self.actions = dialog_buttons(self, self.accept, "确认所属月并计算")
        layout.addWidget(self.actions)
        self.actions.button(QDialogButtonBox.StandardButton.Save).setFocus()


class Guide(QFrame):
    """Show the next real task in the selected month, without blocking the work area."""
    def __init__(self, close):
        super().__init__()
        self.setObjectName("paper")
        self.setFixedWidth(284)
        layout = tab_layout(self)
        title = QHBoxLayout()
        title.addWidget(glyph("book"))
        title.addWidget(label("操作指引", "heading"), 1)
        title.addWidget(button("收起", close, role="link"))
        layout.addLayout(title)
        layout.addWidget(divider())
        self.steps = []
        for name in ("选好月份，导入销售表", "核对计算结果", "导出 Excel 底稿"):
            row = QHBoxLayout()
            row.setSpacing(10)
            mark = label("")
            mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            mark.setFixedSize(26, 26)
            row.addWidget(mark, alignment=Qt.AlignmentFlag.AlignTop)
            copy = QVBoxLayout()
            copy.setSpacing(5)
            heading = label(name, "strong")
            heading.setMinimumHeight(26)
            note = label("", "muted", True)
            copy.addWidget(heading)
            copy.addWidget(note)
            row.addLayout(copy, 1)
            layout.addLayout(row)
            layout.addStretch(1)
            self.steps.append((mark, heading, note))
        layout.addWidget(divider())
        self.tip = label("", "small", True)
        layout.addWidget(self.tip)

    def sync(self, period, count, pending, exported):
        active = 0 if not count else 1 if pending else 3 if exported else 2
        notes = [
            f"{period} 有 {count} 笔销售。可随时补充资料。" if count else
            f"上方当前为 {period}。导入时整批确认一次税款所属月。",
            f"还有 {pending} 笔待复核。点「去复核」查看原因，补齐资料后会自动重算。" if pending else
            "本月没有待复核记录。点「计算明细」可查看每笔怎么算。" if count else
            "自动识别车型和排量，无需逐一确认。按提示补充缺失资料。",
            "已保存底稿。可在「导入记录与历史」中再次打开。" if exported else
            "点右上角导出。也可在确认月份时选好文件夹，复核完成后自动保存。",
        ]
        for i, (mark, heading, note) in enumerate(self.steps):
            done = i < active
            color, bg = (TEAL, "#dff3ec") if done else ("white", TEAL) if i == active else (MUTED, "#eaf0f3")
            mark.setStyleSheet(f"border-radius:13px; color:{color}; background:{bg}; font-weight:700")
            if done:
                mark.setPixmap(icon("check").pixmap(QSize(16, 16), 2.0))
            else:
                mark.setText(str(i + 1))
            mark.setAccessibleName(f"第 {i+1} 步" + ("已完成" if done else "进行中" if i == active else ""))
            heading.setStyleSheet("color:" + (TEAL if i == active else INK))
            note.setText(notes[i])
        self.tip.setText("2027 年起，区分新旧库存需要已售车辆的制造日期或进口日期。"
                         if period >= "2027-01" else "订单日期和文件名只用于查找，不影响已确认的税款所属月。")


class MappingDialog(QDialog):
    def __init__(self, parent, path, sheets, default=None):
        super().__init__(parent)
        self.setWindowTitle("识别 Excel 列")
        fit_dialog(self, 760, 665)
        self.sheets = sheets
        self.value = None
        self.columns = {}
        layout = tab_layout(self)
        layout.addWidget(label(Path(path).name))
        form = QFormLayout()
        self.sheet = combo([(i, sheet.name) for i, sheet in enumerate(sheets)])
        self.kind = combo(list(KINDS.items()), default)
        self.header = combo([])
        form.addRow("工作表", self.sheet)
        form.addRow("资料类型", self.kind)
        form.addRow("设置表头行", self.header)
        layout.addLayout(form)
        self.fields = QFormLayout()
        self.fields.setContentsMargins(10, 8, 10, 8)
        layout.addWidget(scroll(self.fields), 1)
        self.message = label("带 * 的列必须选择。销售表还需车架号或发票号，缺失的编号可用开票表补齐。", "muted")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        layout.addWidget(dialog_buttons(self, self.confirm, "导入工作表"))
        self.sheet.currentIndexChanged.connect(self.change_sheet)
        self.kind.currentIndexChanged.connect(self.render)
        self.header.currentIndexChanged.connect(self.render)
        self.change_sheet()

    def change_sheet(self):
        sheet = self.sheets[self.sheet.currentData()]
        self.header.blockSignals(True)
        self.header.clear()
        for number, row in sheet.rows[:50]:
            preview = " / ".join(str(value) for value in row[:5] if value is not None)
            self.header.addItem(f"第 {number} 行    {preview[:85]}", number)
        match = detect(sheet, {})
        if match:
            self.header.setCurrentIndex(self.header.findData(match[0]))
            self.kind.setCurrentIndex(self.kind.findData(match[1]))
        self.header.blockSignals(False)
        self.render()

    def render(self):
        self.columns = {}
        while self.fields.rowCount():
            self.fields.removeRow(0)
        header = self.header.currentData()
        if header is None:
            return
        sheet = self.sheets[self.sheet.currentData()]
        headers = dict(sheet.rows)[header]
        kind = self.kind.currentData()
        mapping = suggest(headers, kind)
        options = [(None, "未选择")] + [
            (index, f"第 {index + 1} 列    {value}") for index, value in enumerate(headers) if value is not None
        ]
        for field in FIELDS[kind]:
            control = combo(options, mapping.get(field))
            self.columns[field] = control
            marked = " *" if field in REQUIRED[kind] else ""
            self.fields.addRow(LABELS[field] + marked, control)

    def confirm(self):
        mapping = {key: control.currentData() for key, control in self.columns.items() if control.currentData() is not None}
        kind = self.kind.currentData()
        if not valid_mapping(kind, mapping):
            QMessageBox.warning(self, "请核对列选择", "每项使用不同列。销售表至少需要售价和车架号或发票号。厂家资料要有车架号，以及日期或车辆参数。")
            return
        self.value = (self.sheets[self.sheet.currentData()], self.header.currentData(), kind, mapping)
        self.accept()


class ProfileDialog(QDialog):
    """Show only missing decisions. Optional identifiers live behind a disclosure."""
    def __init__(self, parent, db, series="", model="", factory=None, vehicle=None, record=None):
        super().__init__(parent)
        self.setWindowTitle("补充或更正车型")
        self.db = db
        self.record = record
        self.pair = (series, model)
        self.saved = db.profiles().get(model_key(series, model))
        original = vehicle or self.saved or standard_profile(series, model)
        factory = factory or {}
        self.conflict = original.get("conflict", "")
        layout = tab_layout(self)
        self.only = QCheckBox("只更正这笔销售，不影响同配置的其他车辆")
        if record:
            self.only.setChecked(bool(self.conflict or not series or not model or record.override.get("vehicle")))
            self.only.setEnabled(bool(series and model) and not self.conflict)
            if self.conflict:
                layout.addWidget(label(self.conflict, "pending", True))
            layout.addWidget(self.only)
        form = QFormLayout()
        self.series = QLineEdit(series)
        self.model = QLineEdit(model)
        for control in (self.series, self.model):
            if record:
                control.setReadOnly(True)
                control.setPlaceholderText("原表未提供")
        self.kind = combo([(None, "请选择计税车型"), *CLASS_NAMES.items()], original.get("kind"))
        self.power = combo([
            (None, "请选择动力类型"), ("engine", "有排量（含混动、增程）"),
            ("electric", "纯电动"), ("fuelcell", "燃料电池"), ("none", "其他无排量"),
        ], original.get("power") or ("engine" if original.get("cc", 0) > 0 else None))
        self.cc = QSpinBox()
        self.cc.setRange(0, 20000)
        self.cc.setSuffix(" mL")
        self.cc.setValue(original.get("cc") or 0)
        self.ocn = QLineEdit(original.get("ocn") or factory.get("ocn", ""))
        self.cert = QLineEdit(original.get("certificate_model") or factory.get("certificate_model", ""))
        for title, widget in (
            ("车系 / 配置", self.series), ("车型", self.model), ("计税车型", self.kind),
            ("动力类型", self.power), ("证载排量", self.cc),
        ):
            form.addRow(title, widget)
        layout.addLayout(form)
        self.hint = label("", "muted", True)
        layout.addWidget(self.hint)
        self.more = QCheckBox("维护 OCN 和整车型号（选填）")
        layout.addWidget(self.more)
        self.ids = QWidget()
        extras = QFormLayout(self.ids)
        extras.setContentsMargins(0, 0, 0, 0)
        extras.addRow("OCN", self.ocn)
        extras.addRow("整车型号", self.cert)
        layout.addWidget(self.ids)
        self.ids.hide()
        self.more.toggled.connect(self.ids.setVisible)
        if self.saved and not record:
            layout.addWidget(button("恢复自动识别", self.reset_default, role="link"))
        layout.addWidget(dialog_buttons(self, self.save, "保存并重算"))
        self.power.currentIndexChanged.connect(self.toggle_cc)
        self.kind.currentIndexChanged.connect(self.toggle_cc)
        self.series.textChanged.connect(self.suggest)
        self.model.textChanged.connect(self.suggest)
        self.toggle_cc()
        self.setMinimumWidth(505)
        if not self.kind.currentData():
            self.kind.setFocus()
        elif not self.power.currentData():
            self.power.setFocus()
        elif self.cc.isEnabled():
            self.cc.setFocus()

    def suggest(self):
        default = standard_profile(self.series.text(), self.model.text())
        for field, control in (("kind", self.kind), ("power", self.power)):
            if default.get(field) and not control.currentData():
                control.setCurrentIndex(control.findData(default[field]))
        self.toggle_cc()

    def toggle_cc(self):
        engine = self.power.currentData() == "engine" and self.kind.currentData() != "outside"
        self.cc.setEnabled(engine)
        self.power.setEnabled(self.kind.currentData() != "outside")
        known = series_cc(self.series.text()) if engine and not self.conflict else None
        if known:
            self.cc.setSpecialValueText(f"按车系 {known / 1000:.1f} L（标称）")
            self.hint.setText("已有车系标识，可留空。合格证有准确数值时，按毫升填写。")
        else:
            self.cc.setSpecialValueText("请按合格证填写" if engine else "无需填写")
            self.hint.setText("同配置只需补充一次。有排量的车辆按合格证填写毫升数。")

    def reset_default(self):
        if QMessageBox.question(self, "恢复自动识别", "取消本配置的门店设置，改用表内资料和车型默认值？") == QMessageBox.StandardButton.Yes:
            self.db.use_default_profile(*self.pair)
            self.accept()

    def save(self):
        series, model = self.series.text().strip(), self.model.text().strip()
        kind, power = self.kind.currentData(), self.power.currentData()
        one = self.only.isChecked()
        if not one and not (series and model):
            QMessageBox.warning(self, "缺少配置名称", "保存为通用配置时，请填写车系和车型。")
            return
        if not kind or (kind != "outside" and not power):
            QMessageBox.warning(self, "资料还未填完", "请选择计税车型和适用的动力类型。")
            return
        profile = {"series": series, "model": model, "kind": kind, "power": power,
                   "ocn": self.ocn.text().strip(), "certificate_model": self.cert.text().strip()}
        if kind == "outside":
            profile["power"] = None
        elif power != "engine":
            profile["cc"] = 0
        elif self.cc.value():
            profile["cc"] = self.cc.value()
        elif series_cc(series) and not self.conflict:
            profile["nominal_cc"] = series_cc(series)
        else:
            QMessageBox.warning(self, "缺少排量", "请填写合格证上的实际排量。")
            return
        if one:
            self.db.save_override(self.record.key, {**self.record.override, "vehicle": profile})
        else:
            self.db.save_profile(profile)
            if self.record and "vehicle" in self.record.override:
                self.db.save_override(self.record.key, {k: v for k, v in self.record.override.items() if k != "vehicle"})
        self.accept()


class ReviewDialog(QDialog):
    def __init__(self, parent, db, result):
        super().__init__(parent)
        self.setWindowTitle("复核销售记录")
        fit_dialog(self, 785, 625)
        self.db, self.record = db, result
        edit = result.override
        layout = tab_layout(self)
        sale = result.sale
        heading = label(f"{sale.get('model') or '销售记录'}    {sale.get('vin', '')}", "heading")
        layout.addWidget(heading)
        layout.addWidget(label(f"税款所属月  {result.period}     开票日  {result.invoice_date or '—'}     "
                               f"发票号  {sale.get('invoice') or '—'}", "muted", True))
        issues = "；".join(result.issue)
        layout.addWidget(label(issues or result.reason, "pending" if issues else "success", True))
        self.sections = QTabWidget()
        layout.addWidget(self.sections, 1)

        def section(name):
            form = QFormLayout()
            form.setContentsMargins(16, 15, 16, 15)
            form.setSpacing(12)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            self.sections.addTab(scroll(form), name)
            return form

        dates = section("所属月与业务")
        vehicle = section("车辆资料")
        fees = section("车款与费用")
        sources = section("匹配来源")
        sources.addRow(label("多条记录不一致时，选择核实过的来源。其他情况保留自动匹配。", "muted", True))
        self.sources = {}
        for kind, source_key in (("sales", "sale_source"), ("invoices", "invoice_source"), ("factory", "factory_source")):
            options = [(None, "自动匹配")] + [
                (source.id, source.label + "    " + " / ".join(
                    source.data[field] for field in ("vin", "invoice_date", "manufacture", "price")
                    if source.data.get(field)
                )) for source in result.sources[kind]
                if kind != "invoices" or source.data.get("invoice") == result.sale.get("invoice")
            ]
            control = combo(options, edit.get(source_key))
            self.sources[source_key] = control
            if len(options) > 1:
                control.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                control.setMinimumContentsLength(15)
                sources.addRow(KINDS[kind], control)
                matched = result.sources["selected"][kind]
                if matched:
                    sources.addRow(label("当前使用  " + matched.label, "small", True))
        self.manual = {}
        for field, caption in (
            ("period", "单笔税款所属月"), ("liability_date", "纳税义务日期"),
            ("manufacture", "合格证制造日期"), ("import_date", "确认的进口日期"),
            ("vin", "更正车架号"), ("invoice", "更正发票号码"),
        ):
            initial = edit.get("identifiers", {}).get(field, "") if field in ("vin", "invoice") else edit.get(field, "")
            control = QLineEdit(initial)
            if field in ("liability_date", "manufacture", "import_date"):
                control.setPlaceholderText("YYYY-MM-DD，留空使用自动匹配")
            elif field == "period":
                control.setPlaceholderText(f"YYYY-MM，留空沿用批次或原所属月 {result.batch_period or result.period}")
            else:
                control.setPlaceholderText(sale.get(field) or "请按原始资料补充")
            self.manual[field] = control
            target = dates if field in ("period", "liability_date") else vehicle
            target.addRow(caption, control)
        self.check_invoice_month = QCheckBox("已核对开票月份差异，按确认的税款所属月处理")
        if result.invoice_date:
            self.check_invoice_month.setChecked(
                edit.get("checked_invoice_month") == [result.invoice_date, result.period]
            )
            if result.invoice_date[:7] != result.period:
                dates.insertRow(0, "跨月核对", self.check_invoice_month)
            else:
                dates.addRow("开票核对", self.check_invoice_month)
        self.confirm_red = QCheckBox("已核对红冲或退车，列为另行处理")
        if result.red_review:
            self.confirm_red.setChecked(bool(edit.get("confirm_red")))
            dates.insertRow(0, "特殊业务", self.confirm_red)
        self.origin = combo([("", "自动判断"), *ORIGINS.items()], edit.get("origin", ""))
        self.transaction = combo([("", "沿用原交易类型"), *TRANSACTIONS.items()], edit.get("transaction", ""))
        self.luxury = combo([("", "按价格自动判断"), ("yes", "确认达到超豪华门槛"),
                             ("no", "确认未达到超豪华门槛")], edit.get("luxury", ""))
        vehicle.addRow("车辆来源", self.origin)
        vehicle.addRow(label(f"当前来源  {ORIGINS.get(result.origin, '待确认')}     "
                             f"制造日期  {result.manufacture or '—'}", "muted", True))
        dates.addRow("交易类型", self.transaction)
        dates.addRow(label("仅填写需要调整的内容。只有具体日期会影响计税时，才需补录纳税义务日期。", "muted", True))
        fees.addRow("零售门槛复核", self.luxury)
        fees.addRow(label("金额单位为元，税率按百分数填写。留空沿用原始金额和门店设置。", "muted", True))
        self.fees = {}
        for field, caption in CHARGES.items():
            values = edit.get("charges", {}).get(field, {})
            row = QHBoxLayout()
            amount = QLineEdit(values.get("amount", ""))
            amount.setPlaceholderText(sale.get(field) or "沿用原金额")
            vat = QLineEdit(values.get("vat", ""))
            vat.setPlaceholderText("税率 %")
            vat.setMaximumWidth(104)
            basis = combo([(None, "沿用含税口径"), (True, "含增值税"), (False, "不含增值税")], values.get("gross"))
            included = combo([(None, "沿用计入规则"), (True, "计入税基"), (False, "不计入税基")], values.get("included"))
            row.addWidget(amount)
            row.addWidget(vat)
            row.addWidget(basis)
            if field != "price":
                row.addWidget(included)
            fees.addRow(caption, row)
            self.fees[field] = amount, vat, basis, included
        if "多条不一致" in issues or "匹配来源" in issues:
            self.sections.setCurrentIndex(3)
        elif any(word in issues for word in ("制造", "进口", "车架号", "发票号", "国产")):
            self.sections.setCurrentIndex(1)
        elif any(word in issues for word in ("金额", "门槛", "费用", "增值税率")):
            self.sections.setCurrentIndex(2)
        row = QHBoxLayout()
        row.addWidget(label("复核备注"))
        self.note = QLineEdit(edit.get("note", ""))
        self.note.setPlaceholderText("金额或计税口径更正需写明依据，常规补录会自动记录")
        row.addWidget(self.note, 1)
        layout.addLayout(row)
        layout.addWidget(dialog_buttons(self, self.save, "保存并重算"))

    def save(self):
        fields = {key: control.text().strip() for key, control in self.manual.items() if control.text().strip()}
        for field in ("liability_date", "manufacture", "import_date"):
            if field in fields and (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields[field]) or not as_date(fields[field])):
                self.sections.setCurrentIndex(0 if field == "liability_date" else 1)
                self.manual[field].setFocus()
                QMessageBox.warning(self, "日期无效", "请填写有效日期，格式为 YYYY-MM-DD。")
                return
        if "period" in fields and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", fields["period"]):
            self.sections.setCurrentIndex(0)
            self.manual["period"].setFocus()
            QMessageBox.warning(self, "月份无效", "请填写有效申报月份，格式为 YYYY-MM。")
            return
        identifiers = {key: fields.pop(key).upper() for key in ("vin", "invoice") if key in fields}
        if identifiers.get("vin") and not valid_vin(identifiers["vin"]):
            self.sections.setCurrentIndex(1)
            self.manual["vin"].setFocus()
            QMessageBox.warning(self, "车架号无效", "请输入完整的17位车架号。")
            return
        data = dict(fields)
        if identifiers:
            data["identifiers"] = identifiers
        for key, control in (*self.sources.items(), ("origin", self.origin),
                             ("transaction", self.transaction), ("luxury", self.luxury)):
            if control.currentData():
                data[key] = control.currentData()
        charges = {}
        for field, (amount, vat, basis, included) in self.fees.items():
            changed = {}
            for key, control in (("amount", amount), ("vat", vat)):
                text = control.text().strip()
                if text:
                    try:
                        number = decimal(text)
                        if number < 0 or key == "vat" and number > 100 or key == "amount" and number > 99999999999:
                            raise ValueError
                    except (ArithmeticError, ValueError):
                        self.sections.setCurrentIndex(2)
                        control.setFocus()
                        QMessageBox.warning(self, "数字无效", "请输入有效的金额或0–100之间的税率。")
                        return
                    changed[key] = str(number)
            for key, control in (("gross", basis), ("included", included)):
                if control.currentData() is not None:
                    changed[key] = control.currentData()
            if changed:
                charges[field] = changed
        if charges:
            data["charges"] = charges
        if self.check_invoice_month.isChecked():
            verified_month = (
                data.get("period") or self.record.batch_period
                or data.get("liability_date", "")[:7] or self.record.invoice_date[:7]
            )
            data["checked_invoice_month"] = [self.record.invoice_date, verified_month]
        if self.confirm_red.isChecked():
            data["confirm_red"] = True
        note = self.note.text().strip()
        if not note and data and not any(key in data for key in ("charges", "luxury", "origin", "transaction")):
            reasons = {"period": "单笔调整所属月", "checked_invoice_month": "已核对跨月开票",
                       "confirm_red": "红冲或退车另行处理", "liability_date": "核实纳税义务日期",
                       "manufacture": "补录合格证制造日期", "import_date": "补录进口日期",
                       "identifiers": "更正销售标识", "sale_source": "指定销售来源",
                       "factory_source": "指定厂家来源", "invoice_source": "指定开票来源"}
            note = "、".join(text for key, text in reasons.items() if key in data)
        if data and not note:
            self.note.setFocus()
            QMessageBox.warning(self, "请填写复核备注", "写明更正原因或凭证编号，便于以后核对。")
            return
        if note:
            data["note"] = note
        if self.record.override.get("vehicle"):
            data["vehicle"] = self.record.override["vehicle"]
        self.db.save_override(self.record.key, data)
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.results = []
        self.current = {}
        self.last_output = ""
        self.setWindowTitle("汽车消费税计算助手")
        self.setMinimumSize(940, 605)
        screen = self.screen().availableGeometry()
        self.resize(min(1200, screen.width() - 28), min(770, screen.height() - 55))
        self.setAcceptDrops(True)
        central = QWidget()
        central.setObjectName("canvas")
        self.setCentralWidget(central)
        main = QVBoxLayout(central)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("bar")
        title = QHBoxLayout(bar)
        title.setContentsMargins(21, 13, 21, 13)
        title.setSpacing(12)
        logo = label("")
        logo.setPixmap(artwork(LOGO, 38, 38))
        title.addWidget(logo)
        title.addWidget(label("汽车消费税计算助手", "hero"), 1)
        self.help_button = button("操作指引", self.toggle_guide, role="link", symbol="book")
        self.help_button.setToolTip("在本月计算页展开或收起操作指引（F1）")
        title.addWidget(self.help_button)
        title.addSpacing(6)
        title.addWidget(label("税款所属月", "muted"))
        self.picker = MonthPicker(db.setting("last_period", date.today().isoformat()[:7]))
        self.month = self.picker.editor
        title.addWidget(self.picker)
        self.export_button = button("导出 Excel 底稿", self.export, primary=True, symbol="download")
        self.export_button.setMinimumHeight(39)
        title.addWidget(self.export_button)
        main.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(20, 6, 20, 6)
        body.setSpacing(4)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("sections")
        self.tabs.setIconSize(QSize(18, 18))
        body.addWidget(self.tabs, 1)
        main.addLayout(body, 1)
        self.build_overview()
        self.build_records()
        self.build_settings()
        self.build_history()
        for i, name in enumerate(("home", "review", "list", "settings", "history")):
            self.tabs.setTabIcon(i, icon(name))
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        footer.addWidget(glyph("shield", MUTED, 17))
        self.notice = label("", "small")
        self.notice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.notice.setMinimumHeight(30)
        self.notice.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        footer.addWidget(self.notice, 1)
        self.open_output = button("打开刚导出的底稿", self.open_last_export, role="link", symbol="folder")
        self.open_output.hide()
        footer.addWidget(self.open_output)
        body.addLayout(footer)
        self.month.dateChanged.connect(self.period_changed)
        self.tabs.currentChanged.connect(self.section_changed)
        self.shortcuts = [
            QShortcut(QKeySequence(key), self, fn)
            for key, fn in (("F1", self.toggle_guide), ("Ctrl+O", self.select_files), ("Ctrl+E", self.export))
        ]
        self.guide.setVisible(not self.db.setting("guide_seen_v1", False))
        self.refresh()
        self.default_notice()
        if not self.results:
            self.drop.choose.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.guide.isHidden() and not self.db.setting("guide_seen_v1", False):
            self.db.set_setting("guide_seen_v1", True)

    def default_notice(self):
        self.notice.setText("台账保存在本机，原始 Excel 保持不变。")
        self.notice.setToolTip("")

    def toggle_guide(self):
        show = self.tabs.currentIndex() != 0 or self.guide.isHidden()
        self.tabs.setCurrentIndex(0)
        self.guide.setVisible(show)

    def section_changed(self, index):
        if index == 1 and self.pending_grid.rowCount():
            self.pending_grid.setFocus()
        elif index == 2:
            self.search.setFocus()

    @property
    def period(self):
        return self.month.date().toString("yyyy-MM")

    def build_overview(self):
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 11, 0, 0)
        layout.setSpacing(15)
        left = QVBoxLayout()
        left.setSpacing(12)
        self.drop = DropArea(self.select_files)
        self.drop.dropped.connect(self.import_paths)
        left.addWidget(self.drop)
        self.summary, summary = page()
        row = QHBoxLayout()
        self.sales_count = label("", "heading")
        row.addWidget(self.sales_count, 1)
        row.addWidget(button("查看逐车明细", self.view_all, role="link", symbol="list"))
        summary.addLayout(row)
        summary.addWidget(divider())
        totals = QHBoxLayout()
        totals.setSpacing(17)
        left_total = QVBoxLayout()
        left_total.setSpacing(2)
        left_total.addWidget(label("已确认应纳额（元）", "muted"))
        self.total = label("", "total")
        left_total.addWidget(self.total)
        totals.addLayout(left_total, 1)
        self.counts = []
        for name in ("应纳税", "无需缴纳", "待复核"):
            line = QVBoxLayout()
            line.setSpacing(5)
            line.addWidget(label(name, "muted"))
            number = label("", "heading")
            line.addWidget(number)
            self.counts.append(number)
            totals.addLayout(line)
        summary.addLayout(totals)
        self.alert = QFrame()
        self.alert.setObjectName("alert")
        action = QHBoxLayout(self.alert)
        action.setContentsMargins(12, 7, 10, 7)
        action.addWidget(glyph("warn", AMBER))
        self.alert_text = label("", "pending", True)
        action.addWidget(self.alert_text, 1)
        self.go_review = button("去复核", self.start_review, role="warning")
        action.addWidget(self.go_review)
        summary.addWidget(self.alert)
        self.summary_grid = table(("税目或处理结果", "税率", "笔数", "计税金额（元）", "应纳额（元）"),
                                  (205, 80, 80, 135, 124), (1, 2, 3, 4), 0)
        self.summary_grid.setMinimumHeight(94)
        self.summary_grid.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.summary_grid.verticalHeader().setMinimumSectionSize(43)
        self.summary_grid.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        summary.addWidget(self.summary_grid, 1)
        self.scope = label("", "muted", True)
        summary.addWidget(self.scope)
        left.addWidget(self.summary, 1)
        layout.addLayout(left, 1)
        self.guide = Guide(self.toggle_guide)
        layout.addWidget(self.guide)
        self.tabs.addTab(panel, "本月计算")

    def view_all(self):
        self.search.clear()
        self.status_filter.setCurrentIndex(0)
        self.tabs.setCurrentIndex(2)

    def start_review(self):
        waiting = [r for r in self.results if r.issue]
        keys = {model_key(r.sale.get("series"), r.sale.get("model")) for r in waiting}
        same = len(keys) == 1 and all(r.sale.get("series") and r.sale.get("model") and
                                     self.needs_model(r) and not r.vehicle.get("conflict") for r in waiting)
        if self.pending_grid.rowCount() == 1 or same:
            self.pending_grid.setCurrentCell(0, 0)
            self.resolve_pending()
        else:
            self.tabs.setCurrentIndex(1)

    def resolve_pending(self):
        result = self.current.get(selected(self.pending_grid))
        if result and self.needs_model(result):
            self.edit_profile(self.pending_grid)
        else:
            self.review(self.pending_grid)

    def build_records(self):
        panel, layout = page()
        actions = QHBoxLayout()
        self.pending_title = label("", "heading")
        actions.addWidget(self.pending_title, 1)
        actions.addWidget(button("补充资料", self.select_files, symbol="folder"))
        self.model_button = button("补充车型", lambda: self.edit_profile(self.pending_grid))
        self.review_button = button("复核选中车辆", self.resolve_pending, primary=True)
        actions.addWidget(self.model_button)
        actions.addWidget(self.review_button)
        layout.addLayout(actions)
        self.pending_grid = table(("车架号", "发票号", "车型", "需要核对"), (187, 148, 140))
        self.pending_grid.cellDoubleClicked.connect(lambda *_: self.resolve_pending())
        self.pending_grid.verticalHeader().setDefaultSectionSize(52)
        layout.addWidget(self.pending_grid, 1)
        self.pending_hint = label("", "muted", True)
        layout.addWidget(self.pending_hint)
        self.tabs.addTab(panel, "待复核")

        detail, detail_layout = page()
        actions = QHBoxLayout()
        self.search = QLineEdit()
        self.search.addAction(icon("search", MUTED), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setPlaceholderText("查车架号、发票号、车系、车型、订单日期或文件名")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.populate_details)
        self.status_filter = combo([("", "全部状态"), ("应纳税", "应纳税"), ("无需缴纳", "无需缴纳"),
                                    ("待复核", "待复核"), ("已确认另行处理", "另行处理")])
        self.status_filter.setAccessibleName("按计算状态筛选")
        self.status_filter.currentIndexChanged.connect(self.populate_details)
        actions.addWidget(self.search, 1)
        actions.addWidget(self.status_filter)
        self.detail_review = button("复核选中车辆", lambda: self.review(self.detail_grid))
        self.detail_button = button("查看怎么算", self.show_detail, primary=True)
        actions.addWidget(self.detail_review)
        actions.addWidget(self.detail_button)
        detail_layout.addLayout(actions)
        self.detail_grid = table(("状态", "车架号", "车型", "车款（元）", "计税金额", "排量", "基础", "加征", "应纳额"),
                                 (98, 185, 127, 114, 114, 125, 78, 78, 111), (3, 4, 5, 6, 7, 8))
        self.detail_grid.cellDoubleClicked.connect(self.show_detail)
        detail_layout.addWidget(self.detail_grid, 1)
        self.filter_note = label("", "muted", True)
        detail_layout.addWidget(self.filter_note)
        self.tabs.addTab(detail, "计算明细")

    def build_settings(self):
        panel, layout = page()
        header = QHBoxLayout()
        header.addWidget(label("费用口径", "heading"))
        self.fee_summary = label("", "muted", True)
        header.addWidget(self.fee_summary, 1)
        self.edit_fees = button("修改费用口径", self.toggle_fees)
        header.addWidget(self.edit_fees)
        layout.addLayout(header)
        group = self.fee_panel = QGroupBox()
        grid = QGridLayout(group)
        for column, text in enumerate(("项目", "增值税率（%）", "录入金额", "计入消费税税基")):
            grid.addWidget(label(text), 0, column)
        self.fee_controls = {}
        saved = self.db.setting("fees", {})
        for row, (key, name) in enumerate(CHARGES.items(), 1):
            values = saved.get(key, {})
            vat = QLineEdit(values.get("vat", VAT[key]))
            vat.setMaximumWidth(65)
            tax_basis = combo([(True, "含增值税"), (False, "不含增值税")], values.get("gross", True))
            included = QCheckBox("计入")
            included.setChecked(values.get("included", True))
            included.setEnabled(key != "price")
            for column, control in enumerate((label(name), vat, tax_basis, included)):
                grid.addWidget(control, row, column)
            self.fee_controls[key] = vat, tax_basis, included
        grid.addWidget(button("保存费用口径", self.save_fees), 1, 4, 2, 1)
        layout.addWidget(group)
        self.display_fees()
        self.fee_panel.hide()
        layout.addWidget(divider())
        self.auto_setting = AutoExport(panel, self.db, immediate=True)
        layout.addWidget(self.auto_setting)
        layout.addWidget(divider())
        heading = QHBoxLayout()
        heading.addWidget(label("车型资料", "heading"), 1)
        heading.addWidget(label("自动识别的车型无需逐一确认", "muted"))
        heading.addWidget(button("添加车型", lambda: self.edit_profile()))
        heading.addWidget(button("修改选中车型", lambda: self.edit_profile(self.profile_grid)))
        layout.addLayout(heading)
        self.profile_grid = table(("车系 / 配置", "车型", "计税车型", "排量", "状态", "识别依据", "OCN", "整车型号"),
                                  (187, 125, 115, 130, 104, 166, 80, 135))
        self.profile_grid.cellDoubleClicked.connect(lambda *_: self.edit_profile(self.profile_grid))
        layout.addWidget(self.profile_grid, 1)
        self.tabs.addTab(panel, "车型与费用")

    def display_fees(self):
        saved = self.db.setting("fees", {})
        parts = []
        for field, title in CHARGES.items():
            row = saved.get(field, {})
            rate = row.get("vat", VAT[field])
            basis = "含税" if row.get("gross", True) else "不含税"
            parts.append(f"{title} {basis} {rate}%" if row.get("included", True) else f"{title} 不计入")
        self.fee_summary.setText("    ".join(parts))

    def toggle_fees(self):
        opening = self.fee_panel.isHidden()
        self.fee_panel.setVisible(opening)
        self.edit_fees.setText("收起费用口径" if opening else "修改费用口径")

    def build_history(self):
        panel, layout = page()
        top = QHBoxLayout()
        top.addWidget(label("已导入资料", "heading"), 1)
        self.set_batch = button("确认批次月份", self.confirm_selected_batch)
        top.addWidget(self.set_batch)
        top.addWidget(button("手动设置列再导入", lambda: self.select_files(manual=True)))
        self.retract = button("撤回选中资料", self.remove_import)
        top.addWidget(self.retract)
        layout.addLayout(top)
        self.import_grid = table(("资料类型", "文件名称", "工作表", "批次月份", "月份确认", "明细行数"),
                                 (115, 280, 95, 100, 95))
        layout.addWidget(self.import_grid, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(label("已导出底稿", "heading"), 1)
        self.view_period = button("查看所选月份", self.open_history_period)
        self.open_report = button("打开 Excel 文件", self.open_history_file)
        bottom.addWidget(self.view_period)
        bottom.addWidget(self.open_report)
        layout.addLayout(bottom)
        self.history_grid = table(("月份", "规则版本", "已确认额", "待复核", "导出文件"), (95, 117, 120, 80))
        self.history_grid.cellDoubleClicked.connect(self.open_history_period)
        layout.addWidget(self.history_grid, 1)
        self.tabs.addTab(panel, "导入记录与历史")
        self.import_grid.itemSelectionChanged.connect(self.update_history_actions)
        self.history_grid.itemSelectionChanged.connect(self.update_history_actions)

    def update_history_actions(self):
        item = self.import_grid.item(self.import_grid.currentRow(), 0)
        self.set_batch.setEnabled(bool(item and item.isSelected() and item.text() == KINDS["sales"]))
        self.retract.setEnabled(bool(item and item.isSelected()))
        self.view_period.setEnabled(bool(selected(self.history_grid)))
        self.open_report.setEnabled(bool(selected(self.history_grid)))

    def period_changed(self):
        self.db.set_setting("last_period", self.period)
        self.search.clear()
        self.status_filter.setCurrentIndex(0)
        self.refresh()
        self.default_notice()

    def dragEnterEvent(self, event):
        if local_excel(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = local_excel(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.import_paths(paths)

    def select_files(self, checked=False, manual=False):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择 Excel 资料（可多选）", self.db.setting("input_dir", ""), "Excel 文件 (*.xls *.xlsx)")
        if paths:
            self.db.set_setting("input_dir", str(Path(paths[0]).parent))
            self.import_paths(paths, manual)

    def import_paths(self, paths, manual=False):
        status = []
        problems = []
        prepared = []
        skipped = False
        period = self.period
        existing = {(row["digest"], row["sheet"]): row for row in self.db.imports()}
        for path in paths:
            filename = Path(path).name
            try:
                digest, sheets = read_file(path)
                if not sheets:
                    raise ValueError("没有找到非空工作表")
                recognized = []
                if not manual:
                    saved = self.db.mappings()
                    recognized = [(sheet, *match) for sheet in sheets if (match := detect(sheet, saved))]
                if not recognized:
                    choice = MappingDialog(self, path, sheets)
                    if not choice.exec():
                        status.append(f"{filename} 已跳过")
                        skipped = True
                        continue
                    recognized = [choice.value]
                for sheet, header, kind, mapping in recognized:
                    duplicate = existing.get((digest, sheet.name))
                    if duplicate and (kind != "sales" or duplicate["period_confirmed"]):
                        status.append(f"{filename} 已导入过")
                    else:
                        prepared.append((digest, filename, sheet, header, kind, mapping))
            except Exception as error:
                problems.append(f"{filename}  {error}")
        sales = [entry[1] for entry in prepared if entry[4] == "sales"]
        confirm = not sales or self.confirm_batch_period(period, sales)
        period = self.period  # May have been corrected in the confirmation dialog.
        for digest, filename, sheet, header, kind, mapping in prepared:
            if kind == "sales" and not confirm:
                status.append(f"{filename} 未确认所属月，已跳过")
                continue
            try:
                count = self.db.insert_sheet(
                    digest, filename, sheet, header, kind, mapping, period, confirm_period=kind == "sales",
                )
                status.append(f"{KINDS[kind]} {count} 行" if count is not None else f"{filename} 已确认所属月")
            except Exception as error:
                problems.append(f"{filename}  {error}")
        if prepared:
            self.refresh()
            if sales and confirm:
                self.tabs.setCurrentIndex(0)
        message = "，".join(status) or "本次没有新增资料"
        self.notice.setText(message)
        self.notice.setToolTip(message)
        if problems:
            QMessageBox.warning(self, "部分资料未导入", "\n".join(problems))
        elif prepared and confirm and not skipped:
            self.auto_export()

    def confirm_batch_period(self, period, files):
        dialog = BatchDialog(self, period, files)
        if not dialog.exec():
            return False
        dialog.auto.commit()
        self.auto_setting.reload()
        self.month.setDate(dialog.picker.editor.date())
        return True

    def confirm_selected_batch(self):
        import_id = selected(self.import_grid)
        row = next((record for record in self.db.imports() if record["id"] == import_id), None)
        if not row or row["kind"] != "sales":
            self.notice.setText("请先选中一张销售明细。")
            return
        if self.confirm_batch_period(self.period, [row["file"]]):
            self.db.confirm_sales_period(import_id, self.period)
            self.refresh()
            self.notice.setText(f"已确认该销售批次的税款所属月为 {self.period}。")
            self.auto_export()

    def refresh(self, *, output=""):
        self.last_output = output
        self.open_output.setVisible(bool(output))
        self.results = [result for result in self.db.results() if result.period == self.period]
        self.current = {result.key: result for result in self.results}
        pending = [result for result in self.results if result.issue]
        groups = subtotals(self.results)
        statuses = Counter(result.status for result in self.results)
        confirmed = sum(result.amount is not None for result in self.results)
        separate = statuses["已确认另行处理"]
        imports = self.db.imports()
        count = len(self.results)
        self.guide.sync(self.period, count, len(pending), bool(output))
        self.drop.sync(self.period, bool(count), any(row["kind"] == "factory" for row in imports))
        self.summary.setVisible(bool(count))
        self.sales_count.setText(f"{self.period}  销售 {count} 笔")
        self.total.setText(cash(sum((row[-1] for row in groups), ZERO)) if confirmed else "—")
        for widget, key in zip(self.counts, ("应纳税", "无需缴纳", "待复核")):
            widget.setText(f"{statuses[key]} 笔")
            widget.setStyleSheet("color:" + (AMBER if key == "待复核" and pending else INK))
        self.tabs.setTabText(1, f"待复核 ({len(pending)})" if pending else "待复核")
        self.alert.setVisible(bool(pending))
        if pending:
            reasons = Counter(r.issue[0] for r in pending)
            reason, n = reasons.most_common(1)[0]
            short = reason.split("，")[0]
            self.alert_text.setText(f"{n} 笔待复核  ·  {short}" if len(reasons) == 1
                                    else f"共 {len(pending)} 笔待复核，其中 {n} 笔{short}")
            self.alert_text.setToolTip("；".join(f"{n} 笔  {why}" for why, n in reasons.items()))
        summary_rows = [
            (name, (name, rate_label(rate), num, cash(base), cash(amount)))
            for name, rate, num, base, amount in groups
        ]
        # Non-taxable sales need a visible outcome even when there are no payable tax lines.
        exempt = Counter(r.reason for r in self.results if r.status == "无需缴纳")
        for reason, n in exempt.items():
            summary_rows.append((reason, (reason, "—", n, "—", cash(ZERO))))
        if separate:
            summary_rows.append(("separate", ("已确认另行处理", "—", separate, "—", "—")))
        if pending:
            summary_rows.append(("pending", ("待复核", "—", len(pending), "—", "—")))
        # Skip empty tax-rate and base columns when the whole month has no taxable lines.
        self.summary_grid.setColumnHidden(1, not groups)
        self.summary_grid.setColumnHidden(3, not groups)
        populate(self.summary_grid, summary_rows)
        scope = "待复核记录单独列出，不计入已确认应纳额。" if pending else (
            "本月已核算完毕，可导出 Excel 底稿。" if not output else "底稿已保存，可从下方直接打开。")
        if separate:
            scope += f" 另有 {separate} 笔已确认另行处理。"
        inferred = sum(bool(r.vehicle.get("nominal_cc")) and bool(r.lines) for r in self.results)
        if inferred:
            scope += f" 其中 {inferred} 笔按车系标称排量计税，证载排量可在「车型与费用」补充。"
        self.scope.setText(scope)
        self.export_button.setIcon(icon("download", "white" if count else MUTED))
        self.export_button.setEnabled(bool(count))
        self.export_button.setText("导出待复核底稿" if pending else "导出 Excel 底稿")
        self.export_button.setToolTip("先导入本月销售表" if not count else
                                      "仅汇总已确认金额，待复核另列一页" if pending else "保存当月 Excel 底稿（Ctrl+E）")
        self.pending_title.setText(f"待复核 {len(pending)} 笔" if pending else "待复核")
        models = {model_key(r.sale.get("series"), r.sale.get("model")) for r in pending if self.needs_model(r)}
        hint = f"需核对 {len(models)} 种配置。双击补充后，同配置自动重算。" if models else "双击一行可处理单笔，缺多辆车的资料可一次导入。"
        self.pending_hint.setText(hint if pending else "")
        self.pending_hint.setVisible(bool(pending))
        self.model_button.setEnabled(bool(pending))
        self.review_button.setEnabled(bool(pending))
        populate(self.pending_grid, [
            (r.key, (r.sale.get("vin"), r.sale.get("invoice"), r.sale.get("model"), "；".join(r.issue)))
            for r in pending
        ], "本月没有待复核的销售，可以导出底稿。" if count else "本月还没有销售，请先导入销售表。", pick_first=True)
        self.populate_details()
        self.refresh_profiles()
        populate(self.import_grid, [
            (row["id"], (KINDS[row["kind"]], row["file"], row["sheet"], row["period"],
                         ("已确认" if row["period_confirmed"] else "待确认") if row["kind"] == "sales" else "—",
                         row["entries"]))
            for row in imports
        ], "导入的销售表、车辆资料和开票明细会保存在这里。")
        populate(self.history_grid, [
            ((row["period"], row["file"]), (row["period"], row["version"],
              cash(decimal(row["total"])) if row["total"] else "—", row["pending"], row["file"]))
            for row in self.db.history()
        ], "导出底稿后，可以在这里按月份查找和打开文件。", pick_first=True)
        self.update_history_actions()

    def populate_details(self, *_):
        query = self.search.text().strip().lower()
        items = []
        for result in self.results:
            sale = result.sale
            if self.status_filter.currentData() and result.status != self.status_filter.currentData():
                continue
            terms = [sale.get(field, "") for field in ("vin", "invoice", "series", "model", "order_date")]
            terms.extend(source.file for source in result.sources["sales"])
            if query and query not in " ".join(terms).lower():
                continue
            basic = next((line.rate for line in result.lines if line.name != "超豪华小汽车"), None)
            luxury = next((line.rate for line in result.lines if line.name == "超豪华小汽车"), None)
            items.append((result.key, (
                result.status, sale.get("vin"), sale.get("model"),
                cash(result.charges[0].amount) if result.charges and result.charges[0].title == "车款" else "—",
                cash(result.base), displacement(result.vehicle), rate_label(basic),
                rate_label(luxury), cash(result.amount),
            )))
        populate(self.detail_grid, items, "没有匹配的销售，请清空搜索或选择「全部状态」。"
                 if self.results else "本月还没有销售，请先导入销售表。", pick_first=True)
        self.detail_button.setEnabled(bool(items))
        self.detail_review.setEnabled(bool(items))
        self.filter_note.setText(f"显示 {len(items)} / {len(self.results)} 笔。筛选只影响当前列表，导出包含整月销售。")

    def refresh_profiles(self):
        profiles = self.db.profiles()
        pairs = {model_key(series, model): (series, model) for series, model in MODEL_NAMES}
        observed = {}
        needed = set()
        for result in self.results:
            series, model = result.sale.get("series", ""), result.sale.get("model", "")
            if not (series and model):
                continue
            key = model_key(series, model)
            pairs.setdefault(key, (series, model))
            if "vehicle" not in result.override:
                observed.setdefault(key, []).append(result.vehicle)
            if self.needs_model(result):
                needed.add(key)
        for key, profile in profiles.items():
            pairs[key] = (profile["series"], profile["model"])
        rows = []
        self.visible_profiles = {}
        for key, (series, model) in pairs.items():
            options = observed.get(key, [])
            profile = profiles.get(key) or standard_profile(series, model)
            variants = {(p.get("kind"), p.get("power"), p.get("cc")) for p in options if "cc" in p}
            if len(variants) <= 1 and options:
                profile = next((p for p in options if "cc" in p), options[0])
            if any(p.get("conflict") for p in options):
                state = "资料有冲突"
            elif key in needed:
                state = "需补充"
            elif key in profiles:
                state = "门店设置"
            elif len(variants) > 1:
                state = "按车辆识别"
                profile = {}
            elif profile_ready(profile):
                state = "自动识别"
            else:
                state = "暂不需要"
            self.visible_profiles[key] = profile
            rows.append(((series, model), (
                series, model, CLASS_NAMES.get(profile.get("kind"), "—"),
                displacement(profile), state, profile.get("basis", "—"), profile.get("ocn"),
                profile.get("certificate_model"),
            )))
        rows.sort(key=lambda item: item[1][4] not in ("需补充", "资料有冲突"))
        for column in (6, 7):
            self.profile_grid.setColumnHidden(column, not any(row[column] for _, row in rows))
        populate(self.profile_grid, rows, pick_first=True)

    @staticmethod
    def needs_model(result):
        return any("新车型待确认" in issue or issue == result.vehicle.get("conflict")
                   and "多条不一致" not in issue for issue in result.issue)

    def edit_profile(self, source=None):
        series, model, factory, vehicle, record = "", "", {}, None, None
        if source == self.profile_grid:
            pair = selected(source)
            if not pair:
                return
            series, model = pair
            vehicle = self.visible_profiles.get(model_key(series, model))
        elif source is not None:
            record = self.current.get(selected(source))
            if not record:
                return
            series, model = record.sale.get("series", ""), record.sale.get("model", "")
            matched = record.sources["selected"]["factory"]
            factory = matched.data if matched else {}
            vehicle = record.vehicle
        if ProfileDialog(self, self.db, series, model, factory, vehicle, record).exec():
            self.refresh()
            self.notice.setText("车型资料已更新，相关车辆已重新计算。")
            self.auto_export()

    def review(self, source):
        result = self.current.get(selected(source))
        if not result:
            self.notice.setText("请先选中一辆车。")
            return
        if ReviewDialog(self, self.db, result).exec():
            self.refresh()
            updated = self.current.get(result.key)
            if not updated:
                self.notice.setText("已按修改后的所属月重新计算，切换月份即可查看。")
            elif updated.issue:
                self.notice.setText("已保存。仍需核对  " + "；".join(updated.issue))
            else:
                self.notice.setText("复核已保存，已重新计算。")
            self.auto_export()

    def show_detail(self, *_):
        result = self.current.get(selected(self.detail_grid))
        if not result:
            self.notice.setText("请先选中一辆车。")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("查看计算过程")
        fit_dialog(dialog, 780, 620)
        layout = tab_layout(dialog)
        text = QTextBrowser()
        sale = result.sale
        lines = [
            f"{sale.get('model', '')}    {sale.get('vin', '')}",
            f"发票号 {sale.get('invoice', '—')}    税款所属月 {result.period}（{result.period_basis}）",
            f"订单日期 {sale.get('order_date', '—')}    开票日期 {result.invoice_date or '—'}",
            f"纳税义务日期 {result.liability_date or '—'}    制造日期 {result.manufacture or '—'}",
            f"车辆来源 {ORIGINS.get(result.origin, result.origin) or '—'}    排量 {displacement(result.vehicle)}",
            f"车型识别依据  {result.vehicle.get('basis') or '—'}    {result.identifier_basis}",
            f"进口日期  {result.import_date or '—'}",
            "",
        ]
        for charge in result.charges:
            convert = f" ÷（1 + {rate_label(charge.vat)}）" if charge.gross else "（已不含增值税）"
            lines.append(f"{charge.title}  {cash(charge.amount)}{convert} = {cash(charge.net)} 元"
                         + ("" if charge.included else "，本笔不计入税基"))
        lines.extend(("", f"计税金额  {cash(result.base)} 元"))
        lines.extend(f"{line.name}  {cash(line.base)} × {rate_label(line.rate)} = {cash(line.amount)} 元" for line in result.lines)
        lines.extend((f"{result.status}  {cash(result.amount)} 元", "；".join(result.issue) or result.reason, ""))
        lines.extend(f"{KINDS[kind]}  " + "；".join(row.label for row in result.sources[kind])
                     for kind in KINDS if result.sources[kind])
        if result.override.get("note"):
            lines.append("复核备注  " + result.override["note"])
        if result.policy:
            lines.extend((f"政策依据  {result.policy}", POLICY[result.policy], f"规则版本  {VERSION}"))
        text.setPlainText("\n".join(lines))
        layout.addWidget(text, 1)
        layout.addWidget(button("关闭", dialog.accept))
        dialog.exec()

    def save_fees(self):
        settings = {}
        for field, (vat, basis, included) in self.fee_controls.items():
            try:
                rate = decimal(vat.text())
                if not ZERO <= rate <= 100:
                    raise ValueError
            except (ArithmeticError, ValueError):
                QMessageBox.warning(self, "税率无效", "增值税率请输入0至100之间的数字。")
                return
            settings[field] = {"vat": str(rate), "gross": basis.currentData(), "included": included.isChecked()}
        self.db.set_setting("fees", settings)
        self.display_fees()
        if not self.fee_panel.isHidden():
            self.toggle_fees()
        self.refresh()
        self.notice.setText("费用口径已保存，历史导出的 Excel 文件仍保留当时的结果。")
        self.auto_export()

    def remove_import(self):
        import_id = selected(self.import_grid)
        if import_id is None:
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle("撤回导入")
        confirm.setTextFormat(Qt.TextFormat.PlainText)
        row = self.import_grid.currentRow()
        filename = self.import_grid.item(row, 1).text()
        sheet = self.import_grid.item(row, 2).text()
        confirm.setText(f"撤回「{filename}」中的工作表「{sheet}」？")
        confirm.setInformativeText("撤回后将自动重新计算。原始 Excel 文件会保留。")
        remove = confirm.addButton("撤回并重算", QMessageBox.ButtonRole.DestructiveRole)
        cancel = confirm.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        confirm.setDefaultButton(cancel)
        confirm.exec()
        if confirm.clickedButton() == remove:
            self.db.remove_import(import_id)
            self.refresh()

    def auto_export(self):
        folder = self.db.setting("auto_dir", "")
        if not folder or not self.results or any(r.issue or r.special_confirmed for r in self.results):
            return
        # Use the report's actual fields so that changing a source or a rate generates a new draft.
        signature = sha256(repr((VERSION, self.period, [detail_row(r) for r in self.results])).encode()).hexdigest()
        key = "auto_export:" + self.period
        previous = self.db.setting(key, {})
        directory = Path(folder)
        if (signature == previous.get("signature") and Path(previous["file"]).parent == directory
                and Path(previous["file"]).is_file()):
            self.refresh(output=previous["file"])
            return
        if not directory.is_dir():
            self.notice.setText("未自动导出。请在「车型与费用」更换文件夹，或用右上角按钮手动导出。")
            return
        for number in range(1, 10001):
            suffix = "" if number == 1 else f" ({number})"
            path = directory / f"{self.period}消费税申报底稿{suffix}.xlsx"
            try:
                # Reserve the name exclusively so two app instances cannot choose the same file.
                with path.open("xb"):
                    pass
            except FileExistsError:
                continue
            except OSError:
                self.notice.setText("无法自动保存。请检查文件夹写入权限，或点右上角手动导出。")
                return
            try:
                if self.save_report(str(path), automatic=True):
                    self.db.set_setting(key, {"signature": signature, "file": str(path)})
            finally:
                if path.is_file() and not path.stat().st_size:
                    path.unlink(missing_ok=True)
            return
        self.notice.setText("此文件夹中同名底稿过多，请手动导出。")

    def export(self):
        if not self.results:
            return
        suffix = "待复核底稿" if any(row.issue for row in self.results) else "申报底稿"
        name = Path(self.db.setting("output_dir", "")) / f"{self.period}消费税{suffix}.xlsx"
        target, _ = QFileDialog.getSaveFileName(self, "保存 Excel 底稿", str(name), "Excel (*.xlsx)")
        if not target:
            return
        if Path(target).suffix.lower() != ".xlsx":
            target += ".xlsx"
        self.save_report(target)

    def save_report(self, target, *, automatic=False):
        try:
            if Path(target).is_file():
                with open(target, "rb") as existing:
                    digest = file_digest(existing, "sha256").hexdigest()
                if self.db.has_imported(digest):
                    QMessageBox.warning(self, "请选择另一个文件名", "此文件已作为原始资料导入，请把底稿另存为新文件。")
                    return
            amount, pending = write_report(target, self.period, self.results)
            self.db.log_export(self.period, target, VERSION, "" if amount is None else amount, pending)
            self.db.set_setting("output_dir", str(Path(target).parent))
            self.refresh(output=target)
            prefix = "已自动导出" if automatic else "已导出"
            self.notice.setText(f"{prefix} {Path(target).name}" + (f"，另列待复核 {pending} 笔。" if pending else "。"))
            self.notice.setToolTip(target)
            return True
        except OSError as error:
            QMessageBox.warning(self, "无法保存底稿", f"请检查文件是否被 Excel 占用，或选择另一个保存位置。\n{error}")

    def open_history_period(self, *_):
        choice = selected(self.history_grid)
        if choice:
            self.month.setDate(QDate.fromString(choice[0] + "-01", "yyyy-MM-dd"))
            self.tabs.setCurrentIndex(0)

    def open_history_file(self):
        choice = selected(self.history_grid)
        if choice:
            self.open_file(choice[1])

    def open_last_export(self):
        self.open_file(self.last_output)

    def open_file(self, path):
        if not Path(path).is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(self, "找不到底稿", "文件可能已移动，请从对应月份重新导出。")


def configure(app: QApplication):
    app.setApplicationName("汽车消费税计算助手")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setWindowIcon(QIcon(artwork(LOGO, 64, 64)))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
