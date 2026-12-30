import sys,os,time,queue,re,html,traceback,json,threading,base64,uuid
from pathlib import Path
from design import *
from engine import Engine
from features import WebPreview
from workflows import Review
from mini import Mini
from storage import Store
from speech import Speech,ready
from drafts import Drafts
from live_voice import LiveVoice
import field
from diagnostics import live
from assets import ROOT,ASSETS
from brain import Brain,TAGS
from panels import Panels
from power import PowerPrompt,exact_request,windows_shutdown
from PySide6.QtNetwork import QLocalServer,QLocalSocket

def background(fn,*args):
    t=threading.Thread(target=fn,args=args,daemon=True)
    t.start()
    return t

class Window(QMainWindow,Panels,LiveVoice,Drafts):
    events=Signal(int,str,object)
    def __init__(self,store=None):
        super().__init__()
        self.store=store or Store()
        self.engine=Engine(self.store)
        self.engine.bot=Brain()
        self.voice=Speech()
        self.turn=0
        self.token=threading.Event()
        self.events.connect(self.update_event)
        self.lock=threading.Lock()
        self.hand=False;self.wait_wake=False;self.recording=False
        self.previous=None;self.last_voice=0
        self.calibration=None;self.release=threading.Event()
        self.lines=[];self.partial="";self.attached=None;self.weak=False
        self.session=uuid.uuid4().hex
        self.panic_active=False;self.on_battery=False
        self.mini=None;self.sensitive_chat=False
        self.probing=False;self.indexing=False;self.last_error=""
        self.setWindowTitle("Nexus AI")
        self.setWindowIcon(icon("logo","#38cfd5",64))
        self.setMinimumSize(720,585)
        self.resize(1180,770)
        self.setLayoutDirection(Qt.LeftToRight)
        page=QWidget();page.setObjectName("root")
        self.setCentralWidget(page)
        base=layout(page,False,0,0)
        self.rail=panel("side");self.rail.setFixedWidth(192)
        base.addWidget(self.rail)
        rail=layout(self.rail,True,15,5)
        brand=layout(None,False,5,9)
        mark=label("");mark.setPixmap(icon("logo","#48ccd2",31).pixmap(31,31))
        brand.addWidget(mark);brand.addWidget(label("NEXUS","brand"));brand.addStretch()
        rail.addLayout(brand);rail.addSpacing(13)
        rail.addWidget(btn("  New chat",self.new_chat,"plus","soft",height=42))
        rail.addSpacing(21)
        rail.addWidget(label("   WORKSPACE","eyebrow"))
        for title,fn,key in [("Conversation",self.home,"chat"),("History",self.history_panel,"history"),("Apps",self.apps_panel,"apps"),("Files",self.files_panel,"folder"),("Routines",self.routines_panel,"timer")]:
            rail.addWidget(btn("   "+title,fn,key,"selected" if key=="chat" else "nav"))
        rail.addStretch()
        for title,fn,key in [("Diagnostics",self.checks_panel,"pulse"),("Setup",self.setup_panel,"download"),("Settings",self.settings_panel,"settings")]:
            rail.addWidget(btn("   "+title,fn,key,"nav"))
        self.privacy=btn("   Local mode",self.settings_panel,"shield","nav")
        rail.addWidget(self.privacy)
        center=panel()
        base.addWidget(center,1)
        mid=layout(center,True,22,9)
        head=layout(None,False,0,4)
        self.title=label("Conversation","title")
        head.addWidget(self.title);head.addStretch()
        self.state_label=label("Indexing…","small")
        head.addWidget(self.state_label)
        self.status=QLabel("Indexing")
        self.chat_copy=btn("",self.copy_chat,"copy","plain","Copy conversation")
        self.chat_delete=btn("",self.clear_chat,"bin","plain","Delete current chat")
        head.addWidget(self.chat_copy);head.addWidget(self.chat_delete)
        self.speaker=btn("",self.mute,"sound","plain","Toggle English speech")
        head.addWidget(self.speaker)
        self.mini_btn=btn(" Mini",self.toggle_mini,"pulse","soft","Floating orb  ·  Alt+M",34)
        head.addWidget(self.mini_btn)
        mid.addLayout(head)
        self.active_mode="";self.focus_deadline=0;self.load_summary=""
        self.mode_strip=panel("card")
        mode_row=layout(self.mode_strip,False,5,6)
        self.mode_label=label("","small");mode_row.addWidget(self.mode_label,1)
        self.code_btn=btn("Review code",self.review_code,"folder","soft",height=31)
        mode_row.addWidget(self.code_btn)
        mode_row.addWidget(btn("End",lambda:self.set_mode(""),name="plain",height=31))
        mid.addWidget(self.mode_strip);self.mode_strip.hide()
        self.focus_clock=QTimer(self);self.focus_clock.timeout.connect(self.refresh_mode)
        self.stack=QStackedWidget();mid.addWidget(self.stack,1)
        self.landing=panel()
        self.stack.addWidget(self.landing)
        hero=layout(self.landing,True,0,9)
        hero.addStretch(2)
        self.core=Core()
        hero.addWidget(self.core,10)
        for text,name in [("N E X U S    /    L O C A L   A I","small"),("How can I help?","hero"),("Type in English or Arabic, or tap Live voice to talk.","muted")]:
            l=label(text,name);l.setAlignment(Qt.AlignCenter);hero.addWidget(l)
        hero.addSpacing(15)
        chips=layout(None,False,1,8);chips.addStretch()
        self.suggestions=[]
        for title,query,key in (("Open an app","","apps"),("System status","system status","pulse"),("Read a file","","attach")):
            b=btn(" "+title,(lambda q=query:self.submit(q)) if query else self.apps_panel if key=="apps" else self.attach,key)
            chips.addWidget(b);self.suggestions.append(b)
        chips.addStretch()
        hero.addLayout(chips);hero.addStretch(4)
        self.view=QTextBrowser()
        self.view.setObjectName("chat")
        self.view.setOpenExternalLinks(False);self.view.setOpenLinks(False)
        self.stack.addWidget(self.view)
        self.notice=label("","muted");self.notice.setWordWrap(True)
        self.notice.hide();mid.addWidget(self.notice)
        self.setup_contact(mid)
        self.web_actions=panel()
        web_row=layout(self.web_actions,False)
        self.web_settings=btn("Search settings",self.search_settings,"settings","soft")
        self.web_open=btn("Open in browser",lambda:self.answer_web("1"),"arrow","primary")
        self.web_cancel=btn("Cancel",lambda:self.answer_web("cancel"))
        web_row.addStretch()
        for control in (self.web_settings,self.web_cancel,self.web_open):web_row.addWidget(control)
        self.web_actions.hide()
        mid.addWidget(self.web_actions)
        self.web_ticket=None
        self.web_request=""
        self.remove_attach=btn("",self.detach,"bin","soft","Remove attachment")
        self.remove_attach.hide();mid.addWidget(self.remove_attach)
        self.setup_drafts(mid)
        self.composer=composer=panel("composer")
        mid.addWidget(composer)
        comp=layout(composer,True,11,6)
        self.entry=QLineEdit();self.entry.setObjectName("entry")
        self.entry.setMinimumHeight(40);self.entry.setMaxLength(4000)
        self.entry.setPlaceholderText("Message Nexus…")
        self.entry.returnPressed.connect(self.send)
        self.entry.textEdited.connect(self.edited)
        comp.addWidget(self.entry)
        row=layout(None,False,0,4);comp.addLayout(row)
        row.addWidget(btn("",self.attach,"attach","plain","Attach a document or image"))
        row.addWidget(btn("",self.capture_region,"screen","plain","Select a screen region"))
        self.wave=Trace("#39bfc4",True)
        self.wave.setMaximumWidth(112)
        row.addWidget(self.wave,1);row.addStretch()
        self.mic=btn(" Talk",self.tap,"mic","soft","Tap once to record one phrase. Tap again to finish.",40)
        row.addWidget(self.mic)
        row.addWidget(btn(" Stop",self.cancel,"stop","stop","Stop all activity · Esc",40))
        self.send_btn=btn("",self.send,"send","primary","Send · Enter",40)
        self.send_btn.setFixedWidth(43)
        row.addWidget(self.send_btn)
        foot=layout(None,False,3);mid.addLayout(foot)
        self.footer=label("Starting local services","muted")
        foot.addWidget(self.footer);foot.addStretch()
        self.duplex=label("Tap to speak   ·   Esc to stop","muted");foot.addWidget(self.duplex)
        self.setup_voice_bar()
        self.telemetry=panel("telemetry");self.telemetry.setFixedWidth(218)
        base.addWidget(self.telemetry)
        right=layout(self.telemetry,True,19,7)
        right.addSpacing(10);right.addWidget(label("SYSTEM MONITOR","eyebrow"))
        self.graphs={}
        for key,color in (("CPU","#43c6cc"),("RAM","#9289ff"),("GPU","#51b2fc"),("VRAM","#40cca8")):
            right.addSpacing(8)
            h=layout(None,False);right.addLayout(h)
            h.addWidget(label(key));h.addStretch()
            value=label("—","muted");h.addWidget(value)
            graph=Trace(color);right.addWidget(graph)
            self.graphs[key]=(value,graph)
        right.addStretch()
        self.resources=label("","muted");self.resources.setWordWrap(True)
        right.addWidget(self.resources)
        right.addSpacing(13)
        right.addWidget(label("LOCAL ENGINE","eyebrow"))
        self.model_label=label("")
        right.addWidget(self.model_label)
        self.device_label=label("","muted")
        right.addWidget(self.device_label)
        right.addWidget(btn("  Voice settings",self.voice_panel,"mic","soft",height=40))
        QShortcut(QKeySequence("Alt+M"),self,activated=self.toggle_mini)
        QShortcut(QKeySequence("Escape"),self,activated=self.cancel)
        QShortcut(QKeySequence("Ctrl+N"),self,activated=self.new_chat)
        self.apply_style()
        self.clock=QTimer(self);self.clock.timeout.connect(self.refresh_stats);self.clock.start(2500)
        self.refresh_stats()
        self.index()
        self.entry.setFocus()
    def bg(self,fn,*args): return background(fn,*args)
    def toggle_mini(self):
        if self.mini and self.mini.isVisible():return self.full_view()
        if self.engine.pending or self.attached or self.in_note or self.contact_pending or self.entry.text():
            return self.notify("Finish the draft or review the pending action before opening Mini.")
        if not self.mini:self.mini=Mini(self)
        self.mini.setAttribute(Qt.WA_DontShowOnScreen,self.testAttribute(Qt.WA_DontShowOnScreen))
        self.mini.show();self.hide();self.core.tick.stop();self.sync_voice_bar()
    def full_view(self):
        self.showNormal()
        if self.mini:self.mini.hide()
        if not self.testAttribute(Qt.WA_DontShowOnScreen):self.raise_();self.activateWindow()
        self.set_motion(getattr(self,"on_battery",False));self.sync_voice_bar()
    def review_view(self):
        if self.mini and self.mini.isVisible():self.full_view()
    def home(self):
        if self.in_note:self.leave_draft()
        self.entry.setFocus()
    def panic_key(self,on):
        if on==self.panic_active or QApplication.platformName()!="windows" or self.testAttribute(Qt.WA_DontShowOnScreen):return
        self.panic_active=field.panic_shortcut(int(self.winId()),on)
        if on and not self.panic_active:self.duplex.setText("Global stop unavailable   ·   Esc in Nexus")
    def nativeEvent(self,kind,message):
        if getattr(self,"panic_active",False) and field.panic_message(message):
            self.cancel()
            return True,0
        if getattr(self,"hotkey",None) and field.requested(message):
            self.insert_once()
            return True,0
        return super().nativeEvent(kind,message)
    def apply_style(self):
        light=self.store.get("light",False)
        self.setStyleSheet(style(light,self.store.get("scale",0)))
        self.voice_bar.setStyleSheet(self.styleSheet())
        self.core.light=light
        self.speaker.setProperty("iconName","muted" if self.store.get("mute") else "sound")
        for b in self.findChildren(QPushButton):
            key=b.property("iconName")
            if key:
                color={"primary":"#092737","selected":"#16b6bf","soft":"#10aeb9","stop":"#eb8686"}.get(b.objectName(),"#54708a" if light else "#9cb4cb")
                b.setIcon(icon(key,color))
        self.privacy.setText("   Private mode" if self.store.get("private") else "   Local mode")
        self.model_label.setText(self.store.get("tag",TAGS[0]))
        self.device_label.setText(self.store.get("profile","Balanced")+"   /   Ollama")
        self.footer.setText(self.store.get("profile","Balanced")+"   ·   "+("Muted" if self.store.get("mute") else "English audio"))
        self.set_motion(self.on_battery)
        self.note_changed()
        self.responsive()
        self.render_chat()
    def set_motion(self,battery=False):
        self.core.motion=not (battery or self.store.get("motion",False) or self.store.get("profile")=="Light")
        if self.mini:self.mini.sync()
        if not self.core.motion or self.lines or (self.mini and self.mini.isVisible()): self.core.tick.stop()
        elif not self.core.tick.isActive(): self.core.tick.start(85)
        self.core.update()
    def responsive(self):
        compact=self.store.get("compact",False)
        self.telemetry.setVisible(self.width()>=1060 and self.height()>=670 and not compact)
        self.suggestions[-1].setVisible(self.width()>=840 and not compact)
        self.duplex.setVisible(self.width()>=825)
        self.mini_btn.setText(" Mini" if self.width()>=890 else "")
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (QEvent.ActivationChange,QEvent.WindowStateChange) and hasattr(self,"voice_bar"):
            QTimer.singleShot(0,self.sync_voice_bar)
    def resizeEvent(self,event):
        if hasattr(self,"telemetry"): self.responsive()
        super().resizeEvent(event)
    def set_mode(self,name):
        self.active_mode=name;self.focus_deadline=0
        self.focus_clock.stop();self.refresh_mode()
    def refresh_mode(self):
        title=self.active_mode
        if self.focus_deadline:
            left=max(0,int(self.focus_deadline-time.monotonic()+.999))
            if not left:
                self.focus_deadline=0;self.focus_clock.stop()
                if title=="Study":self.active_mode=title=""
                self.notify("Focus complete. Time for a break.");QApplication.alert(self)
            else:title=(title or "Focus")+f"   /   {left//60:02d}:{left%60:02d}"
        if self.active_mode=="Gaming":title+="    /    "+self.load_summary+"   ·   Quiet"
        self.mode_label.setText(title)
        self.mode_strip.setVisible(bool(title));self.code_btn.setVisible(self.active_mode=="Programming")
    def refresh_stats(self):
        for when,msg in self.store.all("reminders").items():
            if self.active_mode!="Gaming" and not self.store.get("private") and float(when)<=time.time():
                self.store.delete("reminders",when)
                QApplication.alert(self)
                self.notify("Reminder · "+msg)
                QApplication.beep()
        if not self.recording and not self.hand and self.voice.stt is not None and time.monotonic()-self.voice.last_decode>240:
            background(self.voice.release_idle)
        if self.probing: return
        self.probing=True
        def worker():
            try: self.events.emit(-1,"Stats",live())
            except Exception: self.events.emit(-1,"Stats",None)
        background(worker)
    def stats(self,d):
        self.probing=False
        if not d: return
        g=d["gpu"]
        for name,v in (("CPU",d["cpu_percent"]),("RAM",d["ram_percent"]),("GPU",g["utilization.gpu"]),("VRAM",g["memory.used"])):
            label,graph=self.graphs[name]
            try:
                if name=="VRAM":
                    label.setText(f'{float(v)/1024:.1f} / {float(g["memory.total"])/1024:.1f} GiB')
                    v=float(v)*100/float(g["memory.total"])
                else: label.setText(f"{float(v):.0f}%")
                graph.push(v)
            except (ValueError,TypeError):label.setText("Unknown")
        self.on_battery=d["AC"] is False
        self.clock.setInterval(8000 if self.on_battery or self.isMinimized() or self.isHidden() else 2500)
        self.engine.bot.budget(d,self.store.get("adaptive_load",True))
        self.warm_conversation(d)
        self.device_label.setText(("Light (adaptive)" if self.engine.bot.low_memory and self.store.get("profile","Balanced")=="Balanced" else self.store.get("profile","Balanced"))+"   /   Ollama")
        self.set_motion(self.on_battery)
        temp=g["temperature.gpu"]
        self.load_summary="GPU {}%   {}°C   RAM {}%".format(g["utilization.gpu"],temp,d["ram_percent"])
        self.refresh_mode()
        self.resources.setText((f'GPU temperature    {temp} °C\n\n' if temp else "")+
            f'Disk free     {d["disk_free_GiB"]} GiB\n\nBattery      {d["battery_percent"] if d["battery_percent"]!=None else "—"}%'+
            ('   ·   AC' if d["AC"] else '')+f'\n\nNetwork    {"Link up" if d["link_up"] else "Offline"}\n\nUptime       {d["uptime_minutes"]//60}h {d["uptime_minutes"]%60}m')
    def preload(self):
        if self.engine.pending or self.in_note or self.attached or self.entry.text() or self.status.text() not in {"Idle","Paused","Recoverable Error"}:
            self.notify("Finish the current draft or action first.");return
        turn,token=self.fresh();self.state("Loading")
        self.notify("Preloading the local model… First load can take several minutes. Esc to cancel.")
        tag=self.store.get("tag",TAGS[0]);profile=self.store.get("profile","Balanced")
        def worker():
            try:
                ok=self.engine.bot.prepare(tag,profile,token)
                if not token.is_set():self.events.emit(turn,"Loaded",ok)
            except Exception as exc:
                if not token.is_set():self.events.emit(turn,"Error","Preload failed. "+str(exc)[:200])
        self.bg(worker)
    def index(self):
        if self.indexing: return
        self.indexing=True
        def worker():
            try: self.engine.refresh()
            except Exception as e: self.events.emit(-1,"Problem","Index error: "+str(e))
            finally:self.events.emit(-1,"Ready",len(self.engine.apps))
        background(worker)
    def edited(self,s):
        self.weak=False
        self.entry.setAlignment(Qt.AlignRight if re.match(r"^\s*[ء-ي]",s) else Qt.AlignLeft)
    def notify(self,msg):
        self.notice.setText(msg[:320]);self.notice.setVisible(bool(msg))
    def state(self,s):
        self.status.setText(s);self.state_label.setText("●   "+s)
        self.voice_state()
        self.panic_key(bool(self.hand or self.recording or self.engine.pending or self.hotkey or self.inserting or s not in {"Paused","Idle","Draft","Recoverable Error","Indexing"}))
        if self.panic_active:self.duplex.setText("Ctrl+Alt+Esc   ·   Stop")
        self.core.state=s;self.core.update()
        if self.mini:self.mini.sync()
    def cancel(self,manual=True):
        self.token.set();self.release.set()
        self.web_actions.hide()
        self.web_ticket=None
        self.web_request=""
        if manual and hasattr(self,"download_stop"):self.download_stop.set()
        self.turn+=1
        self.recording=False
        self.disarm()
        if self.inserting:
            self.inserting=False;self.note.setReadOnly(False);self.note_changed()
        self.core.level=0;self.wave.values=[];self.wave.update()
        if manual:
            self.welcome_due=False;self.free_talk=False
            self.warm_pending=False;self.warm_stop.set()
            self.reset_direct()
            self.hand=False;self.wait_wake=False;self.dictating=False;self.engine.pending=None
            self.panic_key(False)
            self.note_help()
            self.calibration=None
            self.state("Paused")
            self.notify("Stopped. Hands-free is off.")
        if self.partial:
            self.lines.append(("Nexus",self.partial+"  […]"));self.partial=""
            self.render_chat()
    def fresh(self):
        self.cancel(False)
        self.token=threading.Event()
        self.last_error=""
        self.notify("")
        return self.turn,self.token
    def mute(self):
        self.store.set("mute",not self.store.get("mute",False))
        if self.store.get("mute") and self.voice.playing.is_set(): self.cancel()
        self.apply_style()
    def render_chat(self):
        self.stack.setCurrentIndex(2 if self.in_note else 1 if self.lines or self.partial else 0)
        if self.lines:self.core.tick.stop()
        light=self.store.get("light")
        parts=[]
        for role,text in (self.lines+([("Nexus",self.partial)] if self.partial else []))[-60:]:
            accent=("#007e8b" if light else "#63e2de") if role=="Nexus" else ("#5368b2" if light else "#98abec")
            parts.append(f'<p style="color:{accent};font-weight:600;font-size:12px;margin-top:16px">{role.upper()}</p>')
            code=False
            for line in text.splitlines():
                if line.lstrip().startswith(chr(96)*3):code=not code;continue
                direction="rtl" if not code and re.search(r"^[^a-zA-Zء-ي]*[ء-ي]",line) else "ltr"
                val=html.escape(line)
                if code: val="<code>"+val.replace(" ","&nbsp;")+"</code>"
                elif role=="Nexus":val=re.sub(r"\*\*([^*\n]{1,120})\*\*",r"<b>\1</b>",val)
                parts.append(f'<p dir="{direction}" style="margin:3px 0 4px 0">{val}</p>')
        self.view.setHtml("".join(parts))
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())
        if self.view.isVisible():
            QTimer.singleShot(0,self,self.scroll_end)
    def scroll_end(self):
        bar=self.view.verticalScrollBar()
        bar.setValue(bar.maximum())
    def copy_chat(self):
        QApplication.clipboard().setText(self.view.toPlainText())
        self.notify("Copied conversation.")
    def new_chat(self):
        if self.in_note:self.leave_draft()
        self.previous=None;self.previous_btn.hide();self.weak=False
        self.cancel();self.session=uuid.uuid4().hex
        self.engine.last_file=None;self.sensitive_chat=False
        self.engine.history=[];self.engine.last=[];self.engine.summary="";self.engine.desktop.last=None
        self.lines=[];self.entry.clear();self.detach()
        self.render_chat();self.set_motion();self.notify("");self.state("Idle")
    def clear_chat(self):
        if self.lines and self.confirm("Delete this conversation from local history?"):
            self.store.delete("history",self.session);self.new_chat()
    def submit(self,q):
        if self.in_note:self.leave_draft()
        self.entry.setText(q);self.send()
    def show_web_actions(self):
        pending=self.engine.pending
        plan=bool(pending and isinstance(pending[0][0],Review))
        self.web_open.setText("Approve plan" if plan else "Open in browser")
        if pending and isinstance(pending[0][0],(WebPreview,Review)):
            self.web_ticket=pending
        if pending or self.web_request:self.review_view()
        self.web_settings.setVisible(bool(self.web_request))
        self.web_open.setVisible(self.web_ticket is not None)
        self.web_cancel.setVisible(self.web_ticket is not None)
        self.web_actions.setVisible(bool(self.web_request or self.web_ticket))
    def search_settings(self):
        request=self.web_request
        self.settings_panel(show_web=True)
        if request and self.store.get("web",False):
            self.web_actions.hide()
            if not self.entry.text() and self.attached is None:
                self.entry.setText(request)
                self.edited(request)
                self.notify("Review your request and press Enter to preview the search.")
    def answer_web(self,answer):
        if self.web_ticket is None or self.web_ticket is not self.engine.pending:return
        if self.entry.text() or self.attached is not None:
            self.notify("Clear your draft or attachment before confirming.")
            return
        self.weak=False
        self.submit(answer)
    def send(self,voice_turn=False):
        text=self.entry.text().strip()
        if not text: return
        self.reset_direct()
        if self.indexing and not self.engine.apps and not voice_turn: self.notify("Indexing apps. Press Enter again when ready.");return
        if self.in_note:self.leave_draft()
        if self.weak:
            self.notify("Recognition was uncertain. Edit the transcript or clear it and try again.");return
        if not self.attached and not self.engine.pending:
            from intent import norm
            tool=norm(text)
            if tool in ("mini mode","show nexus","الوضع المصغر","اظهر نيكسس"):
                self.entry.clear()
                if tool in ("mini mode","الوضع المصغر"):
                    if not self.mini or not self.mini.isVisible():self.toggle_mini()
                else:self.full_view()
                self.resume_listen();return
            if tool in ("organize files","رتب الملفات","رتب ملفات الدراسة","رتب ملفات الدراسه","review code","راجع الكود","صلح الكود"):
                self.entry.clear()
                self.review_view()
                return self.review_code() if tool in ("review code","راجع الكود","صلح الكود") else self.organize_files()
        if self.typed_chat(text):return
        if self.attached is None and self.start_composition(text):self.review_view();return
        self.entry.clear()
        turn,token=self.fresh()
        self.lines.append(("You",text));self.render_chat()
        self.state("Thinking")
        attachment=self.attached
        self.detach()
        weak=self.weak;self.weak=False
        if attachment is None and exact_request(text):
            self.power_request(turn,token)
            return
        background(self.work,text,turn,token,weak,attachment,voice_turn)
    def power_request(self,turn,token):
        self.hand=False;self.engine.pending=None
        self.state("Paused")
        def finish(message):
            self.events.emit(turn,"Result",message)
            self.events.emit(turn,"Finished",False)
        if not self.store.get("power",True):
            finish("Shutdown requests are disabled in Settings.")
            return
        self.review_view()
        self.panic_key(True)
        ask=PowerPrompt(self,token)
        result=ask.exec()
        ok=(result==QDialog.Accepted and ask.approved and not token.is_set() and
            self.turn==turn and time.monotonic()<ask.deadline and self.store.get("power",True))
        ask.deleteLater()
        if not ok:
            finish("Shutdown cancelled.")
            return
        self.state("Executing")
        def run():
            if token.is_set() or not self.store.get("power",True):return
            try:
                windows_shutdown()
                finish("Shutdown requested from Windows.")
            except Exception as e:self.events.emit(turn,"Error",str(e))
        background(run)
    def work(self,text,turn,token,weak,attachment,voice_turn=False):
        def emit(k,v): self.events.emit(turn,k,v)
        todo=queue.Queue(15)
        speech=(not self.store.get("mute") and self.store.get("audio",True) and self.store.get("reply")!="ar" and
                (voice_turn or self.store.get("reply")=="en" or not re.search("[ء-ي]",text)))
        def speak():
            try:
                while not token.is_set():
                    try: line=todo.get(timeout=.15)
                    except queue.Empty: continue
                    if line is None: break
                    if self.store.get("mute") or not self.store.get("audio",True): break
                    self.play_voice(line,token,lambda:emit("Speaking",""))
            except Exception as e:emit("Problem","Audio unavailable. Check Voice settings. "+str(e))
        speaker=background(speak) if speech else None
        sent=0;last_render=0;problem=False
        def pieces(k,v):
            nonlocal sent,last_render,problem
            if k=="Problem": problem=True
            if k=="Stream":
                now=time.monotonic()
                if now-last_render>.05: emit(k,v);last_render=now
                if speech and not todo.full() and not any(x in v for x in (chr(96),"http")):
                    m=re.search(r"[.?!]\s",v[sent:])
                    if m and sent<900:
                        line=v[sent:sent+m.end()]
                        sent+=m.end()
                        todo.put_nowait(line)
            else:emit(k,v)
        try:
            with self.lock:
                if token.is_set(): return
                self.engine.spoken_dialogue=bool(voice_turn and speech and not attachment)
                try:result=self.engine.turn(text,token,pieces,weak,attachment)
                finally:self.engine.spoken_dialogue=False
                if token.is_set():
                    self.engine.pending=None;return
                if not attachment and not self.engine.sensitive:self.engine.remember_turn(text,result)
                if self.engine.sensitive:emit("Sensitive",None)
                emit("Result",result)
                if speech and not problem and not self.engine.pending and result[sent:900].strip() and not todo.full():
                    todo.put_nowait(result[sent:900])
            if speaker:
                while speaker.is_alive() and not token.is_set():
                    try: todo.put(None,timeout=.1);break
                    except queue.Full: pass
                while speaker.is_alive() and not token.is_set(): speaker.join(.1)
            emit("Finished",problem)
        except Exception as e:
            token.set();traceback.print_exc()
            emit("Error",str(e))
    def play_voice(self,line,token,first):
        from speech import play_english
        monitor=threading.Event()
        turn=self.turn
        def started():
            first()
            if self.hand and turn!=self.greeting_turn and self.store.get("barge",False) and self.store.get("mic",True):
                self.bg(self.voice.monitor,self.store.get("input"),monitor,token,lambda:self.events.emit(turn,"Interrupt",None))
        try:play_english(self.voice,self.store,line,token,started)
        finally:monitor.set()
    def update_event(self,turn,k,v):
        if turn not in (-1,self.turn):return
        if k=="Stats":self.stats(v)
        elif k=="Mode":self.set_mode(v)
        elif k=="FocusTimer":
            self.focus_deadline=time.monotonic()+60*v;self.focus_clock.start(1000);self.refresh_mode()
        elif k=="Progress":self.state("Executing");self.notify(v)
        elif k=="Loaded":
            self.state("Idle" if v else "Recoverable Error")
            self.notify("Local model responded. Ask your question now." if v else "No response from the local model.")
        elif k=="Ready":
            self.indexing=False
            if self.status.text()=="Indexing":self.state("Idle")
            if hasattr(self,"refresh_apps") and self.refresh_apps:self.refresh_apps()
        elif k=="Stream":
            if not self.partial:self.notify("")
            self.partial=v;self.render_chat()
        elif k=="Sensitive":self.sensitive_chat=True
        elif k=="Result":
            self.partial=""
            self.lines.append(("Nexus",v));self.render_chat()
            self.show_web_actions()
            if self.status.text()=="Executing":self.notify("")
            if self.store.get("history",False) and not self.store.get("private") and not self.sensitive_chat:
                self.store.put("history",self.session,self.lines[-80:])
        elif k=="Finished":
            if self.engine.pending or self.web_request or v or self.last_error:
                self.hand=False;self.wait_wake=False
            self.state("Recoverable Error" if v or self.last_error else "Draft" if self.in_note else "Idle")
            self.last_error=""
            self.resume_listen()
        elif k=="Error":
            self.review_view()
            self.reset_direct()
            self.hand=False;self.recording=False;self.dictating=False;self.wait_wake=False
            self.note_help()
            self.state("Recoverable Error");self.notify(v)
        elif k=="SearchSettings":
            self.web_request=v
        elif k=="Problem":
            self.last_error=v;self.notify(v)
        elif k=="Level":
            self.core.level=v;self.wave.push(v)
        elif k=="Capture":
            self.review_view()
            self.hand=False;self.wait_wake=False
            QTimer.singleShot(50,lambda:self.capture_region(v) if self.turn==turn else None)
        elif k=="Transcript":self.transcript(*v)
        elif k=="ReviewName":self.review_contact(v)
        elif k=="ChatSpelling":self.chat_spelling=(turn,v)
        elif k=="VoiceOrigin":self.voice_origin=(turn,v)
        elif k=="DirectResult":self.direct_result(*v)
        elif k=="Interrupt":self.interrupt_playback()
        elif k=="NoteEnd":self.review_note()
        elif k=="OpenDictate":
            if QApplication.activeModalWidget() or not self.store.get("mic",True):
                self.state("Draft");self.notify("Microphone off. Choose Dictate when ready.");return
            self.toggle_dictation()
            self.notify(v+" · Dictation is local. Say “finish dictation” to review.")
        elif k=="DraftStatus":
            self.inserting=False;self.note.setReadOnly(False);self.note_changed()
            self.state("Draft");self.notify(v)
        elif k=="Task":v()
        elif k=="Thinking":
            self.state(k)
            self.notify("Connecting to local "+self.store.get("tag",TAGS[0])+"… First load may take a few minutes. Esc cancels the turn.")
        else:self.state(k)
    def closeEvent(self,event):
        self.cancel()
        if hasattr(self,"download_stop"): self.download_stop.set()
        self.panic_key(False)
        if self.mini:self.mini.hide()
        self.voice_bar.hide()
        self.engine.bot.close()
        event.accept()

def launch():
    import hashlib
    app=QApplication(sys.argv)
    app.setApplicationName("Nexus AI")
    app.setStyle("Fusion")
    key="NexusAI_"+hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:16]
    probe=QLocalSocket()
    probe.connectToServer(key)
    if probe.waitForConnected(600):
        probe.write(b"stop" if "--stop" in sys.argv else b"show")
        probe.flush();probe.waitForBytesWritten(500);probe.disconnectFromServer()
        return 0
    if "--stop" in sys.argv:return 0
    server=QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(key): return 1
    win=Window()
    def command():
        client=server.nextPendingConnection()
        if not client.bytesAvailable():client.waitForReadyRead(400)
        verb=bytes(client.read(10))
        if verb==b"stop":win.close();app.quit()
        elif verb==b"show":win.full_view()
        client.disconnectFromServer()
    server.newConnection.connect(command)
    win.show()
    if "--setup" in sys.argv:QTimer.singleShot(100,win.setup_panel)
    elif "--quiet" not in sys.argv:win.queue_welcome()
    # ServicePulse UI heartbeat (optional)
    try:
        from servicepulse_heartbeat import attach
        pulse_timer = attach(app)
    except Exception:
        pulse_timer = None
    return app.exec()
if __name__=="__main__":sys.exit(launch())
