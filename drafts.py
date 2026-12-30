"""Local dictation workspace. Text here never enters the command parser or chat history."""
import re,time
from design import *
from conversation import composition,compose_in_app,dictation_turn
import field
from actions import matches

class Drafts:
    def setup_drafts(self,mid):
        self.in_note=False; self.dictating=False
        self.hotkey=None;self.inserting=False
        self.note_app=None;self.last_note=None
        self.deadline=0;self.undo_phrases=[]
        self.note_page=panel()
        self.stack.addWidget(self.note_page)
        pad=layout(self.note_page,True,0,7)
        heading=layout(None,False)
        heading.addWidget(label("PRIVATE DRAFT","eyebrow"));heading.addStretch()
        self.count=label("","muted");heading.addWidget(self.count)
        self.last_note_btn=btn("",self.swap_note,"history","plain","Restore previous draft",34)
        self.last_note_btn.hide();heading.addWidget(self.last_note_btn)
        self.note_stop=btn("",self.cancel,"stop","stop","Emergency stop",34)
        heading.addWidget(self.note_stop)
        heading.addWidget(btn(" Back to chat",self.leave_draft,"chat","plain"))
        pad.addLayout(heading)
        self.note=QPlainTextEdit()
        opts=self.note.document().defaultTextOption()
        opts.setTextDirection(Qt.LayoutDirectionAuto)
        opts.setAlignment(Qt.AlignLeading)
        self.note.document().setDefaultTextOption(opts)
        self.note.setPlaceholderText("Dictate or type a reply here. Review it before inserting.")
        self.note.textChanged.connect(self.note_changed)
        pad.addWidget(self.note,1)
        self.note_tip=label("","muted");self.note_tip.setWordWrap(True);pad.addWidget(self.note_tip)
        actions=layout(None,False,0,6);pad.addLayout(actions)
        self.erase_btn=btn("",self.erase_note,"bin","plain","Clear draft")
        self.read_btn=btn("",self.read_note,"sound","plain","Read English draft aloud")
        self.copy_btn=btn(" Copy",self.copy_note,"copy","soft")
        self.insert_btn=btn(" Insert into app",self.arm_insert,"arrow","primary")
        actions.addWidget(self.erase_btn);actions.addWidget(self.read_btn);actions.addStretch()
        actions.addWidget(self.copy_btn);actions.addWidget(self.insert_btn)
        self.arm_clock=QTimer(self);self.arm_clock.setSingleShot(True)
        self.arm_clock.timeout.connect(self.expire_insert)
        modes=layout(None,False,0,6);mid.addLayout(modes)
        self.live_btn=btn(" Live voice",lambda:self.start_live(False),"pulse","soft",
            "Listen across turns until Stop. Clear commands run immediately.",36)
        self.wake_btn=btn(" Hey Nexus",lambda:self.start_live(True),"mic","soft",
            "Listen locally for a wake phrase. Each wake starts a new chat.",36)
        self.dictate_btn=btn(" Dictate",self.toggle_dictation,"mic","soft",
            "Dictate into a private draft. Say Finish dictation to review.",36)
        self.draft_btn=btn(" Draft",self.show_draft,"book","plain","Open draft",36)
        self.previous_btn=btn("",self.restore_previous,"history","plain","Restore previous voice chat",36)
        self.previous_btn.hide()
        for control in (self.live_btn,self.wake_btn,self.dictate_btn):modes.addWidget(control)
        modes.addStretch()
        modes.addWidget(self.previous_btn);modes.addWidget(self.draft_btn)
        self.note_changed()

    def begin_note(self):
        if self.note.toPlainText():
            self.last_note=(self.note.toPlainText(),self.note_app)
            self.last_note_btn.show()
        self.note.clear();self.note_app=None;self.note_help()
    def swap_note(self):
        if not self.last_note:return
        self.cancel()
        old,self.last_note=self.last_note,(self.note.toPlainText(),self.note_app)
        self.note_app=old[1];self.note.setPlainText(old[0])
        self.last_note_btn.setVisible(bool(self.last_note[0]))
        self.notify("Previous draft restored. Microphone off.");self.state("Draft")
    def note_changed(self):
        self.disarm()
        if not getattr(self,"appending",False):self.undo_phrases.clear()
        text=self.note.toPlainText()
        self.count.setText(f"{len(text):,} characters")
        self.draft_btn.setText(" Draft •" if text else " Draft")
        self.copy_btn.setEnabled(bool(text))
        self.erase_btn.setEnabled(bool(text))
        self.read_btn.setEnabled(bool(text.strip()) and not re.search("[\u0600-\u06ff]",text))
        self.insert_btn.setEnabled(field.compatible(text) and self.store.get("controls",True)
            and self.store.get("insert",True) and not self.inserting)
        self.note_help()
    def note_help(self):
        if self.dictating:hint="Dictating text only. Say “new line”, “undo last phrase” or “finish dictation”."
        elif self.hotkey:hint="Choose an empty message box and press Ctrl+Alt+I within 45 seconds. Check the recipient. Send it yourself."
        elif self.inserting:hint="Checking the selected text field…"
        elif not self.store.get("controls",True) or not self.store.get("insert",True):hint="App insertion is disabled in Settings. You can copy this draft."
        elif self.note.toPlainText() and not field.compatible(self.note.toPlainText()):hint="Use Copy for multiline, long or sensitive drafts. Check the destination first."
        else:hint="Review your text. Insert works with compatible empty fields. Only you press Send."
        if self.note_app:hint=self.note_app.name+"  ·  "+hint
        self.note_tip.setText(hint)
    def show_draft(self):
        if not self.in_note:
            self.cancel()
            self.in_note=True;self.notify("");self.state("Draft")
        self.stack.setCurrentWidget(self.note_page)
        self.composer.hide();self.chat_copy.hide();self.chat_delete.hide();self.draft_btn.hide()
        self.title.setText("Dictation")
        self.note_changed()
        self.note.setFocus()
    def leave_draft(self):
        self.cancel();self.in_note=False;self.composer.show();self.chat_copy.show();self.chat_delete.show();self.draft_btn.show();self.title.setText("Conversation")
        self.render_chat();self.state("Idle");self.notify("");self.entry.setFocus()
    def erase_note(self):
        self.cancel()
        if self.confirm("Clear this private draft?"):
            self.note_app=None;self.note.clear()
        self.state("Draft");self.notify("")
    def copy_note(self):
        self.cancel()
        QApplication.clipboard().setText(self.note.toPlainText())
        self.state("Draft");self.notify("Copied to the Windows clipboard. Paste in the intended field and check it before sending.")
    def read_note(self):
        text=self.note.toPlainText()
        self.cancel()
        if not self.can_speak() or re.search("[\u0600-\u06ff]",text):
            self.notify("Only English speech is available. Check mute and audio settings.");return
        self.speak_once(text[:900])
    def append_note(self,line):
        prev=self.note.toPlainText()
        if prev and line!="\n" and not prev[-1].isspace():line=" "+line
        self.undo_phrases.append(len(prev))
        self.appending=True
        try:
            self.note.moveCursor(QTextCursor.End);self.note.insertPlainText(line)
        finally:self.appending=False
    def toggle_dictation(self):
        if self.dictating:
            if self.recording:
                self.release_mic();self.state("Finishing")
                self.notify("Finishing the last phrase…")
                return
            return self.review_note()
        if not self.store.get("mic",True):self.notify("Microphone disabled in Settings.");return
        if self.engine.pending:return self.notify("Resolve or cancel the pending choice first.")
        if not self.in_note:self.begin_note()
        self.show_draft();self.cancel()
        self.hand=True;self.dictating=True;self.wait_wake=False
        self.last_voice=time.monotonic();self.state("Idle");self.note_help();self.listen(True)
    def review_note(self,unclear=False):
        self.cancel();self.state("Draft")
        self.notify("Check the last phrase. Recognition was uncertain." if unclear else "Microphone off. Review the draft here.")
        self.note.setFocus()
    def note_transcript(self,line,weak):
        if not line.strip():return
        self.last_voice=time.monotonic()
        step=dictation_turn(line,weak)
        if step.kind=="review":
            if step.text:self.append_note(step.text)
            return self.review_note(weak)
        if step.kind=="read":return self.read_note()
        if step.kind=="line":self.append_note("\n")
        if step.kind=="append":
            from ears import corrected
            self.append_note(corrected(self.store,step.text))
        if step.kind=="undo" and self.undo_phrases:
            n=self.undo_phrases.pop()
            self.appending=True
            try:self.note.setPlainText(self.note.toPlainText()[:n]);self.note.moveCursor(QTextCursor.End)
            finally:self.appending=False
    def start_composition(self,text):
        pair=compose_in_app(text)
        mode=None if pair else composition(text)
        if not pair and not mode:return False
        if self.engine.pending:
            self.notify("Cancel the pending choice before dictating a new message.");return True
        self.entry.clear();self.weak=False
        if mode and mode.kind=="dictate":
            self.toggle_dictation();return True
        name,payload=pair if pair else (None,mode.text)
        self.begin_note();self.show_draft()
        if payload is None:
            self.open_for_draft(name,True)
            return True
        self.append_note(payload)
        self.notify("Review this draft. Nothing has been sent.")
        if name:self.open_for_draft(name)
        return True
    def open_for_draft(self,name,dictate=False):
        if not self.store.get("apps",True):
            return self.notify("App launches are disabled. Draft kept here.")
        m=self.engine.match(name)
        app=m.hit
        if not app and m.options:
            choices=[str(i+1)+"   "+a.label for i,a in enumerate(m.options)]
            result,ok=QInputDialog.getItem(self,"Choose an app","Open for this draft",choices,0,False)
            if ok:app=m.options[choices.index(result)]
        if not app:return self.notify("No verified app selected. Draft kept here.")
        self.note_app=app;self.note_help()
        turn,token=self.fresh()
        self.state("Opening")
        def run():
            try:
                with self.lock:
                    if token.is_set():return
                    self.engine.en=True
                    msg=self.engine.opened(app,token)
                if dictate and self.engine.last and self.engine.last[-1]==app and msg.startswith(("Opened","Already running","Running in background")):
                    self.events.emit(turn,"OpenDictate",msg)
                else:self.events.emit(turn,"DraftStatus",msg+" · Choose the conversation yourself. Nothing sent.")
            except Exception:self.events.emit(turn,"DraftStatus","Could not verify this app. Your draft is still here.")
        self.bg(run)
    def disarm(self):
        if self.hotkey:
            field.unregister(self.hotkey);self.hotkey=None
            self.arm_clock.stop();self.panic_key(False)
            self.insert_btn.setText(" Insert into app")
            self.note_help()
    def expire_insert(self):
        self.disarm();self.notify("Insert expired. Draft kept here.")
    def arm_insert(self):
        if self.hotkey:return self.disarm()
        if self.inserting or not self.in_note:return
        self.cancel();self.notify("");self.state("Draft")
        if not field.compatible(self.note.toPlainText()) or not self.store.get("controls",True) or not self.store.get("insert",True):return
        handle=int(self.winId())
        if not field.register(handle):return self.notify("Ctrl+Alt+I is unavailable. Use Copy instead.")
        self.hotkey=handle;self.deadline=time.monotonic()+45
        self.arm_clock.start(45000);self.panic_key(True)
        self.insert_btn.setText(" Cancel insert")
        self.note_help()
    def insert_once(self):
        if not self.hotkey:return
        self.disarm()
        if time.monotonic()>=self.deadline:return self.expire_insert()
        text=self.note.toPlainText()
        if not self.in_note or not field.compatible(text) or not self.store.get("controls",True) or not self.store.get("insert",True):return
        target=field.foreground()
        if not target:return self.notify("Select a compatible text field in another app and retry.")
        if self.note_app and not matches(target[0],self.note_app):
            return self.notify("The selected window does not match "+self.note_app.name+". Choose the right app or use Copy.")
        from controls import can_type
        if not can_type(self.store,self.engine.apps,target):return self.notify("Typing in this app is disabled.")
        turn,token=self.fresh()
        self.inserting=True;self.note.setReadOnly(True);self.insert_btn.setEnabled(False);self.panic_key(True)
        self.note_help()
        def run():
            from word_field import editor,insert
            word=editor(self.engine.apps,target)
            def allowed():
                return self.store.get("controls",True) and self.store.get("insert",True) and can_type(self.store,self.engine.apps,target)
            result=insert(word,target,text,token,allowed) if word else field.transfer(text,target,token) if allowed() else "changed"
            msg={"inserted":"Text inserted. Check the recipient and text before pressing Send.",
                 "notempty":"The box is occupied, read-only or incompatible. Check it and use Copy.",
                 "changed":"The selected window or field changed. Check the destination.",
                 "verify":"Could not verify insertion. Inspect the field before retrying."}.get(result,
                 "This field does not support safe insertion. Use Copy and paste manually.")
            self.events.emit(turn,"DraftStatus",msg)
        self.bg(run)
