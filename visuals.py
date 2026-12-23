"""Тема и лёгкие векторные пиктограммы без сторонних зависимостей."""
from PySide6.QtGui import QIcon,QPixmap,QPainter,QPen,QColor,QPainterPath
from PySide6.QtCore import Qt,QRectF,QPointF
from ui import STYLE

DARK_MAP={
 "#f8f7f1":"#222922","#eeece3":"#1b241e","#e4e1d6":"#36443a","#403d32":"#eef1e7",
 "#343a2d":"#f0f1e5","#36372e":"#eef0e4","#38382f":"#efeee6","#817e6c":"#b0b9a7","#52694b":"#a6c39a",
 "#fffdf8":"#2a352c","#e4e2d8":"#3b493d","#e0ddd1":"#465447","#494a3d":"#e2e7dc",
 "#ebece0":"#3c4b3d","#c6ccba":"#687b65","#dce2d2":"#415641","#566b50":"#56794f",
 "#465b42":"#456a41","#e0e7d5":"#3c503b","#465d41":"#e1edd7","#e3e4d7":"#344436","#eeeee6":"#36483a",
 "#945148":"#f5b2a5","#fff8f4":"#4b302d","#ead9cd":"#6c4940","#dedfd2":"#63725f",
 "#e2e0d4":"#465447","#e4eadb":"#3c503b","#52684b":"#d2e6c7","#fffefa":"#29352b",
 "#b3c4a5":"#587655","#788e6d":"#9bbb8b","#dde6d4":"#465e43","#34382f":"#e9f0e2",
 "#f1efe6":"#253127","#c5c7b7":"#5b705b","#dae5d2":"#4a6448","#30442d":"#edf6e7",
 "#f0f2e9":"#303f32","#ebe9e1":"#435142","#e8ecdf":"#344c36","#43553e":"#d8e8d1","#eeeeE3":"#39483b",
 "#91a485":"#8ab27c"
}

def theme_style(dark):
    extra="""
QFrame#recipeCard[hover="true"] {border:1px solid #9aad8d;}
QLabel#photoBadge {background:#fffdf8;color:#5d5c50;padding:4px 7px;border-radius:5px;margin:7px;}
QLabel#rating {color:#8e7242;font-size:12px;}
QLabel#statValue {font-family:Georgia;font-size:31px;color:#52694b;}
QLabel#dangerText {color:#945148;}
QLabel#avatar {background:#e0e7d5;border-radius:36px;font-family:Georgia;font-size:35px;color:#52694b;}
QLabel#timerValue {font-family:'Consolas';font-size:48px;font-weight:500;color:#52694b;}
QFrame#dayPanel {background:#fffdf8;border:1px solid #e4e2d8;border-radius:9px;}
QPushButton#nav {padding:8px 9px;}
QPushButton#nav:hover {background:#e3e4d7;}
QProgressBar {min-height:12px;}
QCalendarWidget QToolButton {color:#494a3d;}
QCalendarWidget QAbstractItemView {background:#fffdf8;selection-background-color:#566b50;selection-color:#ffffff;}
"""
    style=STYLE+extra
    if dark:
        for a,b in DARK_MAP.items(): style=style.replace(a,b)
        style+= "QPushButton#heart {color:#bad1af;} QPushButton#heart:checked {color:#fff;}"
        style=style.replace("#5d5c50","#dce7d7").replace("#8e7242","#dac38c").replace("#9aad8d","#82a078")
    return style

def glyph(name,dark=False,accent=False):
    pix=QPixmap(48,48); pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.scale(2,2)
    color=QColor("#ecf2e6" if accent else "#bbd1b1" if dark else "#52674d")
    p.setPen(QPen(color,1.65,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    def line(x,y,a,b): p.drawLine(QPointF(x,y),QPointF(a,b))
    def rect(x,y,w,h): p.drawRoundedRect(QRectF(x,y,w,h),2,2)
    if name=="home":
        line(3,11,12,3);line(12,3,21,11);rect(6,10,12,11);line(10,21,10,15);line(10,15,14,15);line(14,15,14,21)
    elif name=="book":
        rect(3,4,18,16);line(12,4,12,20);line(6,8,9,8);line(15,8,18,8)
    elif name=="heart":
        path=QPainterPath(QPointF(12,20));path.cubicTo(0,12,2,4,8,5);path.cubicTo(10,5,11,7,12,8);path.cubicTo(13,7,14,5,16,5);path.cubicTo(22,4,24,12,12,20);p.drawPath(path)
    elif name=="bookmark":
        path=QPainterPath(QPointF(6,4));path.lineTo(18,4);path.lineTo(18,20);path.lineTo(12,15);path.lineTo(6,20);path.closeSubpath();p.drawPath(path)
    elif name=="draft":
        rect(5,3,14,18);line(8,8,16,8);line(8,12,16,12);line(8,16,12,16)
    elif name=="ai":
        for a,b,c,d in [(12,2,12,22),(2,12,22,12),(5,5,19,19),(5,19,19,5)]:line(a,b,c,d)
        p.setBrush(color);p.drawEllipse(QRectF(9,9,6,6))
    elif name=="calendar":
        rect(3,5,18,16);line(3,10,21,10);line(8,2,8,7);line(16,2,16,7)
        for x in (7,12,17):
            for y in (14,18):p.drawPoint(QPointF(x,y))
    elif name=="cart":
        line(2,4,5,4);line(5,4,8,16);line(8,16,18,16);line(18,16,21,7);line(6,7,21,7)
        p.drawEllipse(QRectF(7,19,3,3));p.drawEllipse(QRectF(16,19,3,3))
    elif name=="clock":
        p.drawEllipse(QRectF(3,3,18,18));line(12,7,12,12);line(12,12,16,14)
    elif name=="chart":
        line(4,3,4,21);line(4,21,21,21)
        for x,y in [(7,13),(12,7),(17,10)]:rect(x,y,3,20-y)
    elif name=="gear":
        p.drawEllipse(QRectF(5,5,14,14));p.drawEllipse(QRectF(9,9,6,6))
        for a,b,c,d in [(12,2,12,5),(12,19,12,22),(2,12,5,12),(19,12,22,12),(4,4,7,7),(17,17,20,20),(4,20,7,17),(17,7,20,4)]:line(a,b,c,d)
    elif name=="plus":line(12,4,12,20);line(4,12,20,12)
    elif name=="leaf":
        # Открытая книга с тремя струйками пара. Ключ оставлен для совместимости.
        for side in (-1,1):
            p.save()
            p.translate(12,0)
            p.scale(side,1)
            page=QPainterPath(QPointF(0,12))
            page.quadTo(4,9,10,10)
            page.lineTo(10,20)
            page.quadTo(4,19,0,22)
            page.closeSubpath()
            p.drawPath(page)
            p.restore()
        for x,y in ((8,3.5),(12,1.4),(16,3.5)):
            steam=QPainterPath(QPointF(x,7.4))
            steam.cubicTo(x+2,6,x-2,y+1.6,x,y)
            p.drawPath(steam)
    elif name=="person":
        p.drawEllipse(QRectF(8,3,8,8));p.drawRoundedRect(QRectF(4,13,16,8),4,4)
    elif name=="file":
        rect(5,3,14,18);line(8,8,16,8);line(8,12,16,12);line(8,16,13,16)
    elif name=="logout":
        rect(3,4,10,16);line(9,12,21,12);line(17,8,21,12);line(17,16,21,12)
    elif name=="grid":
        for x in (4,13):
            for y in (4,13):rect(x,y,7,7)
    elif name=="list":
        for y in (6,12,18):line(7,y,20,y);p.drawPoint(QPointF(4,y))
    p.end();return QIcon(pix)
