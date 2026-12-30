"""Confirm one contact name, separately from dictating or sending any message."""
import re,time
import direct
from chat_intent import parse_chat,approved_open,valid_name
from conversation import STOPS,words
from design import panel,layout,btn,label,QLineEdit,QCheckBox,QTimer,Qt

class ContactReview:
    def setup_contact(self,mid):
        self.contact_pending=None;self.chat_spelling=None
        self.contact_panel=panel("card");mid.addWidget(self.contact_panel)
        box=layout(self.contact_panel,True,10,5)
        self.contact_heading=label("WHATSAPP   /   REVIEW CONTACT","eyebrow")
        box.addWidget(self.contact_heading)
        row=layout(None,False,0,6);box.addLayout(row)
        self.contact_name=QLineEdit()
        self.contact_name.setMaxLength(80);self.contact_name.setMinimumHeight(36)
        self.contact_name.setPlaceholderText("Exact WhatsApp display name")
        self.contact_name.setAccessibleName("WhatsApp display name")
        self.contact_name.textEdited.connect(self.edit_contact)
        # Only a deliberate button click or a new, exact voice command opens a chat.
        self.contact_open=btn(" Open chat",self.approve_contact,"chat","primary",height=36)
        row.addWidget(self.contact_name,1)
        row.addWidget(btn("Cancel",self.cancel_contact,"","soft",height=36))
        row.addWidget(self.contact_open)
        self.remember_spelling=QCheckBox("Remember this spelling locally for future reviews")
        box.addWidget(self.remember_spelling)
        self.contact_find=QCheckBox("Search inside WhatsApp if the chat is not visible")
        self.contact_find.toggled.connect(self.search_choice)
        box.addWidget(self.contact_find)
        self.contact_timer=QTimer(self);self.contact_timer.setSingleShot(True)
        self.contact_timer.timeout.connect(self.cancel_contact)
        self.contact_panel.hide()
    def clear_contact(self):
        if self.contact_pending is None:return
        self.contact_pending=None;self.contact_timer.stop()
        self.contact_panel.hide();self.contact_name.clear();self.contact_find.setChecked(False)
        self.remember_spelling.setChecked(False);self.heard_name=""
        self.entry.show()
    def cancel_contact(self):
        self.cancel();self.notify("Chat request cancelled. Nothing opened or sent.")
        self.entry.setFocus()
    def edit_contact(self,_):
        if not self.contact_pending:return
        if self.hand or self.recording:
            self.cancel(False);self.hand=False;self.wait_wake=False
            self.reset_contact_notice();self.state("Idle")
        self.contact_open.setEnabled(valid_name(self.contact_name.text().strip()))
        self.contact_name.setAlignment(Qt.AlignRight if re.match("[ء-ي]",self.contact_name.text()) else Qt.AlignLeft)
        self.contact_timer.start(45000)
        self.contact_pending=time.monotonic()+45
        self.notify("Check the spelling in WhatsApp, then choose Open chat. Microphone off.")
    def reset_contact_notice(self):
        self.direct_status="";self.direct_clock.stop();self.direct_label.hide()
    def search_choice(self,_):
        if self.contact_pending:self.edit_contact(None)
    def review_contact(self,hint,weak=False):
        self.review_view()
        # The display name is never sent to the model or persisted in history.
        spelling=self.chat_spelling
        self.chat_spelling=None
        english=spelling[1] if spelling and spelling[0]==self.turn else ""
        name=english if english and valid_name(english) else hint.name
        self.cancel(False);self.reset_direct()
        self.weak=False;self.entry.clear()
        from intent import norm
        self.heard_name=norm(hint.name)
        self.remember_spelling.setEnabled(not self.store.get("private"))
        saved=self.store.all("contact_names").get(self.heard_name) if not self.store.get("private") else None
        if saved and valid_name(saved):name=saved
        self.contact_pending=time.monotonic()+45
        self.contact_timer.start(45000)
        self.contact_name.setText(name)
        self.contact_name.setAlignment(Qt.AlignRight if re.match("[ء-ي]",name) else Qt.AlignLeft)
        self.contact_open.setEnabled(valid_name(name))
        self.contact_heading.setText("WHATSAPP   /   CHECK THE NAME" if weak or hint.approximate or english else "WHATSAPP   /   OPEN CHAT")
        self.contact_find.setEnabled(self.store.get("web",False))
        self.contact_find.setToolTip("Available when search is allowed in Settings. Only searches the verified WhatsApp chat list.")
        self.contact_find.setText("Search inside WhatsApp if the chat is not visible" if self.contact_find.isEnabled() else "Enable search in Settings to look beyond visible chats")
        self.entry.hide();self.contact_panel.show()
        if self.hand:
            self.last_voice=time.monotonic()
            self.direct_status="WhatsApp • "+name+"\nCheck the name. Say “Open chat” or “Cancel”."
            if english:self.direct_status+=" Heard: "+hint.name
            self.status_until=self.contact_pending
            self.direct_clock.start()
            self.paint_direct()
        else:
            self.contact_name.setFocus();self.contact_name.selectAll()
        self.state("Idle")
        msg=("Heard “"+hint.name+"”. " if english else "")+"Check the exact name as it appears in WhatsApp. Opening a chat may mark messages as read."
        self.notify(msg)
        self.resume_listen()
    def contact_reply(self,line,weak):
        if not self.contact_pending:return False
        if not line.strip():self.resume_listen();return True
        if weak or words(line) in STOPS|direct.CANCEL or time.monotonic()>=self.contact_pending:
            self.cancel_contact();return True
        if approved_open(line):
            self.approve_contact();return True
        correction=re.fullmatch(r"(?:name is|the name is|الاسم|اسمه|اسم الشات) +(.+)",line.strip().rstrip(".!"),re.I)
        if correction and valid_name(correction[1]):
            from chat_intent import ChatName
            self.review_contact(ChatName(correction[1]));return True
        self.cancel_contact()
        return True
    def approve_contact(self):
        if self.contact_pending is None:return
        if time.monotonic()>=self.contact_pending:return self.cancel_contact()
        name=self.contact_name.text().strip()
        if not valid_name(name):
            self.notify("Enter the exact contact name without commands.");return
        if self.remember_spelling.isChecked() and not self.store.get("private"):
            from ears import valid_pair
            if not valid_pair(self.heard_name,name):return self.notify("Cannot save sensitive text.")
            prev=self.store.all("contact_names").get(self.heard_name)
            if prev and prev!=name and not self.confirm("Replace the locally saved spelling?"):return
            self.store.put("contact_names",self.heard_name,name)
        search=self.contact_find.isChecked()
        app=direct.wa_app(self.engine.apps)
        by_voice=self.hand
        self.reset_direct()
        turn,token=self.fresh()
        self.state("Opening chat")
        def run():
            try:
                with self.lock:
                    if token.is_set():return
                    status=direct.open_chat(name,search,self.store,app,self.engine.desktop,token,by_voice)
            except Exception:status="WhatsApp did not confirm the chat. Choose the conversation manually."
            if not token.is_set():self.events.emit(turn,"DirectResult",(status,None))
        self.bg(run)
    def typed_chat(self,line):
        if self.attached is not None or self.engine.pending:return False
        hint=parse_chat(line)
        if not hint:return False
        self.review_contact(hint,self.weak)
        return True
