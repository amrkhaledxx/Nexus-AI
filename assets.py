import os, json, hashlib, subprocess, time, threading, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / ".assets"
FILES = json.loads((ROOT/"assets.json").read_text())
ZIP = dict(url="https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-windows-amd64.zip",
           size=1808745969,sha="200af8fb0c11526e1f35fff6302edd18908e571da77d30a228eeed49a73b0ec1")
HIDE = subprocess.CREATE_NO_WINDOW

def valid(path, spec):
    if not path.is_file() or path.stat().st_size != spec["size"]:
        return False
    with path.open("rb") as f:
        if spec["sha"]:
            return hashlib.file_digest(f,"sha256").hexdigest()==spec["sha"]
        return hashlib.sha1(b"blob %d\0"%spec["size"]+f.read()).hexdigest()==spec["git"]

def fetch(key,spec,log=print,stop=None):
    dst = ASSETS / key
    dst.parent.mkdir(exist_ok=True, parents=True)
    part=dst.with_suffix(dst.suffix+".part")
    if valid(dst,spec):
        log("Cached "+key)
        return dst
    if part.exists() and part.stat().st_size>=spec["size"] and not valid(part,spec):
        part.unlink()
    if not valid(part,spec):
        cmd=[str(Path(os.environ['SystemRoot'])/'System32/curl.exe'),'-fLsS','--proto','=https','--retry','4','--connect-timeout','25','--speed-limit','200','--speed-time','60','-C','-','-o',str(part),spec["url"]]
        with subprocess.Popen(cmd,creationflags=HIDE) as p:
            while p.poll() is None:
                if stop and stop.is_set():
                    p.terminate()
                    raise InterruptedError()
                log("%s  %.1f / %.1f MB"%(key,(part.stat().st_size if part.exists() else 0)/1e6,spec["size"]/1e6))
                time.sleep(.6)
        if p.returncode: raise RuntimeError(f"{key} · curl {p.returncode}")
    if not valid(part,spec): raise ValueError("Check failed: "+key)
    part.replace(dst)
    return dst

def runtime(log,stop):
    path=fetch("runtime.zip",ZIP,log,stop)
    with zipfile.ZipFile(path) as z:
        for item in sorted(z.infolist(),key=lambda i:i.filename=="ollama.exe"):
            if stop.is_set(): raise InterruptedError()
            log(item.filename)
            z.extract(item,ASSETS/"ollama")
    path.unlink()

if __name__=="__main__":
    for key,spec in FILES.items():
        try: fetch(key,spec,lambda x:print(x,flush=True))
        except Exception as e: print(e,flush=True)
