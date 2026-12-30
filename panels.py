import time,os,threading,datetime,json,base64
from pathlib import Path
from design import *
from catalog import App,allowed
from intent import norm
from localfiles import approve,extract,search,target
from diagnostics import devices,preflight,installed
from speech import windows_voices,ready
from assets import ASSETS,ROOT,FILES,fetch,runtime
from brain import TAGS
from storage import SECRET

class Crop(QWidget):
    done=Signal(object)
    def __init__(self,screen):
        super().__init__(None,Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.shot=screen.grabWindow(0)
        self.setGeometry(screen.geometry());self.start=None
        self.setCursor(Qt.CrossCursor)
        self.band=QRubberBand(QRubberBand.Rectangle,self)
    def paintEvent(self,e):
        p=QPainter(self);p.drawPixmap(0,0,self.shot)
        p.fillRect(self.rect(),QColor(3,10,25,95))
        p.fillRect(QRect(14,12,530,40),QColor("#092b36"))
        p.setPen(QColor("#66eee3"));p.drawText(30,37,"●  ONE SCREENSHOT    /    Drag to select    /    Esc to discard")
        p.end()
    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:self.done.emit(None)
    def mousePressEvent(self,e):
        self.start=e.position().toPoint();self.band.setGeometry(QRect(self.start,QSize()));self.band.show()
    def mouseMoveEvent(self,e):
        if self.start:self.band.setGeometry(QRect(self.start,e.position().toPoint()).normalized())
    def mouseReleaseEvent(self,e):
        rect=self.band.geometry().intersected(self.rect())
        d=self.shot.devicePixelRatio()
        self.done.emit(self.shot.copy(QRect(int(rect.x()*d),int(rect.y()*d),int(rect.width()*d),int(rect.height()*d))) if rect.width()>10 and rect.height()>10 else None)

from review_tools import ReviewTools
class Panels(ReviewTools):
    def confirm(self,text):
        b=QMessageBox(QMessageBox.Question,"Nexus AI",text,QMessageBox.Yes|QMessageBox.No,self)
        b.setTextFormat(Qt.PlainText);b.setDefaultButton(QMessageBox.No)
        return b.exec()==QMessageBox.Yes
    def warn(self,msg):QMessageBox.warning(self,"Nexus AI",str(msg))
    def dialog(self,title,width=620,height=590):
        if self.hand or self.recording or self.hotkey or self.inserting:self.cancel()
        d=QDialog(self);d.setWindowTitle("Nexus AI   /   "+title);d.resize(width,height)
        outer=layout(d,True,17,12)
        row=layout(None,False)
        row.addWidget(label(title,"title"));row.addStretch();row.addWidget(btn("Done",d.accept,name="soft"))
        outer.addLayout(row)
        area=QScrollArea();area.setWidgetResizable(True);outer.addWidget(area)
        wrap=QWidget();wrap.setObjectName("root");area.setWidget(wrap)
        box=layout(wrap,True,6,10)
        return d,box
    def info(self,box,text):
        l=label(text,"muted");l.setWordWrap(True);l.setTextInteractionFlags(Qt.TextSelectableByMouse);box.addWidget(l)
        return l
    def row(self,box,*items):
        r=layout(None,False)
        for item in items:r.addWidget(item)
        box.addLayout(r)
    def pick(self,box,title,key,choices,initial=None):
        box.addWidget(label(title,"small"))
        w=QComboBox();w.setMinimumWidth(100)
        for title,v in choices:w.addItem(str(title),v)
        saved=self.store.get(key,initial)
        idx=next((i for i in range(w.count()) if w.itemData(i)==saved),0)
        w.setCurrentIndex(idx)
        def change(i):
            if i>=0:self.store.set(key,w.itemData(i));self.apply_style()
        w.currentIndexChanged.connect(change)
        box.addWidget(w)
        return w
    def toggle(self,box,title,key,default=False):
        w=QCheckBox(title);w.setChecked(bool(self.store.get(key,default)))
        def change(checked):
            self.store.set(key,checked)
            if key=="private":
                self.new_chat();self.note_app=None;self.last_note=None;self.last_note_btn.hide();self.note.clear()
            if not checked and (key.startswith("app.") or key in ("mic","audio","apps","files","controls","web","vision","voice_send","direct","insert","whatsapp","spotify","brightness","personal")):self.cancel()
            self.apply_style()
        w.toggled.connect(change)
        box.addWidget(w)
        return w
    def settings_panel(self,show_web=False):
        d,b=self.dialog("Settings")
        self.pick(b,"PERFORMANCE","profile",[(x,x) for x in ("Balanced","Light","CPU")],"Balanced")
        self.info(b,"Balanced uses 4,096 context tokens. Light uses 2,048. CPU requests no GPU layers. Speech recognition always runs on CPU.")
        self.toggle(b,"Use Light temporarily when memory is low","adaptive_load",True)
        self.info(b,"Alt+M toggles Mini. During active requests, Ctrl+Alt+Esc stops Nexus even from another app when Windows makes the shortcut available.")
        self.pick(b,"LOCAL MODEL","tag",[(x,x) for x in TAGS],TAGS[0])
        self.row(b,btn("Preload local model",lambda:(d.accept(),self.preload()),"pulse","soft"))
        self.info(b,"Optional. Start the local model with a short test prompt. First load may take several minutes. Stop cancels the request.")
        self.pick(b,"REPLY LANGUAGE","reply",[("Auto · match the prompt","auto"),("Egyptian Arabic · text only","ar"),("English","en")],"auto")
        self.pick(b,"TEXT SIZE","scale",[("Standard",0),("Large",2),("Extra large",4)])
        for key,title in [("light","Light theme"),("motion","Reduce motion"),("compact","Compact workspace"),("history","Save chat history on this device"),("private","Private mode · starts a fresh chat and skips history and memories")]:
            self.toggle(b,title,key)
        b.addWidget(label("PERMISSIONS","small"))
        for key,title in [("apps","Launch indexed apps"),("controls","Window and media controls"),("power","Allow shutdown requests · requires on-screen confirmation"),("files","Open approved local files and folders"),("vision","Preview and analyze images or a selected region"),("mic","Microphone access after activation"),("audio","English speech output"),("web","Allow browser searches after confirmation")]:
            control=self.toggle(b,title,key,key!="web")
            if key=="web" and show_web:
                def focus_web(toggle=control):
                    d.findChild(QScrollArea).ensureWidgetVisible(toggle)
                    toggle.setFocus()
                QTimer.singleShot(0,focus_web)
        self.toggle(b,"Insert reviewed drafts into compatible empty fields","insert",True)
        self.toggle(b,"Direct writing into a focused empty field during Live voice","direct",True)
        self.toggle(b,"Write directly in WhatsApp Desktop during Live voice","whatsapp",True)
        self.toggle(b,"Allow exact “Send it” for a verified WhatsApp message","voice_send",True)
        self.toggle(b,"Personal notes and preferences","personal",True)
        self.toggle(b,"Reviewed organization of approved folders","organize",True)
        self.toggle(b,"Review source code and save separate copies","edits",True)
        self.toggle(b,"Internal display brightness · 10–100%","brightness",True)
        self.toggle(b,"Spotify playback controls for the active Spotify session","spotify",True)
        self.toggle(b,"Pointer movement and scrolling in the last verified app","pointer",False)
        self.info(b,"Web search, YouTube, news and weather open a visible browser page. Only the requested query goes in the URL. Only the exact phrase “shut down my laptop” opens a power confirmation. Other sensitive commands remain blocked.")
        b.addWidget(btn("Voice and recognition",self.voice_panel,"mic"))
        d.exec()
    def voice_panel(self):
        d,b=self.dialog("Voice & recognition")
        self.info(b,"Tap Talk once for a single phrase or Live voice for conversation. Stop or Escape ends the session. Audio stays in memory. Arabic is supported for input and text replies only.")
        self.toggle(b,"Greet me and start Live voice when I open Nexus","welcome_live",False)
        self.info(b,"When enabled, a normal launch plays an English greeting, then listens without a wake word until you stop. People nearby can trigger responses or commands. Say “stop listening” or press Esc to switch the mic off. Mute, text-only and microphone restrictions take priority.")
        self.toggle(b,"Prepare local chat during welcome on AC power when memory allows","warm_voice",True)
        self.toggle(b,"Adapt to steady background noise","adaptive_gate",True)
        self.pick(b,"PAUSE AFTER SPEECH","end_pause",[("Natural · 800 ms",20),("Fast · 600 ms",15),("Longer pauses · 1.3 s",33)],20)
        self.row(b,btn("Dictation vocabulary",lambda:self.manage("spellings")),btn("Contact spellings",lambda:self.manage("contact_names")))
        self.pick(b,"SPEECH RECOGNITION","language",[("Auto · multilingual","auto"),("Arabic","ar"),("English","en")],"auto")
        try: audio=devices()
        except Exception: audio=[]
        for key,field in [("input","inputs"),("output","outputs")]:
            self.pick(b,key.upper()+" DEVICE",key,[("Windows default",None)]+[(x["host"]+"  ·  "+x["name"],x["id"]) for x in audio if x[field]])
        try:voices=windows_voices()
        except Exception:voices=[]
        self.pick(b,"ENGLISH VOICE","voice",[(v,v) for v in ["Piper · Lessac"]+voices])
        self.info(b,"Piper uses the selected output. Windows voices use the Windows default output.")
        self.pick(b,"PIPER SPEED","pace",[("Relaxed",.91),("Natural",1.),("Faster",1.1)],1.)
        def preview(tone=False):
            if not self.store.get("audio",True):return self.warn("Enable audio in Settings.")
            turn,token=self.fresh()
            def job():
                try:
                    self.events.emit(turn,"Speaking","")
                    if tone:self.voice.play("",self.store.get("output"),token,tone=True)
                    else:self.play_voice("Hello, I'm Nexus. What would you like to work on today?",token,lambda:None)
                    self.events.emit(turn,"Finished",False)
                except Exception as e:self.events.emit(turn,"Error",str(e))
            self.bg(job)
        self.row(b,btn("Preview English",preview,"sound"),btn("Test tone",lambda:preview(True)),btn("Stop",self.cancel,"stop"))
        self.toggle(b,"Send clear one-tap transcripts automatically","auto_send")
        self.toggle(b,"Headphones only · interrupt English playback on sustained sound","barge")
        self.info(b,"Live voice listens again after each answer. Clear commands can run immediately. Say “go to sleep” for standby or “stop listening” to end. Standard Live goes to standby after 90 seconds of silence. With the welcome option, it keeps listening without a wake word. In headset mode a loud sound stops speech. Repeat your words after playback stops.")
        self.info(b,"Hey Nexus listens locally for “Nexus”, “Hey Nexus” or “يا نيكسس”. Each wake starts a new chat. This uses transcription, so nearby speech can trigger it. Wake mode is always a separate choice.")
        self.info(b,"For direct writing, start Live voice, focus an empty field in another app and say “type here” plus your words. In WhatsApp, review the text and recipient in the chat. Only say “Send it” as a separate command if the voice bar shows the correct recipient. Nearby speech can be mistaken for you. Cancel stops voice approval and leaves the text in place.")
        self.info(b,"Use “type in search” plus a query in a focused search field, then say “confirm search”. Search must be enabled. For Spotify try “next song on Spotify”, “pause Spotify” or “resume Spotify”.")
        self.info(b,"Dictate writes a private draft. Say “finish dictation” to review, then choose Insert into app or Copy. You select the recipient and press Send in the destination.")
        def hands():
            d.accept();self.start_live(False)
        def calibrate():
            self.calibration=True;self.notify("Tap Talk and say an app name. Review the transcript, then open Apps.")
            d.accept()
        self.row(b,btn("Enable hands-free",hands),btn("Calibrate app names",calibrate))
        def refresh_audio():
            self.cancel()
            if self.voice.playing.is_set():return self.warn("Wait for playback to finish before refreshing.")
            self.notify("Device list refreshed. If a newly connected device is missing, restart Nexus.")
            d.accept();QTimer.singleShot(50,self.voice_panel)
        b.addWidget(btn("Refresh devices",refresh_audio))
        d.exec()
    def apps_panel(self):
        d,b=self.dialog("App library",700,650)
        self.info(b,"Choose a verified target. A personal alias takes priority. For calibration, record a name, review the transcript, select the app and confirm. Try a different recording afterwards.")
        searchbar=QLineEdit();searchbar.setPlaceholderText("Search installed apps or aliases")
        b.addWidget(searchbar)
        w=QListWidget();w.setMinimumHeight(190);b.addWidget(w)
        def load():
            w.clear();q=norm(searchbar.text())
            aliases=self.store.all("aliases")
            for a in self.engine.apps:
                personal=[k for k,v in aliases.items() if v==a.key]
                from intent import names
                if q and not any(q in x for x in [*names(a),*personal]):continue
                it=QListWidgetItem(a.label+("  /  "+", ".join(personal) if personal else ""))
                it.setToolTip(a.path);it.setData(Qt.UserRole,a);w.addItem(it)
            if w.count():w.setCurrentRow(0)
        load();self.refresh_apps=load;searchbar.textChanged.connect(load)
        path=self.info(b,"")
        def selected():
            it=w.currentItem()
            return it.data(Qt.UserRole) if it else None
        def details():path.setText(selected().path if selected() else "No selection")
        w.itemSelectionChanged.connect(details);details()
        def launch():
            if not selected():return
            item=selected()
            d.accept()
            self.direct(item.name,lambda s:self.engine.opened(item,s))
        def add():
            file,_=QFileDialog.getOpenFileName(d,"Choose a trusted portable app","","Applications (*.exe)")
            if not file:return
            if not allowed(file):return self.warn("Choose a local executable. Installers and command tools are blocked.")
            if self.confirm("Trust and index this application?\n"+file):
                self.store.put("portables",Path(file).stem,file);self.index()
        def alias(transcript=False):
            a=selected()
            if not a:return
            name,ok=QInputDialog.getText(d,"Personal alias","Name for "+a.name,text=self.entry.text() if transcript else "")
            if ok and norm(name) and self.confirm(f'Save “{name}” for\n{a.path}?'):
                if self.store.get("private") or not self.store.put("aliases",norm(name),a.key):self.warn("Saving disabled or sensitive text.")
                load()
        def pref(k):
            if selected():
                self.store.set(k,selected().key);details();path.setText("Preferred "+k+" · "+selected().name)
        def permissions():
            app=selected()
            if not app:return
            child,options=self.dialog("App permissions",500,320)
            self.info(options,app.name+"  ·  "+app.path)
            for key,text in (("open","Allow opening this app"),("control","Allow window and playback controls"),("write","Allow typing into this app")):
                self.toggle(options,text,"app."+app.key+"."+key,True)
            self.info(options,"Applies to verified app identities. Controls follow the executable or package when it is the active target.")
            child.exec()
        b.addWidget(btn("Permissions for selected app",permissions,"shield"))
        self.row(b,btn("Open",launch,name="primary"),btn("Add portable",add),btn("Refresh index",self.index))
        self.row(b,btn("Save alias",alias),btn("Use transcript",lambda:alias(True)),btn("Edit aliases",lambda:self.manage("aliases")))
        self.row(b,btn("Set as browser",lambda:pref("browser")),btn("Set as editor",lambda:pref("editor")),btn("Portable apps",lambda:self.manage("portables")))
        d.exec();self.refresh_apps=None
    def direct(self,text,fn):
        if self.in_note:self.leave_draft()
        turn,s=self.fresh()
        self.engine.pending=None;self.engine.en=self.store.get("reply")!="ar"
        self.state("Executing")
        self.engine.sensitive=False
        self.lines.append(("You",text));self.render_chat()
        def run():
            try:
                with self.lock:
                    if s.is_set():return
                    result=fn(s)
                self.events.emit(turn,"Result",result);self.events.emit(turn,"Finished",False)
            except Exception as e:self.events.emit(turn,"Error",str(e))
        self.bg(run)
    def files_panel(self):
        d,b=self.dialog("Files & folders",700,560)
        self.info(b,"Choose a local file or a folder to authorize. Folders allow name search inside them. Shortcuts, links, scripts and executable files cannot be opened here. Say “Open file notes” or “افتح مجلد الدراسة”.")
        w=QListWidget();w.setMinimumHeight(140);b.addWidget(w)
        def fill():
            w.clear()
            for path in self.store.all("roots"):w.addItem(path)
        def add(folder):
            path=QFileDialog.getExistingDirectory(d,"Approve folder") if folder else QFileDialog.getOpenFileName(d,"Approve file")[0]
            if not path:return
            try: path=approve(path)
            except Exception:return self.warn("Choose a supported local file or folder, excluding drives and links.")
            if self.confirm("Allow local access to this "+("folder and its contents" if folder else "file")+"?\n"+path):
                self.store.put("roots",path,True);fill()
        def open_item():
            if not w.currentItem():return
            path=w.currentItem().text();d.accept()
            self.direct(Path(path).name,lambda s:self.engine.local_open(target(path,path),s))
        def remove():
            if w.currentItem():self.store.delete("roots",w.currentItem().text());fill()
        fill()
        self.row(b,btn("Choose file",lambda:add(False)),btn("Choose folder",lambda:add(True)),btn("Revoke",remove),btn("Open",open_item,name="primary"))
        q=QLineEdit();q.setPlaceholderText("Find a name in approved locations")
        b.addWidget(q)
        def find_name():
            if not q.text().strip():return
            d.accept();self.direct(q.text(),lambda s:self.engine.find(q.text(),s,always=True))
        b.addWidget(btn("Search and choose",find_name))
        self.row(b,btn("Organize files",lambda:(d.accept(),self.organize_files())),btn("Review code",lambda:(d.accept(),self.review_code())))
        self.info(b,"For a one-time local summary use the paperclip. Scanned PDFs need a readable text layer.")
        d.exec()
    def manage(self,section):
        d,b=self.dialog(section.title(),640,490)
        w=QListWidget();b.addWidget(w)
        def fill():
            w.clear()
            for k,v in self.store.all(section).items():
                display=str(v)
                if section=="aliases":display=next((a.name for a in self.engine.apps if a.key==v),"Missing app")
                if section=="reminders":display=datetime.datetime.fromtimestamp(float(k)).strftime("%a %H:%M")+" · "+display
                item=QListWidgetItem((k+"  →  " if section in ("aliases","portables","contact_names","spellings") else "")+display)
                item.setData(Qt.UserRole,k);w.addItem(item)
        def remove():
            if w.currentItem() and self.confirm("Forget the selected entry?"):
                self.store.delete(section,w.currentItem().data(Qt.UserRole));fill()
                if section=="portables":self.index()
        def edit(new=False):
            if not new and not w.currentItem():return
            if self.store.get("private"):return self.warn("Private mode is enabled.")
            old=w.currentItem().data(Qt.UserRole) if not new else ""
            prev=self.store.all(section).get(old,"")
            value,ok=QInputDialog.getText(d,"Edit","Text",text=old if section=="aliases" else prev)
            if not ok or not value.strip():return
            if section in ("contact_names","spellings"):
                from ears import valid_pair
                from chat_intent import valid_name
                heard=old
                if new:heard,ok=QInputDialog.getText(d,"Pronunciation","Original recognized words")
                if not ok or not valid_pair(heard,value) or (section=="contact_names" and not valid_name(value)):
                    return self.warn("Use short, non-sensitive spellings.")
                heard=norm(heard) if section=="contact_names" else heard.strip().casefold()
                if heard in self.store.all(section) and not self.confirm("Replace this spelling?"):return
                self.store.put(section,heard,value.strip());fill();return
            k,v=(norm(value),prev) if section=="aliases" else (old or str(time.time()),value[:500])
            if k!=old and k in self.store.all(section) and not self.confirm("Replace existing entry?"):return
            if not self.store.put(section,k,v):return self.warn("Sensitive text cannot be saved.")
            if old and old!=k:self.store.delete(section,old)
            fill()
        fill()
        if section in ("memory","preferences","tasks"):
            self.info(b,"Keep short facts only. Never enter passwords, tokens or private keys.")
            b.addWidget(btn("Add task" if section=="tasks" else "Add memory",lambda:edit(True)))
        if section in ("contact_names","spellings"):
            self.info(b,"Saved locally with your permission. Used only for name review or draft text. No commands are learned.")
            b.addWidget(btn("Add spelling",lambda:edit(True)))
        if section in ("memory","preferences","aliases","reminders","tasks","contact_names","spellings"):b.addWidget(btn("Edit selected",edit))
        b.addWidget(btn("Forget selected",remove))
        d.exec()
    def history_panel(self):
        d,b=self.dialog("Local history & memory")
        self.info(b,"History is off by default. Enable it in Settings. Explicit notes remain local. Private mode skips notes and saved conversations.")
        w=QListWidget();b.addWidget(w)
        sessions=self.store.all("history")
        for key,lines in reversed(list(sessions.items())):
            it=QListWidgetItem(lines[0][1][:75]);it.setData(Qt.UserRole,key);w.addItem(it)
        def load():
            if not w.currentItem():return
            if self.store.get("private"):return self.warn("Leave private mode to resume a saved chat.")
            self.new_chat();self.session=w.currentItem().data(Qt.UserRole);self.lines=sessions[self.session]
            for a,c in zip(self.lines[::2],self.lines[1::2]):self.engine.remember_turn(a[1],c[1])
            self.render_chat();d.accept()
        def forget():
            if w.currentItem() and self.confirm("Delete this saved conversation?"):
                k=w.currentItem().data(Qt.UserRole);self.store.delete("history",k);w.takeItem(w.currentRow())
                if k==self.session:self.new_chat()
        def export():
            dest=QFileDialog.getSaveFileName(d,"Export private local data","nexus-export.json","JSON (*.json)")[0]
            if dest:Path(dest).write_text(json.dumps(self.store.export(),ensure_ascii=False,indent=2),"utf-8")
        b.addWidget(btn("Personal preferences",lambda:self.manage("preferences")))
        self.row(b,btn("Resume",load),btn("Delete",forget),btn("Memory",lambda:self.manage("memory")),btn("Export JSON",export))
        d.exec()
    def routines_panel(self):
        d,b=self.dialog("Routines & timers")
        from workflows import MODES,configured
        name=QComboBox();name.addItems(list(MODES));b.addWidget(name)
        desc=label("","muted");desc.setWordWrap(True);b.addWidget(desc)
        w=QListWidget();b.addWidget(w)
        choices={a.key:a.label for a in self.engine.apps}
        choices.update({r:r for r in self.store.all("roots") if Path(r).is_dir()})
        def load():
            w.clear()
            desc.setText({"Study":"Starts a focus timer after opening your resources.","Programming":"Adds a code review shortcut. Save changes to a new copy.","Good Morning":"Shows the time, local reminders and tasks.","Gaming":"Shows device load and defers Nexus reminders until you end the mode."}[name.currentText()])
            for value in configured(self.engine,name.currentText()):
                item=QListWidgetItem(choices.get(value,"Missing target"));item.setData(Qt.UserRole,value);w.addItem(item)
        def save(steps):
            if self.store.get("private"):return self.warn("Private mode is enabled.")
            self.store.put("routines",name.currentText(),steps);load()
        def modify(add):
            steps=configured(self.engine,name.currentText())
            if add and len(steps)<8 and choices:steps.append(choice.currentData())
            elif not add and w.currentRow()>=0:steps.pop(w.currentRow())
            save(steps)
        choice=QComboBox()
        for k,v in choices.items():choice.addItem(v,k)
        b.addWidget(choice);name.currentIndexChanged.connect(load);load()
        self.row(b,btn("Add step",lambda:modify(True)),btn("Remove",lambda:modify(False)),btn("Review & run",lambda:(d.accept(),self.submit(name.currentText()+" routine"))))
        self.pick(b,"Study timer (minutes)","focus_minutes",[("15",15),("25",25),("45",45),("60",60),("90",90)],25)
        self.info(b,"Up to 8 apps or approved folders. Reminders run while Nexus is open. For local appointments type e.g. appointment 2030-06-01 15:00 Study group")
        self.row(b,btn("Tasks",lambda:self.manage("tasks")),btn("End mode",lambda:self.set_mode("")))
        self.row(b,btn("Set reminder",lambda:(d.accept(),self.entry.setText("Remind me in 10 minutes Study"))),btn("Manage reminders",lambda:self.manage("reminders")))
        d.exec()

    def setup_panel(self):
        d,b=self.dialog("Setup & repair",700,640)
        self.info(b,"Everything runs on this computer. No API keys. Existing components are reused. Only checked items are downloaded after confirmation.\n"+str(ASSETS))
        options={}
        def item(key,text,present):
            w=QCheckBox(text+("   ·   Found" if present else "   ·   Missing"))
            w.setChecked(not present);b.addWidget(w);options[key]=w
        item("runtime","Ollama for Windows   ·   1,808.75 MB   ·   MIT",bool(installed()))
        tag=self.store.get("tag",TAGS[0])
        name,version=tag.split(":")
        found=(ASSETS/f"models/manifests/registry.ollama.ai/library/{name}/{version}").is_file()
        item("chat",tag+"   ·   "+dict(zip(TAGS,["3,324.17","~2,700","~2,500"]))[tag]+" MB   ·   Apache 2.0",found)
        item("small","Whisper small   ·   486.21 MB   ·   MIT",all((ASSETS/key).exists() for key in FILES if key.startswith("small/")))
        item("en","Piper Lessac US   ·   63.21 MB   ·   See model card",ready("en"))
        self.info(b,"Piper engine · GPL-3.0. Voice repository · MIT. Dataset terms are separate. Review the Lessac model card and the upstream data license before redistribution. No training dataset is downloaded.\nhttps://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/lessac/medium/MODEL_CARD\nhttps://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html")
        self.info(b,"On shared Ollama, tags use the service's model directory. The local file check above only inspects Nexus storage. Change model in Settings before an optional fallback download.")
        progress=self.info(b,"Ready")
        self.download_stop=threading.Event()
        def begin():
            chosen=[k for k,v in options.items() if v.isChecked()]
            if not chosen:progress.setText("Choose an item to verify or repair.");return
            if not self.confirm("Download or repair selected local components?\n"+", ".join(chosen)):return
            self.download_stop=threading.Event();stop=self.download_stop
            start.setEnabled(False)
            def run():
                def log(text):self.events.emit(-1,"Task",lambda:progress.setText(text))
                try:
                    if "runtime" in chosen and not installed():runtime(log,stop)
                    for k,v in FILES.items():
                        if stop.is_set():raise InterruptedError()
                        if k.split("/")[0] in chosen:fetch(k,v,log,stop)
                    if "chat" in chosen and not stop.is_set():self.engine.bot.pull(tag,log,stop)
                    log("Cancelled" if stop.is_set() else "Complete. You can close Setup.")
                except Exception as e:log("Cancelled" if stop.is_set() else "Retry after checking your connection. "+str(e))
                finally:self.events.emit(-1,"Task",lambda:start.setEnabled(True))
            self.bg(run)
        start=btn("Install / retry",begin,name="primary")
        self.row(b,start,btn("Cancel",lambda:self.download_stop.set()))
        def shortcut():
            import win32com.client
            shell=win32com.client.Dispatch("WScript.Shell")
            dst=Path(shell.SpecialFolders("Desktop"))/"Nexus AI.lnk"
            if dst.exists() and not self.confirm("Replace the Nexus AI shortcut?"):return
            link=shell.CreateShortcut(str(dst));link.TargetPath=str(ROOT/".venv/Scripts/pythonw.exe")
            link.Arguments='"'+str(ROOT/"main.py")+'"';link.WorkingDirectory=str(ROOT)
            link.IconLocation=str(ROOT/"nexus.ico");link.Save();progress.setText("Desktop shortcut created.")
        b.addWidget(btn("Create desktop shortcut",shortcut))
        d.exec()
    def checks_panel(self):
        d,b=self.dialog("Diagnostics & guided checks",740,655)
        self.info(b,"Run these checks yourself. Only mark Pass after observing the result. Retry resets the check. Results stay on this device.")
        tasks=[
            ("Microphone","Tap Talk once. Confirm the level and review your transcript."),
            ("English playback","Use Preview English. Confirm the selection sounds clear."),
            ("Pronunciation","Calibrate an app name in Voice settings. Test with a fresh recording."),
            ("Interruption","Start English playback. Press Esc, then try the mic."),
            ("Conversation","Alternate typing and speaking for ten turns. Ask about an earlier turn."),
            ("Windows apps","Open Notepad, ask what opened, minimize it and restore it."),
            ("Restart","Save a test note under History → Memory. Restart, verify and forget it."),
            ("Offline","With no connection, check a local answer and an app launch."),
            ("Vision","Select a harmless region. Review it, send and verify the description."),
            ("Wake phrases","Click Hey Nexus. Try a different phrase first, then say Hey Nexus. Stop listening afterwards.")]
        for name,instruction in tasks:
            state=label(name+"   ·   "+self.store.all("checks").get(name,"Pending"))
            def mark(value,n=name,w=state):
                self.store.put("checks",n,value);w.setText(n+"   ·   "+value)
            self.row(b,state,*[btn(v,lambda v=v,mark=mark:mark(v)) for v in ("Pass","Fail","Retry")])
            self.info(b,instruction)
        details=QPlainTextEdit();details.setReadOnly(True);details.setMinimumHeight(220)
        def check():
            details.setPlainText("Reading local hardware…")
            def go():
                try: result=json.dumps(preflight(),ensure_ascii=False,indent=2)
                except Exception as e:result=str(e)
                self.events.emit(-1,"Task",lambda:details.setPlainText(result))
            self.bg(go)
        b.addWidget(btn("Run read-only preflight",check));b.addWidget(details)
        d.exec()
    def detach(self):
        self.attached=None;self.remove_attach.hide()
    def attach(self):
        if self.hand or self.recording:self.cancel()
        path=QFileDialog.getOpenFileName(self,"Choose a local document or image","","Supported files (*.txt *.md *.pdf *.py *.cpp *.c *.js *.ts *.css *.java *.json *.xml *.log *.html *.cs *.sql *.csv *.png *.jpg *.jpeg *.bmp *.webp)")[0]
        if not path:return
        if not self.store.get("files",True):return self.warn("Enable file access in Settings first.")
        if Path(path).suffix.lower() in (".png",".jpg",".jpeg",".bmp",".webp"):
            self.preview(QPixmap(path));return
        def job():
            try:
                body=extract(path)
                if not body.strip():raise ValueError("No readable text layer")
                self.events.emit(-1,"Task",lambda:self.attach_data("text",body,Path(path).name+" · excerpt only"))
            except Exception as e:
                self.events.emit(-1,"Problem","Cannot read text. Choose a local text file or a PDF with a text layer.")
        self.bg(job)
    def attach_data(self,kind,payload,title):
        self.attached=(kind,payload);self.remove_attach.setText("  "+title+"   ×");self.remove_attach.show()
        if not self.entry.text():self.entry.setText("Explain this image." if kind=="image" else "Summarize this excerpt.")
        self.entry.setFocus()
    def capture_region(self,request=None):
        if self.hand or self.recording:self.cancel()
        if not self.store.get("vision",True):return self.warn("Enable vision in Settings.")
        if self.attached:return self.notify("Remove or finish the current attachment first.")
        if not self.confirm("Capture one screen in memory for cropping? Review the region before local analysis. Esc cancels."):return
        if self.in_note:self.leave_draft()
        self.cancel();self.state("Selecting region");self.notify("One-time capture • Esc to discard")
        session=self.turn
        screen=self.screen()
        self.hide()
        def start():
            if session!=self.turn or not self.store.get("vision",True):self.show();return
            self.crop=Crop(screen)
            def finish(pm):
                self.crop.hide();self.crop.shot=QPixmap();self.crop.deleteLater()
                self.show();self.activateWindow()
                self.notify("");self.state("Idle")
                if pm is not None and session==self.turn:self.preview(pm,request)
            self.crop.done.connect(finish);self.crop.show();self.crop.activateWindow()
        QTimer.singleShot(330,start)
    def preview(self,pm,request=None):
        if not self.store.get("vision",True) or pm.isNull():return self.warn("Image unavailable or vision disabled.")
        d=QDialog(self);d.setWindowTitle("Local image preview")
        b=layout(d,True,18);image=label("");image.setPixmap(pm.scaled(650,380,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        b.addWidget(image);self.info(b,"Check for private information. Attach once, then press Send to analyze locally.")
        from screen_help import TASKS
        task=QComboBox();task.addItems(list(TASKS))
        if request:task.setCurrentText(request[0])
        b.addWidget(task)
        self.row(b,btn("Cancel",d.reject),btn("Attach once",d.accept,name="primary"))
        if d.exec()!=QDialog.Accepted:return
        side=512 if self.store.get("profile")=="Light" or self.engine.bot.low_memory else 960
        raw=QByteArray();buff=QBuffer(raw);buff.open(QIODevice.WriteOnly)
        if not pm.scaled(side,side,Qt.KeepAspectRatio,Qt.SmoothTransformation).save(buff,"JPG",88):return self.warn("Image encoding failed.")
        if request and not self.entry.text():self.entry.setText(request[1])
        self.attach_data("image",base64.b64encode(bytes(raw)).decode(),task.currentText()+" · one image")
        self.attached=self.attached+(task.currentText(),)
        self.notify("Image attached once. Review your question. Send analyzes locally, × discards.")
