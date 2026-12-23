from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "SAME digital"
LOGO = Path(__file__).with_name("logo.png")

STYLE = """
QWidget {font: 14px "Segoe UI", "DejaVu Sans"; color: #203549;}
QMainWindow, #body {background: #f4f7fa;}
#rail {background: #102b3d;}
#rail QLabel#brand {font-size: 19px;font-weight: 700;color:white;}
#rail QLabel {color: #bfd1df;}
#rail QPushButton {text-align:left; padding:13px 16px;border:none;color:#d6e3eb;
background:transparent;font-weight:500;}
#rail QPushButton:hover {background:#1d3c50;}
#rail QPushButton:checked {background:#195965;color:white;font-weight:600;}
#heading {font-size:27px;font-weight:700;}
#subheading {font-size:17px;font-weight:600;}
#muted {color:#526a7e;}
#panel, QTableView {background:white;border:1px solid #dbe4eb;border-radius:10px;}
QPushButton {font-weight:600;background:white;border:1px solid #cbd8df;
border-radius:7px;padding:9px 14px;}
QPushButton:hover {background:#e8f3f4;}
QPushButton#primary {background:#08776e;color:white;border:1px solid #08776e;}
QPushButton#primary:hover {background:#08635b;}
QPushButton:disabled, QPushButton#primary:disabled {background:#e7edf1;
color:#6c7e8a;border-color:#dbe4eb;}
QLineEdit,QSpinBox,QDateEdit,QComboBox {background:white;border:1px solid #c6d5df;
border-radius:6px;padding:8px;}
QDateEdit:disabled {background:#f4f7fa;color:#718392;}
QLineEdit:focus,QSpinBox:focus,QComboBox:focus {border-color:#08776e;}
QHeaderView::section {background:#e9f0f5;border:none;padding:11px;
color:#42596a;font-weight:600;}
QTableView {selection-background-color:#d6f2ed;selection-color:#193748;
alternate-background-color:#f6f9fc;}
QProgressBar {background:#dce6ed;border:none;border-radius:3px;max-height:6px;}
QProgressBar::chunk {background:#0a9386;border-radius:3px;}
"""


def sidebar_logo() -> QPixmap:
    svg = b"""<svg xmlns="http://www.w3.org/2000/svg" width="90" height="90"
    viewBox="14 14 100 100" stroke-linejoin="round" stroke-linecap="round" fill="none">
      <path d="M22 42V22H42 M86 22H106V42 M22 86V106H42 M86 106H106V86"
            stroke="white" stroke-width="5"/>
      <rect x="38" y="28" width="52" height="72" rx="5" fill="white"/>
      <path d="M49 42H79 M49 52H79 M49 76H79 M49 86H69"
            stroke="#89a9c9" stroke-width="4"/>
      <path d="M20 64H108" stroke="#23d6c0" stroke-width="7"/>
    </svg>"""
    pixmap = QPixmap()
    pixmap.loadFromData(svg)
    pixmap.setDevicePixelRatio(2)
    return pixmap


def icon(name: str, color: str = "#d1e6ec", size: int = 22) -> QIcon:
    paths = {
        "files": "M6 3h8l5 5v13H6ZM14 3v6h5M9 13h7M9 17h5",
        "pending": "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 7v6m0 3v1",
        "history": "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2",
        "reports": "M3 3v18h18M8 16v-5m5 5V5m5 11V8",
        "verify": "M16 16l5 5M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M7 10l2 2 4-4",
        "encounters": "M8 4H5v17h14V4h-3M9 2h6v4H9zM8 13l3 3 5-6",
        "people": "M9 4a4 4 0 1 0 0 8a4 4 0 1 0 0-8M2 21v-2a7 5 0 0 1 14 0v2M16 5a4 4 0 0 1 0 7m2 3q4 1 4 6",  # noqa: E501
        "settings": "M3 6h4m4 0h10M3 18h10m4 0h4M9 4a2 2 0 1 0 0 4a2 2 0 1 0 0-4M15 16a2 2 0 1 0 0 4a2 2 0 1 0 0-4",  # noqa: E501
        "folder": "M2 6q0-2 2-2h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2ZM2 10h20",
    }
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}"
    viewBox="0 0 24 24"><path d="{paths[name]}" fill="none" stroke="{color}"
    stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7"/></svg>"""
    pixmap = QPixmap()
    pixmap.loadFromData(svg.encode())
    return QIcon(pixmap)


def label(text: str, style: str = "muted") -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(True)
    return widget


def button(text: str, primary: bool = False) -> QPushButton:
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def panel() -> tuple[QWidget, QVBoxLayout]:
    widget = QWidget()
    widget.setObjectName("panel")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(21, 20, 21, 20)
    layout.setSpacing(14)
    return widget, layout


class Table(QTableWidget):
    def __init__(self, headers: list[str], *, alternate_columns: bool = False) -> None:
        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(39)
        self.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.horizontalHeader().setStretchLastSection(True)
        self.setShowGrid(False)
        self.setAlternatingRowColors(not alternate_columns)
        self._alternate_columns = alternate_columns
        if alternate_columns:
            self.setStyleSheet("QTableWidget::item {padding: 0 6px;}")
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def append_row(self, values: list[str]) -> None:
        index = self.rowCount()
        self.insertRow(index)
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if self._alternate_columns and column % 2:
                item.setBackground(QColor("#e9eef3"))
            self.setItem(index, column, item)
