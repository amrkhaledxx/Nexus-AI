"""Read-only hardware and software probes. No serials, keys, addresses or recordings."""
import json, sys, os, time, subprocess, shutil, ctypes, platform, winreg, http.client
from pathlib import Path
import psutil
from assets import ROOT,ASSETS,HIDE

def run(cmd, timeout=10):
    try:
        p=subprocess.run(cmd, capture_output=True,timeout=timeout,creationflags=HIDE)
        return (p.stdout or p.stderr).decode("utf-8","replace").strip() or None
    except Exception: return None

def ps(code,timeout=20):
    return run([os.environ["SystemRoot"]+r"\System32\WindowsPowerShell\v1.0\powershell.exe",
                "-NoLogo","-NoProfile","-NonInteractive","-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"+code],timeout)
def registry(key,name):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,key) as k: return winreg.QueryValueEx(k,name)[0]
    except OSError: return None

def installed():
    for path in (shutil.which("ollama.exe"),Path(os.getenv("LOCALAPPDATA",""))/"Programs/Ollama/ollama.exe",
                 Path(os.getenv("ProgramFiles",""))/"Ollama/ollama.exe", ASSETS/"ollama/ollama.exe"):
        if path and Path(path).is_file(): return Path(path)

def api(port):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
    try:
        c.request("GET","/api/version")
        return json.loads(c.getresponse().read(2048)).get("version")
    except Exception: return None
    finally: c.close()

def devices():
    import sounddevice as sd
    hosts=sd.query_hostapis()
    return [dict(id=i,name=d["name"],host=hosts[d["hostapi"]]["name"],inputs=d["max_input_channels"],
                 outputs=d["max_output_channels"],rate=d["default_samplerate"]) for i,d in enumerate(sd.query_devices())]

def live():
    mem=psutil.virtual_memory()
    disk=psutil.disk_usage(str(ROOT))
    batt=psutil.sensors_battery()
    fields=["name","driver_version","memory.total","memory.free","memory.used","utilization.gpu","temperature.gpu"]
    gpu=run(["nvidia-smi","--query-gpu="+",".join(fields),"--format=csv,noheader,nounits"],4)
    out=dict.fromkeys(fields)
    if gpu and "NVIDIA" in gpu: out.update(zip(fields,gpu.splitlines()[0].split(", ")))
    net=psutil.net_io_counters()
    return dict(cpu_percent=psutil.cpu_percent(interval=.12),ram_percent=mem.percent,total_GiB=round(mem.total/2**30,2),
                available_GiB=round(mem.available/2**30,2),gpu=out,disk_free_GiB=round(disk.free/2**30,1),disk_percent=disk.percent,
                battery_percent=batt.percent if batt else None,AC=batt.power_plugged if batt else None,
                link_up=any(v.isup for k,v in psutil.net_if_stats().items() if 'loopback' not in k.lower()),
                received_MB=round(net.bytes_recv/1e6),sent_MB=round(net.bytes_sent/1e6),
                uptime_minutes=int((time.time()-psutil.boot_time())//60))

def preflight():
    machine=registry(r"HARDWARE\DESCRIPTION\System\BIOS","SystemProductName")
    mb=ctypes.c_ulonglong()
    physical=ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(mb))
    smi=run(["nvidia-smi","--version"])
    try: audio=devices()
    except Exception: audio=None
    psutil.cpu_percent()
    found=installed()
    gpu=ps("Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object {$_.Name}")
    py=shutil.which("python.exe")
    return dict(build=platform.version(),model=machine,processor=registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0","ProcessorNameString"),
                physical_GiB=round(mb.value/2**20,2) if physical else None,GPUs=gpu,driver_runtime=smi,
                cuda_toolkit=run(["nvcc","--version"]),python=sys.version,python_PATH=run([py,"--version"]) if py else None,
                py_launcher=run(["py","-0p"]),ollama_path=str(found) if found else None,ollama_API=api(11434),private_API=api(11439),
                interactive=bool(ctypes.windll.user32.GetShellWindow()),audio=audio,**live())
if __name__=="__main__":
    print(json.dumps(preflight(),indent=2,ensure_ascii=False))
