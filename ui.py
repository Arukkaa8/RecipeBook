from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QPainter, QColor, QPainterPath
from PySide6.QtWidgets import (QLabel,QPushButton,QFrame,QVBoxLayout,QHBoxLayout,QWidget,
    QScrollArea,QSizePolicy,QComboBox,QLineEdit,QTextEdit,QSpinBox)
from database import image_for

STYLE = """
QWidget { color:#403d32; font-family:'Segoe UI', 'Arial'; font-size:13px; }
QMainWindow, QWidget#page, QWidget#canvas, QDialog { background:#f8f7f1; }
QFrame#sidebar {background:#eeece3; border-right:1px solid #e4e1d6;}
QLabel#logo {font-family:Georgia,'Times New Roman';font-size:28px;color:#343a2d;}
QLabel#heading {font-family:Georgia,'Times New Roman';font-size:32px;color:#36372e;}
QLabel#section {font-family:Georgia,'Times New Roman';font-size:22px;color:#36372e;}
QLabel#cardTitle {font-family:Georgia,'Times New Roman';font-size:18px;color:#38382f;}
QLabel#muted {color:#817e6c;font-size:12px;}
QLabel#tiny {color:#817e6c;font-size:11px;}
QLabel#good {color:#52694b;font-weight:600;}
QFrame#panel,QFrame#recipeCard {background:#fffdf8;border:1px solid #e4e2d8;border-radius:10px;}
QPushButton {background:#fffdf8;border:1px solid #e0ddd1;border-radius:6px;padding:9px 12px;color:#494a3d;}
QPushButton:hover {background:#ebece0;border-color:#c6ccba;}
QPushButton:pressed {background:#dce2d2;}
QPushButton#primary {background:#566b50;border:1px solid #566b50;color:#fff;padding:10px 16px;font-weight:600;}
QPushButton#primary:hover {background:#465b42;}
QPushButton#nav {background:transparent;border:0;text-align:left;padding:11px 10px;border-radius:6px;}
QPushButton#nav:checked {background:#e0e7d5;color:#465d41;font-weight:600;}
QPushButton#nav:hover {background:#e3e4d7;}
QPushButton#flat {background:transparent;border:0;padding:6px;text-align:left;}
QPushButton#flat:hover {background:#eeeee6;}
QPushButton#danger {color:#945148;background:#fff8f4;border-color:#ead9cd;}
QPushButton#heart {background:#fffdf8;border:1px solid #dedfd2;border-radius:16px;font-size:20px;padding:0px;color:#566b50;}
QPushButton#heart:checked {background:#566b50;color:white;}
QPushButton#chip {background:transparent;border:1px solid #e2e0d4;padding:6px 11px;border-radius:12px;font-size:12px;}
QPushButton#chip:checked {background:#e4eadb;color:#52684b;border-color:#e4eadb;}
QLineEdit,QTextEdit,QComboBox,QSpinBox {background:#fffefa;border:1px solid #e0ddd1;border-radius:6px;padding:8px;selection-background-color:#b3c4a5;}
QLineEdit:focus,QTextEdit:focus,QComboBox:focus,QSpinBox:focus {border:1px solid #788e6d;}
QComboBox QAbstractItemView {background:#fffefa;selection-background-color:#dde6d4;selection-color:#34382f;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {width:10px;background:#f1efe6;}
QScrollBar::handle:vertical {background:#c5c7b7;min-height:24px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QTableWidget {selection-background-color:#dae5d2;selection-color:#30442d;background:#fffdf8;alternate-background-color:#f0f2e9;border:1px solid #e4e2d8;gridline-color:#ebe9e1;}
QHeaderView::section {background:#e8ecdf;border:0;padding:8px;color:#43553e;font-weight:600;}
QCheckBox {spacing:8px;}
QProgressBar {border:0;border-radius:5px;background:#eeeeE3;text-align:center;}
QProgressBar::chunk {background:#91a485;border-radius:5px;}
"""

def label(text="",name="",wrap=False):
    w=QLabel(str(text))
    w.setTextFormat(Qt.TextFormat.PlainText)
    if name: w.setObjectName(name)
    w.setWordWrap(wrap)
    return w

def button(text, callback=None, name=""):
    b=QPushButton(text)
    if name: b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if callback:
        def safe_click(_=False):
            import sqlite3
            from PySide6.QtWidgets import QMessageBox
            try:callback()
            except (sqlite3.Error,ValueError,OSError) as e:QMessageBox.warning(b,"Ошибка",str(e))
        b.clicked.connect(safe_click)
    return b

def panel(title=None):
    box=QFrame(); box.setObjectName("panel")
    lay=QVBoxLayout(box); lay.setContentsMargins(18,16,18,16); lay.setSpacing(10)
    if title: lay.addWidget(label(title,"section",True))
    return box,lay

def row():
    r=QHBoxLayout(); r.setSpacing(9); return r

def combo(values,selected=None):
    c=QComboBox(); c.addItems(list(values))
    if selected is not None:
        if selected not in values and selected: c.addItem(selected)
        c.setCurrentText(selected)
    return c

def textedit(text="",placeholder="",height=90):
    t=QTextEdit(); t.setPlainText(text); t.setPlaceholderText(placeholder); t.setFixedHeight(height)
    return t

def scrollable():
    scroll=QScrollArea(); scroll.setWidgetResizable(True)
    page=QWidget(); page.setObjectName("canvas")
    lay=QVBoxLayout(page); lay.setContentsMargins(26,20,26,20); lay.setSpacing(12)
    scroll.setWidget(page)
    return scroll,lay

class FoodPhoto(QLabel):
    """Фото с корректным обрезанием под прямоугольник любого размера."""
    def __init__(self,recipe,height=165,parent=None):
        super().__init__(parent); self.recipe=recipe; self.path=image_for(recipe)
        self.pix=QPixmap(str(self.path)) if self.path else QPixmap()
        self.setMinimumWidth(1); self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path=QPainterPath(); path.addRoundedRect(self.rect().adjusted(0,0,-1,-1),9,9)
        p.setClipPath(path); p.fillRect(self.rect(),QColor("#e9e7dc"))
        if not self.pix.isNull():
            scaled=self.pix.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((self.width()-scaled.width())//2,(self.height()-scaled.height())//2,scaled)
        else:
            p.setPen(QColor("#888775")); font=p.font(); font.setPointSize(12); p.setFont(font)
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,"Фото не добавлено")
        p.end()
