import os,time,re,threading,math,queue
from assets import ASSETS
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"

VOICES={"en":"en_US-lessac-medium"}
def voice_path(lang): return ASSETS/lang/(VOICES[lang]+".onnx")
def ready(lang):
    if lang!="en": return False
    p=voice_path(lang)
    return p.exists() and p.with_suffix(".onnx.json").exists()
def clean_text(text):
    text=re.sub(r"(?s)\x60\x60\x60.*?(?:\x60\x60\x60|$)|\x60[^\x60]*\x60|(?:https?://|www\.)\S+|[a-zA-Z]:\\[^\n]+"," ",text)
    return re.sub(r"\s+"," ",re.sub(r"[*#_~<>|\u2066-\u2069]"," ",text)).strip()
def phrases(text,default="en"):
    if default!="en" or re.search("[\u0600-\u06ff]",text): return
    words=clean_text(text).split()
    for i in range(0,len(words),32):
        yield "en"," ".join(words[i:i+32])
def resample(x,src,dst):
    if src==dst: return x
    if dst>src:
        import numpy as np
        return np.interp(np.arange(round(len(x)*dst/src))*src/dst,np.arange(len(x)),x).astype("float32")
    from scipy.signal import resample_poly
    g=math.gcd(int(src),int(dst))
    return resample_poly(x,int(dst)//g,int(src)//g).astype("float32")

class Speech:
    def __init__(self):
        self.voices={}
        self.endpoint=20
        self.adaptive=True
        self.noise_floor=.009
        self.stt=None;self.last_decode=0
        self.output_lock=threading.Lock()
        self.input_lock=threading.Lock()
        self.infer_lock=threading.Lock()
        self.playing=threading.Event()
        self.silent_until=0
    def generate(self,text,lang,pace=1.0):
        if lang!="en" or re.search("[\u0600-\u06ff]",text): raise ValueError("English speech only")
        import numpy as np
        from piper_tts import PiperVoice,SynthesisConfig
        if not ready(lang): raise RuntimeError("Missing "+VOICES[lang]+" pair. Use Setup > Repair.")
        if lang not in self.voices:
            self.voices[lang]=PiperVoice.load(voice_path(lang),use_cuda=False)
        config=SynthesisConfig(length_scale=1.0/pace,noise_scale=.5,noise_w_scale=.333)
        for chunk in self.voices[lang].synthesize(text,syn_config=config):
            x=chunk.audio_float_array.copy()
            if not len(x): continue
            n=min(len(x)//2,round(chunk.sample_rate*.007))
            if n:
                ramp=np.linspace(0,1,n)
                x[:n]*=ramp
                x[-n:]*=ramp[::-1]
            yield np.clip(x*.87,-.96,.96),chunk.sample_rate
    def play(self,text,device,stop,pace=1.0,first=lambda:None,tone=False,default="en"):
        import sounddevice as sd,numpy as np
        with self.output_lock:
            if stop.is_set(): return
            rate=int(sd.query_devices(device,"output")["default_samplerate"])
            block=int(rate*.025)
            self.playing.set()
            try:
                with sd.OutputStream(samplerate=rate,device=device,channels=1,dtype="float32",latency="low") as stream:
                    sent=False
                    def write(x):
                        nonlocal sent
                        for i in range(0,len(x),block):
                            if stop.is_set():
                                stream.abort()
                                return
                            stream.write(np.ascontiguousarray(x[i:i+block],dtype="float32"))
                            if not sent: first();sent=True
                    if tone:
                        t=np.arange(int(rate*.36))/rate
                        write(.09*np.sin(2*np.pi*523*t)*np.sin(np.pi*t/.36)**2)
                    else:
                        for lang,line in phrases(text,default):
                            if stop.is_set(): return
                            for x,sr in self.generate(line,lang,pace):
                                if stop.is_set(): return
                                write(resample(x,sr,rate))
                                if stop.is_set(): return
                                write(np.zeros(int(.045*rate),dtype="float32"))
            finally:
                self.silent_until=time.monotonic()+.32
                self.playing.clear()
    def monitor(self,device,done,stop,interrupt):
        """Optional headset-only noise gate. Monitor samples never reach the recognizer."""
        import numpy as np,sounddevice as sd
        with self.input_lock:
            if done.is_set() or stop.is_set():return
            try:
                rate=int(sd.query_devices(device,"input")["default_samplerate"])
                hot=0
                with sd.InputStream(device=device,channels=1,samplerate=rate,dtype="float32") as stream:
                    while not done.is_set() and not stop.is_set() and self.playing.is_set():
                        block,_=stream.read(int(.04*rate))
                        hot=hot+1 if np.sqrt(np.mean(block**2))>.035 else 0
                        if hot>=6 and not done.is_set() and not stop.is_set():
                            interrupt();return
            except Exception:return
    def contact_spelling(self,audio,stop):
        """A second reading is an editable suggestion only, never a command or approval."""
        import numpy as np
        from chat_intent import parse_chat
        if stop.is_set() or self.stt is None or len(audio)>16000*12:return ""
        with self.infer_lock:
            if stop.is_set():return ""
            try:
                segments,_=self.stt.transcribe(np.pad(audio,(2400,4800)).astype("float32"),
                    language="en",task="transcribe",beam_size=3,temperature=0,condition_on_previous_text=False,
                    without_timestamps=True,vad_filter=True)
                parts=list(segments)
                if len(parts)!=1 or parts[0].no_speech_prob>.35 or parts[0].avg_logprob<-.95:return ""
                hint=parse_chat(parts[0].text)
                if hint and not hint.approximate and re.search("[A-Za-z]",hint.name):return hint.name
            except Exception:return ""
            finally:self.stt.cached=None
        return ""
    def retry_transport(self,samples,line,stop):
        """Only retry short, already Spotify-specific transport phrases. Never rewrite arbitrary text."""
        from music import spotify_request
        if spotify_request(line) or stop and stop.is_set():return
        prefix=re.fullmatch(r"(next|previous|skip)(?:['’]s)? [a-zA-Z]{2,10} (?:on |in )?spotify[.!]?",line.strip(),re.I)
        if not prefix:return
        expected="previous" if prefix[1].lower()=="previous" else "next"
        try:
            segments,_=self.stt.transcribe(samples,language="en",task="transcribe",beam_size=4,
                initial_prompt="Music playback controls. Next song on Spotify. Previous song on Spotify. Skip track.",
                temperature=0,condition_on_previous_text=False,without_timestamps=True,
                vad_filter=True,vad_parameters=dict(min_silence_duration_ms=650,speech_pad_ms=300,min_speech_duration_ms=160))
            guesses=list(segments)
            if len(guesses)!=1:return
            candidate=guesses[0].text.strip()
            if (guesses[0].avg_logprob>=-.5 and guesses[0].no_speech_prob<=.20 and
                re.fullmatch(r"(next|skip|previous) (?:song|track) (?:on |in )?spotify[.!]?",candidate,re.I) and
                spotify_request(candidate)==expected):return candidate
        finally:self.stt.cached=None
    def release_idle(self):
        if not self.infer_lock.acquire(False):return False
        try:
            if time.monotonic()-self.last_decode<240:return False
            self.stt=None
            return True
        finally:self.infer_lock.release()
    def transcribe(self,audio,language="auto",stop=None,transport=False):
        import numpy as np
        if len(audio)<3200 or np.max(np.abs(audio))<.009 or np.mean(audio**2)<.000003: return "",True
        with self.infer_lock:
            if stop and stop.is_set(): return "",True
            self.last_decode=time.monotonic()
            if self.stt is None:
                if not (ASSETS/"small/model.bin").exists(): raise RuntimeError("Whisper small missing. Use Setup > Repair.")
                from faster_whisper import WhisperModel
                class UtteranceModel(WhisperModel):
                    # The pinned decoder excludes the last feature frame. Match that
                    # boundary during language ID, then reuse only byte-identical input.
                    cached=None
                    reused=False
                    def detect_language(self,*args,**kwargs):
                        features=kwargs.get("features")
                        if features is not None and features.shape[-1]>1:
                            kwargs["features"]=features[...,:-1]
                        return super().detect_language(*args,**kwargs)
                    def encode(self,features):
                        old=self.cached
                        self.cached=None
                        if old is not None and np.array_equal(old[0],features):
                            self.reused=True
                            return old[1]
                        out=super().encode(features)
                        self.cached=(features.copy(),out)
                        return out
                self.stt=UtteranceModel(str(ASSETS/"small"),device="cpu",compute_type="int8",cpu_threads=5,num_workers=1,local_files_only=True)
            samples=np.pad(audio,(2400,4800)).astype("float32")
            try:
                self.stt.reused=False
                segments,info=self.stt.transcribe(samples,language=None if language=="auto" else language,
                    task="transcribe",beam_size=1,best_of=1,without_timestamps=True,temperature=0,condition_on_previous_text=False,
                    vad_filter=True,vad_parameters=dict(min_silence_duration_ms=650,speech_pad_ms=300,min_speech_duration_ms=160))
                ss=[s for s in segments if s.no_speech_prob<.73 and s.avg_logprob>-1.3]
            finally:self.stt.cached=None
            line=" ".join(s.text.strip() for s in ss).strip()
            if re.fullmatch(r"(?i)(?:شكرا(?: على المشاهدة)?|thanks for watching|اشتركوا في القناة)[.! ]*",line): return "",True
            if transport and len(ss)==1 and ss[0].avg_logprob>=-.65 and ss[0].no_speech_prob<=.28:
                line=self.retry_transport(samples,line,stop) or line
            if re.fullmatch(r"(?i)(?:send it|confirm search|[أا]كد البحث|open (?:the )?chat|افتح الشات|افتح المحادث[هة])[.!]?",line):
                return line,len(ss)!=1 or ss[0].no_speech_prob>.18 or ss[0].avg_logprob<-.50
            return line,not ss or any(s.no_speech_prob>.28 or s.avg_logprob<-.65 for s in ss)
    def capture(self,device,release,stop,level,auto=False):
        import numpy as np
        clips=[]
        with self.input_lock:
            self.capture_blocks(device,release,stop,level,auto,lambda x,sr:clips.append((x,sr)),False)
        return resample(*clips[0],16000) if clips and not stop.is_set() else np.empty(0,dtype="float32")
    def capture_blocks(self,device,release,stop,level,auto,sink,continuous):
        """Keep the device open for the whole dictation. Segmentation runs on input frames."""
        import numpy as np,sounddevice as sd
        from collections import deque
        if stop.is_set():return
        while self.playing.is_set() or time.monotonic()<self.silent_until:
            if stop.wait(.025):return
        rate=int(sd.query_devices(device,"input")["default_samplerate"])
        from ears import NoiseFloor
        gate=NoiseFloor()
        pre=deque(maxlen=12);chunks=[];quiet=0
        with sd.InputStream(device=device,channels=1,samplerate=rate,dtype="float32") as stream:
            while not stop.is_set():
                data,over=stream.read(int(.04*rate))
                if not stream.active: raise RuntimeError("Microphone disconnected. Reconnect and retry.")
                if over:raise RuntimeError("Audio input overflow. Check the last phrase before resuming.")
                if not len(data):break
                rms=float(np.sqrt(np.mean(data**2)))
                level(min(1.,rms*15))
                talking=gate.speech(rms) if self.adaptive else rms>.009
                self.noise_floor=gate.threshold if self.adaptive else .009
                quiet=0 if talking else quiet+1
                if chunks or not auto or not quiet:
                    if pre:chunks.extend(pre);pre.clear()
                    chunks.append(data[:,0].copy())
                else:pre.append(data[:,0].copy())
                idle=(not chunks and quiet>=(1500 if continuous else 250))
                endpoint=chunks and quiet>=(22 if continuous else self.endpoint)
                if release.is_set() or len(chunks)>=1000 or (auto and (endpoint or idle)):
                    if stop.is_set():return
                    if chunks:sink(np.concatenate(chunks),rate)
                    if not continuous or release.is_set() or idle:break
                    chunks=[];quiet=0
        level(0.)

def wake(text):
    m=re.match(r"(?i)^\s*(?:(?:hey[,،]?\s+)?nexus|يا\s+نيكسس)(?:[\s،,.:!؟?]+|$)(.*)$",text)
    return m[1].strip() if m else None

def windows_voices():
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    speaker=None
    try:
        speaker=win32com.client.Dispatch("SAPI.SpVoice")
        return [v.GetDescription() for v in speaker.GetVoices() if v.GetAttribute("Language").lower().split(";")[0].endswith("09")]
    finally:
        speaker=None
        pythoncom.CoUninitialize()

def play_english(voice,store,line,token,first):
    text=clean_text(line)
    if not text or re.search("[\u0600-\u06ff]",text) or token.is_set(): return
    name=store.get("voice","Piper · Lessac")
    if name=="Piper · Lessac":
        return voice.play(text,store.get("output"),token,store.get("pace",1.),first)
    import pythoncom,win32com.client
    with voice.output_lock:
        pythoncom.CoInitialize()
        speaker=chosen=None
        try:
            speaker=win32com.client.Dispatch("SAPI.SpVoice")
            chosen=next((v for v in speaker.GetVoices() if v.GetDescription()==name and v.GetAttribute("Language").lower().endswith("09")),None)
            if not chosen:raise RuntimeError("English Windows voice missing")
            speaker.Voice=chosen
            voice.playing.set()
            speaker.Speak(text,17)
            first()
            while not speaker.WaitUntilDone(30):
                if token.is_set():
                    speaker.Speak("",3)
                    break
        finally:
            voice.silent_until=time.monotonic()+.45
            voice.playing.clear()
            chosen=speaker=None
            pythoncom.CoUninitialize()

