"""Opt-in local benchmark. No microphone or speaker. Run with Nexus closed."""
import datetime,threading,time,json,base64,sys
import psutil
from assets import ROOT
from brain import Brain,get
from diagnostics import run
from PySide6.QtGui import QImage,QColor,QPainter
from PySide6.QtCore import QBuffer,QIODevice,QByteArray

def synthetic():
    p=QImage(336,336,QImage.Format_RGB32)
    p.fill(QColor("white"))
    painter=QPainter(p);painter.fillRect(64,64,208,208,QColor("red"));painter.end()
    raw=QByteArray();buf=QBuffer(raw);buf.open(QIODevice.WriteOnly);p.save(buf,"PNG")
    return base64.b64encode(bytes(raw)).decode()

def sample(b,profile,query,image=False):
    stop=threading.Event()
    obs=[];model=[]
    row=dict(query=query,profile=profile)
    start=time.perf_counter()
    def monitor():
        while not stop.is_set():
            try:
                mem=psutil.virtual_memory()
                gpu=run(["nvidia-smi","--query-gpu=memory.used,utilization.gpu","--format=csv,noheader,nounits"],3)
                vram,util=[int(x) for x in gpu.splitlines()[0].split(", ")] if gpu else (0,0)
                obs.append([round((mem.total-mem.available)/2**30,3),vram,util])
                ps=get(b.port,"ps",timeout=1).get("models",[])
                if ps:model.append({k:ps[0].get(k) for k in ("name","size","size_vram","context_length")})
            except Exception:pass
            stop.wait(.28)
    th=threading.Thread(target=monitor,daemon=True);th.start()
    msg={"role":"user","content":query}
    if image:msg["images"]=[synthetic()]
    try:
        out=""
        for text in b.stream([msg],"qwen3.5:4b",profile,stop,image,80):
            out+=text
        row.update(reply=out,**b.stats)
        row["ps_after"]=[{k:m.get(k) for k in ("name","size","size_vram","context_length")} for m in get(b.port,"ps").get("models",[])]
    except Exception as e:
        row["error"]=str(e)
    finally:
        stop.set();th.join(timeout=2)
    row.update(elapsed_s=round(time.perf_counter()-start,3),polls=len(obs),ps_during=model[-1] if model else None)
    if obs:row.update(peak_system_ram_GiB=max(x[0] for x in obs),peak_system_vram_MiB=max(x[1] for x in obs),peak_gpu_percent=max(x[2] for x in obs))
    print(json.dumps(row,ensure_ascii=False),flush=True)
    return row

def main():
    b=Brain()
    result={"timestamp":datetime.datetime.now().isoformat(),"samples":[]}
    path=ROOT/"inference-results.json"
    try:
        for profile in (sys.argv[1:] or ["Balanced","Light","CPU"]):
            t=time.perf_counter()
            b.start(profile=="CPU")
            meta=b.info("qwen3.5:4b")
            result.update(capabilities=meta.get("capabilities"),quantization=meta["details"].get("quantization_level"))
            result[profile+"_start_s"]=round(time.perf_counter()-t,3)
            for q in ["In two sentences, explain why the sky looks blue.","In two sentences, explain why the sky looks blue."]:
                result["samples"].append(sample(b,profile,q))
                path.write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
            if profile=="Balanced":
                result["samples"].append(sample(b,profile,"What color and shape are in the middle? Give just two words.",True))
                result["samples"].append(sample(b,profile,"اشرحلي بالمصري في جملة واحدة يعني إيه متغير في البرمجة."))
            path.write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
            b.close();time.sleep(1.5)
    finally:b.close()
if __name__=="__main__":main()
