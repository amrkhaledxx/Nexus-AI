"""Streaming local chat with a single in-flight request and no tool channel."""
import http.client, os, json, time, subprocess, threading, socket, base64
from pathlib import Path
import psutil,uuid
from assets import ASSETS,HIDE
from diagnostics import api,installed
TAGS=("qwen3.5:4b","qwen3.5:2b","qwen3:4b")

def request(port,path,payload=None,stop=None,timeout=120):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)
    done=threading.Event()
    def watch():
        while not done.wait(.08):
            if stop.is_set():
                try: conn.sock.shutdown(socket.SHUT_RDWR)
                except Exception: pass
                return
    try:
        if stop and stop.is_set(): raise InterruptedError()
        if stop: threading.Thread(target=watch,daemon=True).start()
        conn.request("POST" if payload is not None else "GET","/api/"+path,
                     json.dumps(payload).encode() if payload is not None else None,{"Content-Type":"application/json"})
        resp=conn.getresponse()
        if resp.status!=200: raise RuntimeError(resp.read(1024).decode("utf8","replace"))
        while True:
            if stop and stop.is_set(): raise InterruptedError()
            raw=resp.readline(8*1024*1024)
            if not raw: break
            data=json.loads(raw)
            if "error" in data: raise RuntimeError(data["error"])
            yield data
    finally:
        done.set()
        conn.close()
def get(port,path,payload=None,timeout=15): return next(request(port,path,payload,timeout=timeout))

class Brain:
    def __init__(self):
        self.service=None
        self.job=None
        self.lock=threading.Lock()
        self.port=11439
        self.tag=None
        self.cpu=False
        self.stats={}
        self.low_memory=False
    def budget(self,report,enabled=True):
        free=report.get("available_GiB",10)
        try:gpu=float(report["gpu"]["memory.free"])
        except (KeyError,TypeError,ValueError):gpu=None
        # Hysteresis avoids repeatedly loading a different context size.
        self.low_memory=bool(enabled and (free<(3.5 if self.low_memory else 2.5) or
            (gpu is not None and gpu<(2000 if self.low_memory else 950))))
    def start(self,cpu=False,prefer_shared=True):
        local=ASSETS/"ollama/ollama.exe"
        if self.service is not None and self.service.poll() is None and self.cpu==cpu: return
        self.close()
        self.cpu=cpu
        if prefer_shared and not cpu and api(11434):
            self.port=11434
            return
        exe=local if local.exists() else installed()
        if not exe: raise RuntimeError("Ollama missing. Open Setup to install locally.")
        self.port=11439
        if api(self.port): raise RuntimeError("Private port 11439 in use. Close other Nexus sessions.")
        env=dict(os.environ,OLLAMA_HOST="127.0.0.1:11439",OLLAMA_NO_CLOUD="1",
                 OLLAMA_NUM_PARALLEL="1",OLLAMA_MAX_LOADED_MODELS="1")
        if exe==local: env["OLLAMA_MODELS"]=str(ASSETS/"models")
        if cpu: env.update(CUDA_VISIBLE_DEVICES="-1",GGML_VK_VISIBLE_DEVICES="-1",ROCR_VISIBLE_DEVICES="-1")
        import win32job,win32api,win32con
        self.job=win32job.CreateJobObject(None,"Nexus-"+uuid.uuid4().hex)
        info=win32job.QueryInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation)
        info["BasicLimitInformation"]["LimitFlags"]|=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation,info)
        self.service=subprocess.Popen([str(exe),"serve"],env=env,creationflags=HIDE,
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
        h=win32api.OpenProcess(0x101,False,self.service.pid)
        try: win32job.AssignProcessToJobObject(self.job,h)
        finally: h.Close()
        for _ in range(100):
            if self.service.poll() is not None: break
            if api(self.port): return
            time.sleep(.12)
        self.close()
        raise RuntimeError("Local Ollama failed to start. Check port 11439 and Setup.")
    def close(self):
        if self.job:
            self.job.Close()
            self.job=None
        if self.service:
            try: self.service.wait(timeout=1)
            except subprocess.TimeoutExpired: self.service.terminate()
        self.service=None
        self.tag=None
    def models(self):
        return [m["name"] for m in get(self.port,"tags").get("models",[]) if not m.get("remote_host") and m.get("name") in TAGS]
    def info(self,tag):
        if tag not in TAGS or tag not in self.models(): raise RuntimeError("Model missing. Open Setup.")
        meta=get(self.port,"show",{"model":tag})
        if meta.get("remote_model") or meta.get("remote_host"): raise RuntimeError("Cloud models disabled")
        return meta
    def pull(self,tag,log,stop):
        if tag not in TAGS: raise ValueError()
        with self.lock:
            self.start()
            if tag in self.models():
                log("Cached "+tag)
                return
            for d in request(self.port,"pull",{"model":tag,"stream":True},stop,600):
                log("%s  %.1f / %.1f MB"%(d.get("status",""),d.get("completed",0)/1e6,d.get("total",0)/1e6))
    def warm_voice(self,tag,stop):
        # Empty-prompt preload. No personal data or simulated conversation is sent.
        if not self.lock.acquire(False):return
        try:
            if stop.is_set() or self.low_memory:return
            self.start()
            if stop.is_set():return
            if tag not in self.models() and self.port==11434 and (ASSETS/"models").exists():
                self.start(False,False)
            if stop.is_set():return
            self.info(tag)
            if stop.is_set():return
            body=dict(model=tag,stream=False,keep_alive="4m",options={"num_ctx":4096,"num_thread":6})
            for event in request(self.port,"generate",body,stop,240):
                if event.get("done") and not stop.is_set():self.tag=tag
        finally:self.lock.release()

    def prepare(self,tag,profile,stop):
        """Warm the selected local model via one fixed, non-personal prompt."""
        query=[{"role":"user","content":"Answer OK."}]
        return bool("".join(self.stream(query,tag,profile,stop,False,4)).strip()) and not stop.is_set()
    def stream(self,messages,tag,profile,stop,image=False,limit=400):
        with self.lock:
            if stop.is_set(): return
            start=time.perf_counter()
            if profile=="Balanced" and self.low_memory:profile="Light"
            self.start(profile=="CPU")
            if tag not in self.models() and self.port==11434 and (ASSETS/"models").exists():
                self.start(profile=="CPU",False)
            meta=self.info(tag)
            if image and "vision" not in meta.get("capabilities",[]): raise RuntimeError("Vision unavailable for selected model.")
            if self.tag and self.tag!=tag and self.service: get(self.port,"generate",{"model":self.tag,"keep_alive":0})
            self.tag=tag
            self.stats={"profile":profile,"tag":tag,"port":self.port}
            for attempt in range(2):
                light=profile=="Light" or attempt==1
                opts={"num_ctx":2048 if light else 4096,"temperature":.4,"num_predict":limit,"num_thread":6}
                if profile=="CPU": opts["num_gpu"]=0
                body=dict(model=tag,messages=messages,stream=True,think=False,options=opts,keep_alive="20s" if light else "4m")
                sent=False
                try:
                    for d in request(self.port,"chat",body,stop,240):
                        text=d.get("message",{}).get("content","")
                        if text and not stop.is_set():
                            if not sent: self.stats["first_token_s"]=round(time.perf_counter()-start,3)
                            sent=True
                            yield text
                        if d.get("done"):
                            self.stats.update(total_s=round(time.perf_counter()-start,3),tokens=d.get("eval_count"),
                                   tokens_s=round(d.get("eval_count",0)*1e9/(d.get("eval_duration") or 1),2),context=opts["num_ctx"])
                    if not sent and not stop.is_set(): raise RuntimeError("Empty response from local model")
                    return
                except Exception as exc:
                    if stop.is_set(): return
                    if sent or attempt or not any(s in str(exc).lower() for s in ("memory","alloc","oom","cuda")): raise
                    if self.service: get(self.port,"generate",{"model":tag,"keep_alive":0})
                    messages=messages[:1]+messages[-1:]
                    self.stats["light_retry"]=True
