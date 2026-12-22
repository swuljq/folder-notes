"""Shared controls, typography and vector artwork for Folder Notes."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QPushButton

ACCENT = "#6055D9"
INK = "#20243A"
MUTED = "#69728A"

# Paths on a 24-unit grid.
PATHS = {
    "plus": "M12 5v14M5 12h14",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
    "notes": "M4 5q0-2 2-2h12q2 0 2 2v14q0 2-2 2H6q-2 0-2-2ZM8 8h8M8 12h8M8 16h4",
    "tag": "M3 4h9l9 9-8 8-10-10ZM8 8h.2",
    "settings": "M4 7h5m5 0h6M4 17h8m5 0h3M14 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0M17 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0",
    "import": "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    "export": "M12 15V3M7 8l5-5 5 5M4 15v5h16v-5",
    "edit": "M4 16 16 4q1.5-1.5 3 0l1 1q1.5 1.5 0 3L8 20l-5 1ZM14 6l4 4M13 20h8",
    "open": "M3 18V5h7l2 2h7v3M3 19l3-8h16l-3 8Z",
    "preview": "M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "move": "M4 7h16l-4-4M20 17H4l4 4",
    "trash": "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
    "check": "M5 12l5 5 9-10",
}


@lru_cache(maxsize=128)
def icon(name, color=MUTED):
    color = QColor(color).name()
    if name == "folder":
        art = f"""
        <defs><linearGradient id="front" x2="0" y2="1">
        <stop stop-color="{QColor(color).lighter(125).name()}"/>
        <stop offset="1" stop-color="{color}"/></linearGradient></defs>
        <path fill="{QColor(color).darker(112).name()}" d="M1 18V5q0-2 2-2h6l3 2.5h9q2 0 2 2V18Z"/>
        <rect x="3" y="7" width="18" height="9" rx="1" fill="white"/>
        <rect x="1" y="9" width="22" height="12" rx="2" fill="url(#front)"/>
        <path stroke="white" stroke-width="1.3" stroke-linecap="round" d="M14 16h5M14 18h3"/>"""
    else:
        art = (f'<path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.8" '
               'stroke-linecap="round" stroke-linejoin="round"/>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24">{art}</svg>'
    image = QPixmap(96, 96)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(image)


def label(text, role):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    return widget


def button(text, slot, symbol=None, role=""):
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setAutoDefault(False)
    if symbol:
        color = {"PrimaryBtn": "white", "DangerBtn": "#C43951"}.get(role, MUTED)
        widget.setIcon(icon(symbol, color))
        widget.setIconSize(QSize(18, 18))
    widget.clicked.connect(slot)
    return widget


STYLE = """
QMainWindow, QDialog, QWidget#Page {background: white;}
QWidget {color: #20243A; font-family: "Microsoft YaHei UI"; font-size: 13px;
         selection-background-color: #6055D9; selection-color: white;}
QLabel, QCheckBox {background: transparent;}
QLabel#Heading {font-size: 23px; font-weight: bold;}
QLabel#Brand {font-family: "Segoe UI"; font-size: 19px; font-weight: bold;}
QLabel#FieldLabel {font-weight: bold; color: #404760;}
QLabel#AppSubtitle {font-size: 12px; color: #69728A;}
QLabel#Count {font-family: "Segoe UI"; font-size: 15px; color: #69728A;}
QFrame#Sidebar {background: #F5F6FC; border-right: 1px solid #E7E9F3;}
QFrame#Line {background: #E8EAF2; border: none;}
QListView {background: transparent; border: none; outline: none;}
QListWidget#Tags::item {height: 36px; padding-left: 8px; border-radius: 8px; color: #49526B;}
QListWidget#Tags::item:hover {background: #ECEEF8;}
QListWidget#Tags::item:selected {background: #E5E4FC; color: #5044C4; font-weight: bold;}
QListWidget#Tags::item:selected:focus {background: #DCD9FC;}
QLineEdit, QComboBox, QSpinBox, QTextEdit {
    background: #F8F9FC; border: 1px solid #E2E5EF; border-radius: 8px;
    padding: 0 10px; min-height: 36px; placeholder-text-color: #828AA0;
}
QTextEdit {padding: 10px; font-size: 14px;}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus {
    background: white; border: 1px solid #8278EB;
}
QComboBox::drop-down {border: none; width: 32px;}
QSpinBox::up-button, QSpinBox::down-button {border: none; width: 26px;}
QComboBox::down-arrow, QSpinBox::down-arrow {image: url("@icons/down.svg"); width: 14px; height: 14px;}
QSpinBox::up-arrow {image: url("@icons/up.svg"); width: 14px; height: 14px;}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {background: #E5E4FC;}
QCheckBox {spacing: 8px;}
QCheckBox::indicator {width: 16px; height: 16px; border: 1px solid #AAB0C4; border-radius: 5px;}
QCheckBox::indicator:checked {background: #6055D9; border-color: #6055D9; image: url("@icons/tick.svg");}
QComboBox QLineEdit {border: none; padding: 0; min-height: 22px;}
QComboBox QAbstractItemView {background: white; color: #20243A;}
QPushButton {
    padding: 0 14px; min-height: 34px; background: white; color: #384058;
    border: 1px solid #DFE2ED; border-radius: 8px;
}
QPushButton:hover {background: #F3F3FC; border-color: #C9C9E9;}
QPushButton:pressed {background: #E6E7F6;}
QPushButton#PrimaryBtn {color: white; background: #6055D9; border-color: #6055D9; font-weight: bold;}
QPushButton#PrimaryBtn:hover {background: #5146C6;}
QPushButton#PrimaryBtn:pressed {background: #4237AE;}
QPushButton#DangerBtn {color: #C43951; border-color: transparent; background: transparent;}
QPushButton#DangerBtn:hover {background: #FFF0F3;}
QPushButton#Nav {text-align: left; background: transparent; border-color: transparent; padding: 0 10px;}
QPushButton#Nav:hover {background: #ECEEF8;}
QPushButton#Nav:checked {color: #5044C4; background: #E5E4FC; font-weight: bold;}
QPushButton:focus, QPushButton#Nav:focus, QPushButton#DangerBtn:focus {border-color: #8278EB;}
QPushButton#PrimaryBtn:focus {border-color: #282064;}
QPushButton:disabled, QPushButton#DangerBtn:disabled {color: #888FA2;}
QGroupBox {background: white; border: 1px solid #E3E6F0; border-radius: 12px;
           font-weight: bold; font-size: 15px; margin-top: 10px; padding: 17px 10px 6px;}
QGroupBox::title {subcontrol-origin: margin; left: 14px; padding: 0 6px;}
QFrame#PreviewBackdrop {
    border-radius: 10px;
    background: qlineargradient(x1:0, y1:0.45, x2:1, y2:0.66,
        stop:0 #B8D9FD, stop:0.36 #DFEBFE, stop:0.361 #C5C6F9,
        stop:0.68 #9891E6, stop:0.681 #E4D7FE, stop:1 #FCD8DD);
}
QSlider:horizontal {min-height: 22px;}
QSlider::groove:horizontal {height: 6px; border-radius: 3px; background: #E4E6F3;}
QSlider::sub-page:horizontal {background: #6055D9; border-radius: 3px;}
QSlider::handle:horizontal {
    background: white; border: 3px solid #6055D9; width: 12px; margin: -6px 0; border-radius: 9px;
}
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {border-color: #4035AB; background: #E4E1FF;}
QScrollArea {background: white; border: none;}
QScrollBar:vertical {width: 9px; background: transparent; margin: 0;}
QScrollBar::handle:vertical {background: #D2D5E5; min-height: 30px; border-radius: 4px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height: 0;}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background: transparent;}
""".replace("@icons", (Path(__file__).resolve().parent / "icons").as_posix())
