"""Direct writing is available only in a user-started Live voice session."""
import time
from dataclasses import replace
from PySide6.QtCore import QTimer
import direct,field
from conversation import words,STOPS
from design import label

from chat_intent import parse_chat
from contact_review import ContactReview

class DirectVoice(ContactReview):
    def setup_direct(self,box):
        self.direct_ticket=None;self.direct_status="";self.status_until=0
        self.voice_origin=None
        self.direct_label=label("","muted")
        self.direct_label.setWordWrap(True);self.direct_label.setMaximumWidth(390)
        self.direct_label.hide()
        box.addWidget(self.direct_label)
        self.direct_clock=QTimer(self);self.direct_clock.setInterval(240)
        self.direct_clock.timeout.connect(self.check_direct)
    def reset_direct(self):
        self.clear_contact()
        self.chat_spelling=None
        self.direct_ticket=None;self.direct_status="";self.status_until=0
        self.direct_clock.stop();self.direct_label.hide()
    def check_direct(self):
        if self.contact_pending:
            if time.monotonic()>=self.contact_pending:self.cancel_contact()
            return
        ticket=self.direct_ticket
        if ticket:
            now=time.monotonic()
            target=field.foreground()
            same=target==ticket.target or (ticket.phase=="select" and target and target[:2]==ticket.target[:2])
            if not same or now>=ticket.expires or not self.hand or self.wait_wake:
                self.reset_direct()
                if self.hand:
                    self.cancel()
                    self.notify("Field changed or confirmation expired. Mic off. Check the text in the app.")
                return
            self.paint_direct()
        elif self.status_until<time.monotonic():self.reset_direct()
    def paint_direct(self):
        ticket=self.direct_ticket
        msg=self.direct_status
        if ticket:
            prefix={"chat":"WhatsApp","here":"Direct writing","search":"Search"}[ticket.mode]
            if ticket.who:prefix+="  ·  "+ticket.who
            msg=prefix+"  ·  "+str(max(0,int(ticket.expires-time.monotonic())))+"s\n"+msg
            if ticket.phase=="search":msg+="\n"+ticket.body
        self.direct_label.setText(msg)
        self.direct_label.setVisible(bool(msg))
        if self.voice_bar.isVisible():self.sync_voice_bar()
        return msg
    def direct_result(self,msg,ticket):
        self.reset_direct()
        if self.hand:
            self.direct_status=msg;self.direct_ticket=ticket
            self.status_until=time.monotonic()+9
            self.direct_clock.start()
            msg=self.paint_direct()
        self.state("Idle")
        self.notify(msg);self.resume_listen()
    def direct_voice(self,line,weak):
        if self.wait_wake or not self.hand:return False
        old=self.direct_ticket
        if self.contact_reply(line,weak):return True
        if not line.strip():return False
        hint=parse_chat(line) if old is None else None
        if hint and (weak or hint.approximate or hint.retry):
            self.review_contact(hint,weak);return True
        if old and (weak or words(line) in direct.CANCEL or words(line) in STOPS):
            self.cancel()
            self.notify("Voice confirmation cancelled. Text in the app was left untouched.")
            return True
        if weak:
            if direct.CONFIRM.fullmatch(line.strip()) or direct.CONFIRM_SEARCH.fullmatch(line.strip()):
                self.cancel();self.notify("Unclear confirmation. Nothing submitted.");return True
            return False
        if old and time.monotonic()>=old.expires:
            self.cancel();self.notify("Confirmation expired. Check the app.");return True
        if old:
            follow=direct.followup(old,line)
            if not follow:
                self.reset_direct()
                self.direct_result("Confirmation dismissed. Nothing sent. Repeat a new command if needed.",None)
                return True
            req,op=follow
        else:
            if direct.CONFIRM.fullmatch(line.strip()) or direct.CONFIRM_SEARCH.fullmatch(line.strip()):
                self.direct_result("No verified message or search is waiting for confirmation.",None)
                return True
        target=field.foreground()
        if not isinstance(target,tuple) or len(target)!=3:target=None
        app=direct.wa_app(self.engine.apps)
        if not old:
            foreground_chat=bool(app and target and direct.matches(target[0],app))
            req=direct.request(line,foreground_chat,bool(target))
            if hint and (not req or req.mode!="chat" or not req.who or req.body):
                self.review_contact(hint);return True
            if not req:return False
            op="probe" if req.mode=="search" or not req.body else "write"
        from controls import can_type
        if target and not can_type(self.store,self.engine.apps,target):
            self.cancel();self.notify("Typing into this app is disabled.");return True
        if req.mode=="chat" and app and not self.store.get("app."+app.key+".write",True):
            self.cancel();self.notify("WhatsApp writing disabled.");return True
        if self.voice_origin and self.voice_origin[0]==self.turn and self.voice_origin[1]!=target:
            self.cancel();self.notify("The active window changed while listening. Repeat the request.");return True
        if old and old.phase=="select" and target and target[:2]==old.target[:2]:
            old=replace(old,target=target)
        if op=="query":
            if not direct.eligible(req.body) or len(req.body)>512:
                self.cancel();self.notify("Please use a short search without sensitive data.");return True
            self.direct_result("Review the search below. Say “confirm search” to fill the box.",
                replace(old,phase="search",body=req.body,expires=time.monotonic()+30))
            return True
        self.reset_direct()
        turn,token=self.fresh()
        self.state("Checking chat" if op=="send" else "Checking field")
        def run():
            try:
                with self.lock:
                    if token.is_set():return
                    from word_field import editor,insert
                    word=editor(self.engine.apps,target) if req.mode=="here" and op=="write" and not old else None
                    def allowed():
                        return (not direct.permission(self.store,"here") and can_type(self.store,self.engine.apps,target)
                            and direct.eligible(req.body))
                    if word:
                        status=insert(word,target,req.body,token,allowed)
                        out=("Inserted into the blank Word document." if status=="inserted" else direct.RESULTS.get(status,direct.RESULTS["verify"]),None)
                    else:out=direct.execute(req,target,old,op,self.store,app,self.engine.desktop,token)
            except Exception:out=(direct.RESULTS["verify"],None)
            if token.is_set():return
            if hint and not old and out[0] in (direct.RESULTS["recipient"],direct.RESULTS["ambiguous"]):
                self.events.emit(turn,"ReviewName",hint)
            else:self.events.emit(turn,"DirectResult",out)
        self.bg(run)
        return True
