"""Иллюстрация для окна входа. Рисуется средствами Qt без внешних файлов."""
from math import sin, cos, pi
from PySide6.QtCore import Qt, QTimer, QElapsedTimer, QRectF, QPointF
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen
from PySide6.QtWidgets import QWidget

class PanAnimation(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(234)
        self.setAccessibleName("Сковорода с овощами")
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            scale = min(self.width()/360, self.height()/250)
            p.translate(self.width()/2, self.height()/2)
            p.scale(scale, scale)
            p.translate(-180, -125)
            self.draw(p, self.clock.elapsed()/1000)
        finally:
            p.end()

    @staticmethod
    def draw(p,t):
        def oval(x,y,w,h,color):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(x,y),w,h)
        def stroke(x,y,a,b,w,color):
            p.setPen(QPen(QColor(color),w,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x,y),QPointF(a,b))
        def basil(x,y,angle,size):
            p.save()
            p.translate(x,y)
            p.rotate(angle)
            p.scale(size,size)
            leaf=QPainterPath(QPointF(-15,0))
            leaf.cubicTo(-7,-13,9,-12,17,0)
            leaf.cubicTo(8,11,-8,12,-15,0)
            p.fillPath(leaf,QColor('#78965f'))
            stroke(-14,0,9,0,1.5,'#dbe5b8')
            p.restore()
        phase=t*2*pi/2.8
        oval(172,125,139,110,'#e1e6d4')
        oval(165,227,105,8,'#ced5be')
        for x,y,r in ((61,109,4),(264,54,3),(94,41,2),(292,117,2)):
            oval(x,y+3*sin(phase+x),r,r,'#a5b18d')
        for x,y in ((85,70),(243,29),(302,92)):
            d=4+1.6*sin(phase+y)
            stroke(x-d,y,x+d,y,2,'#bf914c')
            stroke(x,y-d,x,y+d,2,'#bf914c')
        p.save()
        p.translate(161,174+3*cos(phase))
        p.rotate(3*sin(phase))
        stroke(75,2,156,-32,14,'#394f3c')
        stroke(101,-11,151,-31,5,'#849576')
        body=QPainterPath(QPointF(-94,-6))
        body.lineTo(-84,27)
        body.quadTo(0,67,84,27)
        body.lineTo(94,-6)
        p.fillPath(body,QColor('#52674d'))
        oval(0,-6,94,35,'#8b9c7e')
        oval(0,-7,86,28,'#344a3b')
        for i,x in enumerate((-57,-23,14,48)):
            oval(x,4*sin(i*3.8),12,7,('#dc7860','#ecc069')[i%2])
            basil(x+5,-6,35*i,.52)
        p.restore()
        def toss(offset,height):
            u=(t/2.8+offset)%1
            return 162-height*4*u*(1-u)
        x=120+10*sin(phase)
        y=toss(.24,76)
        oval(x,y,17,16,'#ce5742')
        oval(x-5,y-5,5,3,'#f69c78')
        basil(x,y-15,-12,.53)
        p.save()
        p.translate(165+8*sin(phase+.7),toss(.45,112))
        p.rotate(18+28*sin(phase))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#e8a448'))
        p.drawRoundedRect(QRectF(-11,-11,22,22),4,4)
        stroke(-6,-6,5,-6,2,'#ffda8c')
        p.restore()
        basil(211+6*cos(phase),toss(.65,85),-38+25*sin(phase),1.1)
