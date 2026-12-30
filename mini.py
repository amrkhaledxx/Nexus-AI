"""User-opened local voice console. No microphone is started by displaying it."""
from design import *
import math,time

def tint(state,light=False):
    if light:return "#087a95"
    return {"Listening":"#4effca","Dictating":"#4effca","Awaiting wake":"#80c4ff",
        "Thinking":"#b8a1ff","Transcribing":"#b8a1ff","Executing":"#ffc37e","Speaking":"#63c7ff",
        "Recoverable Error":"#ffa18f","Paused":"#98b1cc"}.get(state,"#59f1ff")

class Mini(QWidget):
    def __init__(self,owner):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.owner=owner;self.compact=False;self.drag=None;self.placed=False
        self.setWindowTitle("Nexus AI • Mini")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.tick=QTimer(self);self.tick.timeout.connect(self.update)
        self.live=btn("Live",owner.start_live,tip="Toggle Live voice")
        self.wake=btn("Wake",lambda:owner.start_live(True),tip="Toggle Hey Nexus")
        self.stop=btn("Stop",owner.cancel,name="panic",tip="Cancel activity and turn the mic off")
        self.expand=btn("↗",owner.full_view,tip="Open conversation")
        self.fold=btn("−",self.flip,tip="Fold to an orb or show controls")
        self.setStyleSheet("""QPushButton{font:600 13px 'Segoe UI';background:#172d44;color:#dbf6ff;
            border-radius:10px;border:1px solid #274762;} QPushButton:hover{background:#275774;}
            QPushButton#panic{background:#482833;color:#ffb9b3;border-color:#73424b;}
            QPushButton#panic:hover{background:#773641;}""")
        for b in (self.live,self.wake,self.stop,self.expand,self.fold):
            b.setParent(self);b.setMinimumHeight(0);b.setFocusPolicy(Qt.NoFocus)
        self.arrange()
        for key,fn in [("Escape",owner.cancel),("Alt+M",owner.full_view)]:
            QShortcut(QKeySequence(key),self,activated=fn)
    def arrange(self):
        self.setFixedSize(122 if self.compact else 397,151 if self.compact else 120)
        for b in (self.live,self.wake,self.expand):b.setVisible(not self.compact)
        self.fold.setText("+" if self.compact else "−")
        if self.compact:
            self.fold.setGeometry(89,7,26,26);self.stop.setGeometry(22,111,78,29)
        else:
            self.expand.setGeometry(347,14,33,31);self.fold.setGeometry(308,14,33,31)
            for i,b in enumerate((self.live,self.wake,self.stop)):b.setGeometry(111+i*92,71,85,33)
    def flip(self):
        self.compact=not self.compact;self.arrange();self.constrain(self.pos())
    def constrain(self,p):
        area=(QApplication.screenAt(p) or self.screen()).availableGeometry()
        self.move(max(area.left(),min(area.right()-self.width()+1,p.x())),
                  max(area.top(),min(area.bottom()-self.height()+1,p.y())))
    def showEvent(self,event):
        if not self.placed:
            g=self.owner.screen().availableGeometry()
            self.move(g.right()-self.width()-23,g.top()+35);self.placed=True
        self.constrain(self.pos());self.sync()
    def hideEvent(self,event):self.tick.stop()
    def closeEvent(self,event):
        if self.owner.isHidden():self.owner.full_view()
        event.accept()
    def sync(self):
        if not self.isVisible():return
        o=self.owner
        self.live.setText("End live" if o.hand and not o.wait_wake else "Live")
        self.wake.setText("Disarm" if o.hand and o.wait_wake else "Wake")
        interval=(46 if o.hand or o.recording or o.status.text() in ("Thinking","Executing","Speaking") else 100) if o.core.motion else 1000
        if self.tick.interval()!=interval or not self.tick.isActive():self.tick.start(interval)
        self.update()
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.drag=e.globalPosition().toPoint()-self.pos()
    def mouseMoveEvent(self,e):
        if self.drag is not None:self.constrain(e.globalPosition().toPoint()-self.drag)
    def mouseReleaseEvent(self,e):self.drag=None
    def mouseDoubleClickEvent(self,e):self.owner.full_view()
    def paintEvent(self,event):
        o=self.owner;state=o.status.text();accent=QColor(tint(state))
        t=time.monotonic() if o.core.motion else 0
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        def ink(a):
            c=QColor(accent);c.setAlpha(int(a));return c
        box=QLinearGradient(0,0,self.width(),self.height())
        for k,c in [(0,"#fa173149"),(.5,"#f60f1b2c"),(1,"#f91c1c37")]:box.setColorAt(k,QColor(c))
        p.setPen(QPen(ink(110),1));p.setBrush(box)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),29,29)
        p.save();p.translate(60 if self.compact else 56,46 if self.compact else 59)
        r=34 if self.compact else 40
        p.scale(r/40,r/40)
        a=QRadialGradient(-6,-6,50);a.setColorAt(0,ink(129));a.setColorAt(.56,ink(34));a.setColorAt(1,ink(0))
        p.setBrush(a);p.setPen(Qt.NoPen);p.drawEllipse(QPointF(),49,49);p.setBrush(Qt.NoBrush)
        for i in range(14):
            p.save();p.rotate(i*12+t*26)
            h=24+8*math.sin(t*2+i*.41)+min(6,o.core.level*8)
            p.setPen(QPen(ink(85+65*math.cos(i*.38+t)),1.05));p.drawEllipse(QPointF(),34,h);p.restore()
        for i in range(3):
            p.setPen(QPen(ink(180),1.5));p.drawArc(QRectF(-42,-42,84,84),int(16*(120*i-t*37)),1150)
        for i in range(-3,4):
            amp=3+(4+min(8,o.core.level*27))*abs(math.sin(t*4+i*.81))
            p.setPen(QPen(QColor("#edffff"),2,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(QPointF(i*4,-amp),QPointF(i*4,amp))
        p.restore()
        active=o.recording or o.hand
        p.setPen(accent);p.setFont(QFont("Segoe UI",9,QFont.DemiBold))
        mic="MIC ON" if o.recording else "ARMED" if active else "MIC OFF"
        if self.compact:
            p.drawText(QRect(2,85,118,23),Qt.AlignCenter,mic);return
        p.drawText(112,28,"N E X U S    /    "+mic)
        p.setPen(QColor("#f3f8ff"));p.setFont(QFont("Segoe UI",12,QFont.DemiBold))
        detail=state
        if o.focus_deadline:
            secs=max(0,math.ceil(o.focus_deadline-time.monotonic()))
            detail+=f"   ·   {secs//60:02d}:{secs%60:02d}"
        elif o.active_mode:detail+="   ·   "+o.active_mode
        p.drawText(111,54,p.fontMetrics().elidedText(detail,Qt.ElideRight,256))
