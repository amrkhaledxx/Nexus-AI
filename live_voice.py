"""Visible, cancellable listening sessions. The optional welcome runs on normal UI launch only."""
import time,threading,queue
from design import *
from conversation import spoken_turn
from chat_intent import parse_chat
from power import exact_request

import field
from direct_voice import DirectVoice

class LiveVoice(DirectVoice):
    def setup_voice_bar(self):
        self.free_talk=False
        self.welcome_due=False;self.greeting_turn=None
        self.warm_pending=False;self.warm_stop=threading.Event()
        self.retry_prompt_at=0.0
        flags=Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus
        self.voice_bar=QFrame(None,flags)
        self.voice_bar.setAttribute(Qt.WA_ShowWithoutActivating)
        self.voice_bar.setObjectName("card")
        box=layout(self.voice_bar,True,8,5)
        row=layout(None,False,0,6);box.addLayout(row)
        self.bar_status=btn(" Nexus",self.bring_back,"mic","soft","Show Nexus",34)
        row.addWidget(self.bar_status)
        self.finish_btn=btn(" Finish",self.toggle_dictation,"mic","soft","Finish dictation and review",34)
        row.addWidget(self.finish_btn)
        row.addWidget(btn(" Stop",self.cancel,"stop","stop","Stop listening and speech",34))
        self.setup_direct(box)
    def bring_back(self):
        self.full_view()
    def sync_voice_bar(self):
        if self.testAttribute(Qt.WA_DontShowOnScreen):return
        show=(self.hand or self.recording) and not self.isActiveWindow() and (self.isVisible() or self.isMinimized() or bool(self.direct_status))
        if not show:
            self.voice_bar.hide();return
        self.bar_status.setText(" Nexus   ·   "+self.status.text())
        self.finish_btn.setVisible(self.dictating)
        self.voice_bar.adjustSize()
        rect=self.screen().availableGeometry()
        self.voice_bar.move(rect.right()-self.voice_bar.width()-18,rect.bottom()-self.voice_bar.height()-18)
        self.voice_bar.show()
    def voice_state(self):
        self.live_btn.setText(" End live" if self.hand and not self.wait_wake and not self.dictating else " Live voice")
        self.wake_btn.setText(" Disarm" if self.hand and self.wait_wake else " Hey Nexus")
        self.dictate_btn.setText(" Finish" if self.dictating else " Dictate")
        self.mic.setText(" Finish" if self.recording else " Talk")
        mode=("Dictation" if self.dictating else "Wake listening" if self.wait_wake else "Live voice") if self.hand else ("Mic on" if self.recording else "Tap to speak")
        self.duplex.setText(mode+"   ·   Esc to stop")
        self.sync_voice_bar()
    def queue_welcome(self):
        """Only the primary interactive launch can schedule this. Never rearm on focus."""
        if self.store.get("welcome_live",False) and not self.turn:
            self.welcome_due=True
            QTimer.singleShot(200,self,self.begin_welcome)
    def begin_welcome(self):
        if not self.welcome_due:return
        self.welcome_due=False
        if (self.turn or not self.isVisible() or self.isMinimized() or QApplication.activeModalWidget()
            or self.hand or self.recording or self.in_note or self.attached or self.entry.text()
            or self.engine.pending or not self.store.get("welcome_live",False)):return
        if not self.store.get("mic",True):
            self.notify("Automatic conversation skipped. Microphone access is disabled.");return
        if not self.can_speak() or self.store.get("reply")=="ar":
            self.notify("Automatic conversation paused. Check mute, English audio and reply language. Mic off.");return
        self.hand=True;self.free_talk=True;self.wait_wake=False;self.last_voice=time.monotonic()
        self.warm_pending=True
        self.greeting_turn=self.turn+1
        self.speak_once("Hey, welcome back! What's on your mind?")
        self.notify("Welcome back! What's on your mind?   ·   Listening starts after this greeting. Esc cancels.")
    def warm_conversation(self,report):
        """One optional preload on AC with ample *free* RAM and GPU space. Never pull a model."""
        if not self.warm_pending or not self.hand or not self.free_talk or self.wait_wake:return
        self.warm_pending=False
        if not report or self.lines or self.engine.pending or self.engine.bot.lock.locked():return
        if self.store.get("profile","Balanced")!="Balanced" or not report.get("AC"):return
        try:
            if report["available_GiB"]<3.6 or int(report["gpu"]["memory.free"])<4352:return
        except (KeyError,ValueError,TypeError):return
        tag=self.store.get("tag","qwen3.5:4b")
        if not self.store.get("warm_voice",True):return
        self.warm_stop=stop=threading.Event()
        def load():
            try:self.engine.bot.warm_voice(tag,stop)
            except Exception:pass  # Normal chat will report missing or unavailable components.
        self.bg(load)
    def can_speak(self):
        return self.store.get("audio",True) and not self.store.get("mute",False)
    def speak_once(self,line):
        if not self.can_speak():
            self.state("Idle");self.resume_listen();return
        turn,token=self.fresh()
        self.state("Speaking")
        def play():
            try:
                self.play_voice(line,token,lambda:None)
                self.events.emit(turn,"Finished",False)
            except Exception:self.events.emit(turn,"Error","Check the English voice and output device.")
        self.bg(play)
    def start_live(self,standby=False):
        if self.hand and not self.dictating and standby==self.wait_wake:
            return self.cancel()
        if not self.store.get("mic",True):return self.notify("Microphone disabled in Settings.")
        if self.entry.text() or self.attached:return self.notify("Finish the message or remove the attachment first.")
        if self.engine.pending:return self.notify("Confirm or cancel the current request on screen first.")
        if self.in_note:self.leave_draft()
        self.cancel()
        self.free_talk=bool(self.store.get("welcome_live",False) and not standby)
        self.hand=True;self.wait_wake=standby;self.last_voice=time.monotonic()
        self.state("Idle");self.listen(True)
    def wake_chat(self):
        # Only the previous voice chat lives in RAM. A normal New chat drops this buffer.
        old=(self.session,self.lines,self.engine.history,self.engine.summary,self.engine.last,self.engine.desktop.last,self.sensitive_chat,self.engine.last_file)
        backup=old if self.lines else self.previous
        continuous=self.free_talk
        self.new_chat()
        self.free_talk=continuous
        self.previous=backup
        self.previous_btn.setVisible(bool(backup))
        self.hand=True;self.wait_wake=False;self.last_voice=time.monotonic()
        self.state("Idle")
    def restore_previous(self):
        if not self.previous or self.entry.text() or self.attached:return
        old=self.previous
        self.wake_chat()
        self.hand=False
        self.session,self.lines,self.engine.history,self.engine.summary,self.engine.last,self.engine.desktop.last,self.sensitive_chat,self.engine.last_file=old
        if self.previous is old:self.previous=None
        self.previous_btn.setVisible(bool(self.previous))
        self.render_chat();self.set_motion();self.state("Idle")
    def tap(self):
        if self.recording:return self.release_mic()
        if self.hand:self.cancel()
        self.listen()
    def listen(self,auto=False):
        if not self.store.get("mic",True):
            self.cancel();self.notify("Microphone disabled in Settings.");return
        if auto and (not self.hand or self.recording or self.status.text()!="Idle"):return
        if not auto:self.hand=False;self.wait_wake=False
        if not self.dictating:
            if self.entry.text() or self.engine.pending or (auto and self.attached):
                self.hand=False;self.wait_wake=False;self.voice_state()
                self.notify("Finish the message or confirm the pending choice on screen first.");return
        turn,token=self.fresh()
        self.release=threading.Event();release=self.release
        self.voice.adaptive=self.store.get("adaptive_gate",True)
        self.voice.endpoint=14 if self.wait_wake else self.store.get("end_pause",20)
        self.recording=True
        self.state("Dictating" if self.dictating else "Awaiting wake" if self.wait_wake else "Listening")
        if self.dictating:return self.stream_note(turn,token,release)
        if self.wait_wake:self.notify("Local mic on. Say “Hey Nexus” to start a new chat. Stop turns listening off.")
        elif self.free_talk:self.notify("Mic on   ·   Talk naturally in English or Arabic. Say “stop listening” or press Esc to turn it off.")
        elif self.hand and not self.dictating:self.notify("Listening for your next turn. Say “stop listening” to end or “go to sleep” to wait for Hey Nexus.")
        if self.direct_status:self.notify(self.paint_direct())
        allow_spelling=not (self.wait_wake or self.direct_ticket or self.contact_pending or self.attached or self.calibration)
        allow_music=auto and allow_spelling and self.store.get("controls",True) and self.store.get("spotify",True)
        def run():
            def emit(k,v):self.events.emit(turn,k,v)
            origin_seen=False
            def level(v):
                nonlocal origin_seen
                if auto and not origin_seen and v>.135:
                    origin_seen=True
                    emit("VoiceOrigin",field.foreground())
                emit("Level",v)
            try:
                audio=self.voice.capture(self.store.get("input"),release,token,level,True)
                if token.is_set():return
                if len(audio)<3200:
                    emit("Transcript",("",True,auto));return
                emit("Transcribing","")
                line,weak=self.voice.transcribe(audio,self.store.get("language","auto"),token,transport=allow_music)
                hint=parse_chat(line) if allow_spelling else None
                if hint and hint.retry and self.store.get("language","auto")=="auto" and not token.is_set():
                    other=self.voice.contact_spelling(audio,token)
                    if other and other.casefold()!=hint.name.casefold():emit("ChatSpelling",other)
                if not token.is_set():emit("Transcript",(line,weak,auto))
            except Exception as e:emit("Error","Check microphone permission, device and Whisper setup. "+str(e))
        self.bg(run)
    def stream_note(self,turn,token,release):
        from speech import resample
        queue_in=queue.Queue(5)
        finished=threading.Event()
        def emit(k,v):self.events.emit(turn,k,v)
        def read():
            try:
                with self.voice.input_lock:
                    self.voice.capture_blocks(self.store.get("input"),release,token,lambda v:emit("Level",v),True,
                                              lambda x,sr:queue_in.put_nowait((x,sr)),True)
            except queue.Full:
                token.set();emit("Error","Dictation could not keep up. Check the last phrases and try again.")
            except Exception as e:
                token.set();emit("Error","Check your input device. "+str(e))
            finally:finished.set()
        def decode():
            try:
                lang=self.store.get("language","auto")
                while not token.is_set():
                    try:audio,sr=queue_in.get(timeout=.08)
                    except queue.Empty:
                        if finished.is_set() and queue_in.empty():break
                        continue
                    line,weak=self.voice.transcribe(resample(audio,sr,16000),lang,token)
                    if line.strip() and not token.is_set():emit("Transcript",(line,weak,True))
                if not token.is_set():emit("NoteEnd",None)
            except Exception as e:
                token.set();emit("Error","Check speech recognition. "+str(e))
        self.bg(decode);self.bg(read)
    def release_mic(self): self.release.set()
    def resume_listen(self):
        turn=self.turn
        if self.hand:QTimer.singleShot(130,lambda:self.listen(True) if turn==self.turn and self.hand else None)
    def transcript(self,line,weak,auto):
        if self.dictating:return self.note_transcript(line,weak)
        self.recording=False;self.state("Idle")
        if self.entry.text() or self.engine.pending:
            self.hand=False;self.wait_wake=False;self.voice_state()
            return self.notify("Voice paused. Your current text or pending choice is unchanged.")
        if self.calibration:
            self.calibration=None;self.entry.setText(line);self.edited(line)
            return self.notify("Correct the transcript, then choose Apps → Use transcript to confirm an alias.")
        if not auto and self.attached is None:
            hint=parse_chat(line)
            if hint:return self.review_contact(hint,weak)
        if auto:
            if not self.hand:return
            if self.attached is None and self.direct_voice(line,weak):return
            action=spoken_turn(line,weak,self.wait_wake)
            if action.kind=="stop":return self.cancel()
            if action.kind=="sleep" or (not self.free_talk and action.kind=="ignore" and time.monotonic()-self.last_voice>90):
                self.wait_wake=True
            if action.kind in ("sleep","ignore"):
                self.resume_listen();return
            if action.fresh:
                self.wake_chat()
                if action.kind=="send" and self.direct_voice(action.text,weak):return
            self.last_voice=time.monotonic()
            if action.kind=="greet":return self.speak_once("I'm listening.")
            if action.kind=="unclear":
                if self.free_talk:
                    # Never execute weak speech. Avoid repeatedly speaking over noise.
                    if time.monotonic()-self.retry_prompt_at>15:
                        self.retry_prompt_at=time.monotonic()
                        self.speak_once("I didn't catch that. Could you say it again?")
                    else:self.resume_listen()
                    return
                self.hand=False;self.wait_wake=False;self.voice_state()
            line=action.text
        if not line:
            self.notify("No clear speech. Tap Talk to try again.");return
        self.entry.setText(line);self.edited(line)
        self.weak=weak
        if weak:
            self.review_view()
            self.notify("Uncertain transcript. Correct the words before continuing. Microphone off.");return
        if exact_request(line) and self.attached is None:return self.send()
        if auto or self.store.get("auto_send",False):return self.send(voice_turn=auto and self.free_talk)
        self.notify("Review this transcript, then press Enter.")
    def interrupt_playback(self):
        if not self.hand or self.dictating:return
        self.cancel(False);self.engine.pending=None
        self.state("Idle");self.notify("Speech interrupted. Repeat your request when Listening appears.")
        self.resume_listen()
