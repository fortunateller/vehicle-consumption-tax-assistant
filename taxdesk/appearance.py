"""Shared visual language for the Windows desktop client."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

INK = "#153948"
TEAL = "#08675F"
MUTED = "#526C77"
AMBER = "#94500A"
PATHS = {
    "home": "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10",
    "review": "M5 4h14v16H5z M9 2v4h6V2z M9 13l2 2 4-5",
    "list": "M4 5h1 M4 12h1 M4 19h1 M9 5h11 M9 12h11 M9 19h11",
    "settings": "M3 6h6m4 0h8M3 17h11m4 0h3 M13 6a2.5 2.5 0 1 1 -5 0a2.5 2.5 0 1 1 5 0 M19 17a2.5 2.5 0 1 1 -5 0a2.5 2.5 0 1 1 5 0",
    "history": "M3 5v5h5 M3 10a9 9 0 1 1 1 7 M12 7v5l3 2",
    "book": "M12 6Q8 3 2 5v14q6-2 10 1q4-3 10-1V5q-6-2-10 1v14",
    "left": "M15 5l-7 7 7 7",
    "right": "M9 5l7 7-7 7",
    "download": "M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5",
    "upload": "M12 16V3m-5 5 5-5 5 5 M4 15v5h16v-5",
    "folder": "M2 17V5h7l2 3h9v3M2 19l3-8h17l-3 8z",
    "check": "M4 12l5 5 11-11",
    "done": "M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0 M8 12l3 3 5-6",
    "info": "M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0 M12 11v5 M12 8v.1",
    "warn": "M11 4q1-2 2 0l9 15q.5 1-1 1H3q-1.5 0-1-1z M12 9v4 M12 16v.1",
    "search": "M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15l6 6",
    "calendar": "M3 5h18v16H3z M7 3v4 M17 3v4 M3 10h18 M8 15h2 M14 15h2",
    "file": "M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h6",
    "shield": "M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M8 12l3 3 5-6",
}

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
<rect x="1" y="1" width="46" height="46" rx="12" fill="#08675f"/>
<g stroke="#fff" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" fill="none">
<path d="M9 30V20l4-8h21l5 8v10H9z M10 20h28 M14 25h4 M30 25h4 M13 30v3m22-3v3"/>
<path stroke="#a1f1ce" d="M17 38h14"/></g></svg>"""

# Artwork is embedded so a portable copy works without external fonts, files or network access.
ARRIVAL = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 172">
<circle cx="181" cy="87" r="82" fill="#e1f3ee"/>
<path fill="#e6f3f1" d="M47 138V97h25V72h24v66zm201 0V89h24V59h23v30h18v49z"/>
<g stroke="#acd9cf" stroke-linecap="round" stroke-width="2" fill="none">
<path d="M35 143h289 M75 54h19m-10-7h21 M258 32h18m-9-7h19 M55 117h28m195-15h21"/>
<path d="M312 72v10m-5-5h10M111 28v8m-4-4h8"/></g>
<ellipse cx="170" cy="150" rx="123" ry="6" fill="#d7ede8"/>
<g stroke="#1b6665" stroke-width="2.5" stroke-linejoin="round">
<rect x="145" y="14" width="100" height="116" rx="9" fill="#fff"/>
<path d="M155 14h80q10 0 10 10v13H145V24q0-10 10-10z" fill="#178276"/>
<path d="M159 25h26" stroke="white" stroke-width="3" stroke-linecap="round"/>
<path d="M157 49h76v53h-76z M157 62h76M157 75h76M157 88h76M183 49v53M209 49v53" stroke="#a3cfc7" stroke-width="2" fill="none"/>
<circle cx="247" cy="59" r="19" fill="#f8d791" stroke="#fff" stroke-width="4"/>
<path d="M239 59l6 6 10-12" stroke="#684921" stroke-width="3.5" stroke-linecap="round" fill="none"/>
</g>
<g stroke="#18495a" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round">
<path d="M62 126l5-27 34-6 26-17q9-5 24-5h30q13 0 23 8l29 20 39 8q12 3 13 12l3 15q-9 6-20 6H78l-16-5z" fill="#60bdac"/>
<path d="M110 98l22-17q6-4 17-4h9v21zM166 77h15q10 0 20 8l17 13h-52z" fill="#f4fffd"/>
<path d="M69 104l16 2-3 9H66m216-1h-17l5 8h14" fill="#fff1cc"/>
<path d="M130 134h92m-63-30v23m-26-19h8m48 0h8" fill="none"/>
<path d="M70 127h212" stroke="#297c75" stroke-width="2"/>
<circle cx="106" cy="133" r="17" fill="#234e5c"/><circle cx="245" cy="133" r="17" fill="#234e5c"/>
<circle cx="106" cy="133" r="8" fill="#e8f5f5"/><circle cx="245" cy="133" r="8" fill="#e8f5f5"/>
</g></svg>"""


def artwork(svg, width, height, scale=2):
    pixmap = QPixmap(width * scale, height * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode("utf-8")).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def icon(name, color=TEAL):
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
    <path d="{PATHS[name]}" stroke="{color}" stroke-width="1.9" fill="none"
    stroke-linecap="round" stroke-linejoin="round"/></svg>"""
    return QIcon(artwork(svg, 24, 24))


STYLE = """
QMainWindow, QDialog, QWidget#canvas { background: #f1f5f7; color: #153948; }
QWidget { color: #153948; font-size: 14px; }
QLabel { background: transparent; }
QFrame#bar, QFrame#paper, QWidget#sheet, QScrollArea, QTabWidget::pane { background: white; }
QFrame#bar { border-bottom: 1px solid #dae4e7; }
QFrame#paper, QScrollArea { border: 1px solid #d7e3e6; border-radius: 10px; }
QLabel#hero { font-size: 21px; font-weight: 700; color: #133d48; }
QLabel#heading { font-size: 17px; font-weight: 700; }
QLabel#strong { font-size: 15px; font-weight: 700; }
QLabel#muted, QLabel#small { color: #526c77; }
QLabel#small { font-size: 13px; }
QLabel#total { color: #08675f; font-size: 26px; font-weight: 700; }
QLabel#pending { color: #904d07; font-size: 15px; font-weight: 700; }
QLabel#success { color: #08675f; font-weight: 600; }
QFrame#line { background: #dce7eb; border: none; }
QFrame#alert { background: #fff3dd; border-radius: 7px; }
QFrame#drop { background: #f9fdfc; border: 1px dashed #75aea5; border-radius: 12px; }
QFrame#drop[active="true"] { background: #dcf5eb; border: 2px dashed #08675f; }
QPushButton { background: white; color: #244c58; border: 1px solid #bdced3;
              border-radius: 6px; padding: 6px 13px; font-weight: 600; min-height: 23px; }
QPushButton:hover, QPushButton#link:hover { background: #e9f5f2; border-color: #7cafa9; }
QPushButton:pressed { background: #d5ece6; }
QPushButton:disabled { color: #728892; border-color: #d8e2e6; background: #f2f5f6; }
QPushButton#primary, QDialogButtonBox QPushButton:default {
    background: #08675f; color: white; border: 1px solid #08675f; }
QPushButton#primary:hover, QDialogButtonBox QPushButton:default:hover { background: #07534c; }
QPushButton#primary:pressed { background: #064841; }
QPushButton#primary:disabled { background: #edf2f3; color: #68808a; border-color: #dde6e9; }
QPushButton#link { color: #08675f; background: transparent; border-color: transparent; padding: 4px 7px; }
QPushButton#link:checked { background: #def1eb; }
QPushButton#warning { color: white; background: #934d0b; border-color: #934d0b; }
QPushButton#warning:hover { background: #733904; }
QPushButton:focus, QPushButton#link:focus, QPushButton#primary:focus, QPushButton#warning:focus {
    border: 2px solid #3b8cbe; padding: 5px 12px; }
QPushButton#link:focus { padding: 3px 6px; }
QFrame#monthBox { background: #f5f9fa; border: 1px solid #c5d6db; border-radius: 7px; }
QFrame#monthBox QPushButton { padding: 4px; border: none; background: transparent; }
QFrame#monthBox QPushButton:hover, QFrame#monthBox QPushButton:focus { background: #d8eae7; }
QDateEdit#month { background: transparent; border: none; font-size: 16px; font-weight: 700; padding: 1px; }
QDateEdit#month:focus { background: #d8eae7; }
QTabWidget::pane { border: 1px solid #d7e3e6; border-radius: 9px; }
QTabWidget#sections::pane { border: none; background: transparent; }
QTabBar::tab { padding: 10px 15px; background: transparent; color: #425e6b; border-bottom: 3px solid transparent; }
QTabBar::tab:hover { color: #07645c; background: #e4f1ee; }
QTabBar::tab:selected { color: #08675f; border-bottom-color: #0b8075; font-weight: 700; }
QTabBar::tab:focus { background: #daebe8; }
QTableWidget { background: white; alternate-background-color: #f6f9fa; color: #193d4b;
    border: 1px solid #dbe5e8; border-radius: 7px; selection-background-color: #dcf1ed; selection-color: #103e42; }
QTableWidget::item { border: none; padding: 0 7px; }
QTableWidget::item:hover { background: #edf6f5; }
QHeaderView::section { background: #eaf1f4; color: #345260; padding: 8px 6px; border: none; font-weight: 600; }
QLineEdit, QSpinBox, QDateEdit, QComboBox, QTextBrowser { color: #153948; background: white;
    border: 1px solid #bbced4; border-radius: 6px; padding: 5px 8px; min-height: 23px;
    selection-color: white; selection-background-color: #08675f; placeholder-text-color: #607781; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: #12776d; }
QLineEdit:disabled, QSpinBox:disabled { background: #eef2f4; }
QGroupBox { margin-top: 13px; border: 1px solid #d7e3e6; border-radius: 7px; padding-top: 12px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
QToolTip { background: #173d49; color: white; padding: 5px; border: 0; }
"""
