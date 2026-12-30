"""Original high-DPI vector controls for Nexus desktop."""
import math,time,random
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer

ICONS={
"logo":"M3 19V5l5-2 8 11V5l5-2v15l-5 3L8 10v9z",
"chat":"M5 4h14q2 0 2 2v10q0 2-2 2h-9l-6 3V6q0-2 1-2Z M8 9h9m-9 4h5",
"apps":"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
"folder":"M2 6q0-2 2-2h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2z M3 10h18",
"timer":"M5 13a7 7 0 1 0 14 0a7 7 0 1 0 -14 0M10 2h4m-2 0v4m0 7 3-3m2-3 2-2",
"history":"M3 10a9 9 0 1 1 1 7M3 5v5h5M12 7v6l4 2",
"settings":"M3 6h4m4 0h10M3 18h9m4 0h5M7 6a2 2 0 1 0 4 0a2 2 0 1 0-4 0M12 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0M3 12h12m4 0h2m-6 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
"pulse":"M2 12h5l3-9 4 18 3-9h5",
"mic":"M9 6a3 3 0 0 1 6 0v6a3 3 0 1 1-6 0z M5 11v1a7 7 0 0 0 14 0v-1m-7 8v3m-3 0h6",
"send":"M12 20V4m-7 7 7-7 7 7",
"plus":"M12 5v14M5 12h14",
"stop":"M6 6h12v12H6z",
"sound":"M3 9h4l5-5v16l-5-5H3z M16 8q4 4 0 8m3-11q6 7 0 14",
"muted":"M3 9h4l5-5v16l-5-5H3z M16 9l6 6m0-6-6 6",
"screen":"M3 8V4h5m8 0h5v4M3 16v4h5m8 0h5v-4M7 8h10v8H7z",
"attach":"M20 11 11 20a5 5 0 0 1-7-7L14 3a3.5 3.5 0 0 1 5 5L9 18a2 2 0 0 1-3-3l9-9",
"download":"M4 14v5h16v-5M12 3v12m-5-5 5 5 5-5",
"shield":"M12 2 3 6v5q0 7 9 11 9-4 9-11V6z M8 12l3 3 5-6",
"copy":"M8 8h12v13H8z M4 15V3h11",
"bin":"M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
"arrow":"M5 19 19 5M6 5h13v13",
"code":"M7 7l-5 5 5 5m10-10 5 5-5 5m-3-14-4 18",
"book":"M4 4h5l3 2 3-2h5v15h-5l-3 2-3-2H4z M12 6v15"
}
def icon(key,color="#8da5bf",size=20):
    src=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[key]}" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pm=QPixmap(size*2,size*2);pm.fill(Qt.transparent)
    p=QPainter(pm);QSvgRenderer(src.encode()).render(p);p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)
def label(text,name=""):
    l=QLabel(text)
    l.setTextFormat(Qt.PlainText)
    l.setObjectName(name)
    return l
def btn(title,fn=None,key="",name="",tip="",height=38):
    b=QPushButton(title)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    b.setMinimumHeight(height)
    if fn: b.clicked.connect(lambda:fn())
    if key:
        b.setProperty("iconName",key)
        b.setIcon(icon(key))
        b.setIconSize(QSize(19,19))
    if tip: b.setToolTip(tip);b.setAccessibleName(tip)
    return b
def panel(name="panel"):
    w=QFrame();w.setObjectName(name);return w
def layout(parent=None,vertical=True,m=0,space=8):
    box=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    box.setContentsMargins(m,m,m,m);box.setSpacing(space)
    return box

def style(light=False,scale=0):
    bg,side,box,hover,line,ink,muted,cyan,active=("#f3f7fc","#ffffff","#ffffff","#e8f3fb","#d8e4ef","#152a41","#526b83","#007a89","#dbf4f8") if light else ("#090f19","#0d1521","#111c2b","#19283b","#203044","#e8f1fc","#8ea4bb","#5de4e7","#10313c")
    return f"""
    QWidget {{color:{ink};font: {14+scale}px 'Segoe UI';}}
    QMainWindow,QDialog,QMessageBox,QWidget#root,QScrollArea {{background:{bg};}}
    QFrame#side {{background:{side};border-right:1px solid {line};}}
    QFrame#telemetry {{background:{side};border-left:1px solid {line};}}
    QFrame#card,QFrame#composer,QListWidget,QPlainTextEdit,QTextEdit,QTextBrowser,QComboBox,QLineEdit,QSpinBox, QComboBox QAbstractItemView {{background:{box};border:1px solid {line};border-radius:10px;padding:8px;selection-background-color:#285a83;}}
    QFrame#composer {{border:1px solid {('#9fc3d2' if light else '#2c475b')};border-radius:21px;padding:0px;}}
    QLineEdit#entry, QTextBrowser#chat {{background:transparent;border:0;padding:3px;}}
    QLabel,QCheckBox,QFrame#panel {{background:transparent;}}
    QLabel#muted {{color:{muted};font-size:{12+scale}px;}}
    QLabel#eyebrow {{color:{muted};font:600 {10+scale}px 'Segoe UI';letter-spacing:1.5px;}}
    QLabel#small {{color:{cyan};font:600 {11+scale}px 'Segoe UI';letter-spacing:1px;}}
    QLabel#title {{font-size:{18+scale}px;font-weight:600;}}
    QLabel#hero {{font-size:{28+scale}px;font-weight:600;}}
    QLabel#brand {{font:700 20px 'Segoe UI';letter-spacing:3px;}}
    QPushButton {{background:{box};border:1px solid {line};border-radius:9px;padding:5px 11px;font-weight:500;}}
    QPushButton#nav,QPushButton#plain {{background:transparent;border:0;color:{muted};}}
    QPushButton#nav,QPushButton#selected {{text-align:left;padding-left:13px;}}
    QPushButton#selected,QPushButton#soft {{background:{active};color:{cyan};border:1px solid {active};}}
    QPushButton:hover,QPushButton#nav:hover,QPushButton#plain:hover {{background:{hover};color:{ink};}}
    QPushButton:pressed {{border:1px solid {cyan};}}
    QPushButton#primary {{background:#5de4e7;color:#08242d;border:0;font-weight:650;border-radius:12px;}}
    QPushButton#primary:hover {{background:#89f9f3;}}
    QPushButton#stop {{color:{('#9e353b' if light else '#ffacaa')};background:{('#ffecec' if light else '#321e2a')};border:0;}}
    QPushButton:disabled {{color:{muted};}}
    QCheckBox {{spacing:8px;padding:5px;}}
    QListWidget::item {{padding:8px;}}
    QListWidget::item:selected {{color:{cyan};background:{active};}}
    QScrollBar:vertical {{width:6px;background:transparent;}}
    QScrollBar::handle:vertical {{background:{line};border-radius:3px;min-height:24px;}}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0;}}
    QScrollArea {{border:none;}}
    QToolTip {{background:{box};color:{ink};border:1px solid {line};padding:5px;}}
    """

class Core(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(132);self.setMaximumHeight(248)
        self.light=False;self.state="Idle";self.level=0.
        self.tick=QTimer(self);self.tick.timeout.connect(self.update)
        self.motion=True
        self.tick.start(90)
        rng=random.Random(173)
        self.stars=[(rng.random()*6.283,rng.uniform(54,114),rng.uniform(.45,1.45)) for _ in range(175)]
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width()/2,self.height()/2)
        k=min(self.height()/245,self.width()/420);p.scale(k,k)
        t=time.monotonic() if self.motion else 0
        active=self.state in ("Speaking","Thinking","Listening","Executing","Transcribing")
        t*=1.9 if active else .55
        from mini import tint
        accent=tint(self.state,self.light)
        def color(alpha,base=accent):
            c=QColor(base);c.setAlpha(int(alpha));return c
        def ring(r,start,size,alpha,w=1):
            p.setPen(QPen(color(alpha),w));p.drawArc(QRectF(-r,-r,2*r,2*r),int(start*16),int(size*16))
        g=QRadialGradient(0,0,130)
        g.setColorAt(0,color(70));g.setColorAt(.56,color(30));g.setColorAt(1,color(0))
        p.setPen(Qt.NoPen);p.setBrush(g);p.drawEllipse(QPointF(),130,130)
        for a,r,d in self.stars:
            angle=a+t*.065
            p.setBrush(color(90+65*math.sin(a+t+r)))
            p.drawEllipse(QPointF(math.cos(angle)*r,math.sin(angle)*r),d,d)
        p.setBrush(Qt.NoBrush)
        for r in (71,83,100): ring(r,0,360,45)
        for i in range(96):
            ring(92,3.75*i,1 if i%4 else 2,55 if i%4 else 150,1 if i%4 else 2.5)
        for i in range(3):
            ring(84,120*i+t*28,62,195,1.4)
            ring(101,120*i-t*17,18,155)
            ring(72,i*120-t*36,54,205)
        for j in range(22):
            path=QPainterPath()
            for i in range(161):
                a=i*math.pi/80
                r=51+6*math.sin(3*a+t+j*.17)+4*math.cos(5*a-j*.22+t*.9)+self.level*8
                x=r*math.cos(a);y=r*math.sin(a)*(.85+.14*math.sin(2*a+j*.13+t*.75))
                if i==0:path.moveTo(x,y)
                else:path.lineTo(x,y)
            p.setPen(QPen(color(110+80*math.cos(j*.25+t),accent if j<13 else ("#586dd7" if self.light else "#6e8fff")),1.15));p.drawPath(path)
        for i in range(-7,8):
            h=(4+12*math.cos(i/5)**2)*(.4+.6*abs(math.sin(i*.65+t*3)))+self.level*11
            p.setPen(QPen(color(230),2.35,Qt.SolidLine,Qt.RoundCap));p.drawLine(QPointF(i*3.8,-h),QPointF(i*3.8,h))
        p.end()

class Trace(QWidget):
    def __init__(self,color,bar=False):
        super().__init__()
        self.color=color;self.bar=bar;self.values=[]
        self.setFixedHeight(25 if bar else 36)
    def push(self,v):
        self.values=(self.values+[float(v)])[-44:];self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        c=QColor(self.color)
        p.setPen(QPen(c,1.6))
        pts=[]
        for i,v in enumerate(self.values):
            x=w-2-(len(self.values)-i-1)*(w-4)/43
            if self.bar:
                dy=max(1,v*(h-3)/2)
                p.drawLine(QPointF(x,h/2-dy),QPointF(x,h/2+dy))
            else: pts.append(QPointF(x,h-2-(h-4)*v/100))
        if pts:
            if len(pts)>1: p.drawPolyline(QPolygonF(pts))
            else: p.drawPoint(pts[0])
            grad=QLinearGradient(0,0,0,h)
            c.setAlpha(78);grad.setColorAt(0,c);c.setAlpha(3);grad.setColorAt(1,c)
            p.setBrush(grad);p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF(pts+[QPointF(w,h),QPointF(pts[0].x(),h)]))
        p.end()
