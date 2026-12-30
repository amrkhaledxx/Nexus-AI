"""One high-impact capability. No arguments accepted from the user or model."""
import os,re,subprocess,time
from pathlib import Path
from PySide6.QtWidgets import QDialog,QPushButton
from PySide6.QtCore import QTimer
from design import label,layout,btn
from assets import HIDE

def exact_request(raw):
    return bool(re.fullmatch(r"shut +down +my +laptop[.!]?",raw.strip(),re.I|re.ASCII))

def windows_shutdown():
    # Windows implies /f for a positive timeout. Use zero and never pass /f.
    exe=Path(os.environ["SystemRoot"])/"System32"/"shutdown.exe"
    r=subprocess.run([str(exe),"/s","/t","0"],shell=False,creationflags=HIDE,
                     capture_output=True,timeout=10)
    if r.returncode: raise RuntimeError("Windows declined the shutdown request.")

class PowerPrompt(QDialog):
    def __init__(self,parent,token,seconds=25):
        super().__init__(parent)
        self.setWindowTitle("Nexus AI   /   Power")
        self.setMinimumWidth(470)
        self.token=token
        self.deadline=time.monotonic()+seconds
        self.approved=False
        box=layout(self,True,24,15)
        box.addWidget(label("Shut down this laptop?","title"))
        text=label("Save your work first. Windows will begin shutting down immediately after you confirm. Speech cannot confirm this action.")
        text.setWordWrap(True);box.addWidget(text)
        self.counter=label("","muted");box.addWidget(self.counter)
        self.no=btn("Cancel",self.reject)
        self.yes=btn("Shut down now",self.confirm_once,"stop","stop")
        self.yes.setAutoDefault(False);self.yes.setDefault(False)
        self.no.setAutoDefault(True);self.no.setDefault(True);self.no.setFocus()
        row=layout(None,False);row.addWidget(self.no);row.addWidget(self.yes);box.addLayout(row)
        self.timer=QTimer(self);self.timer.timeout.connect(self.expire);self.timer.start(150)
        self.expire()
    def expire(self):
        remain=self.deadline-time.monotonic()
        if self.token.is_set() or remain<=0:self.reject()
        self.counter.setText("Cancels automatically in "+str(max(0,int(remain+.99)))+" s")
    def confirm_once(self):
        if self.token.is_set() or time.monotonic()>=self.deadline or self.approved:
            self.reject();return
        self.approved=True;self.accept()
    def done(self,result):
        self.timer.stop()
        super().done(result)
