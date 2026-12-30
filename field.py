"""One reviewed insertion. Windows ValuePattern only. No SendInput or clipboard automation."""
import ctypes, os, subprocess, tempfile, unicodedata
from ctypes import wintypes
from contextlib import contextmanager
from pathlib import Path
from storage import SECRET

KEY=0x4E58
PANIC=0x4E59
USER=ctypes.WinDLL("user32",use_last_error=True)
USER.RegisterHotKey.argtypes=(wintypes.HWND,ctypes.c_int,wintypes.UINT,wintypes.UINT)
USER.UnregisterHotKey.argtypes=(wintypes.HWND,ctypes.c_int)
USER.GetForegroundWindow.restype=wintypes.HWND
USER.GetWindowThreadProcessId.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.DWORD))
class GuiInfo(ctypes.Structure):
    _fields_=[("size",wintypes.DWORD),("flags",wintypes.DWORD)]+[(k,wintypes.HWND) for k in
        ("active","focus","capture","menu","move","caret")]+[("rect",wintypes.RECT)]

def register(hwnd):
    return bool(USER.RegisterHotKey(hwnd,KEY,0x4003,ord("I"))) # Ctrl + Alt, NOREPEAT

def unregister(hwnd):USER.UnregisterHotKey(hwnd,KEY)

def panic_shortcut(hwnd,on):
    if not on:
        USER.UnregisterHotKey(hwnd,PANIC)
        return False
    return bool(USER.RegisterHotKey(hwnd,PANIC,0x4003,0x1b))

def panic_message(message):
    m=wintypes.MSG.from_address(int(message))
    return m.message==0x312 and m.wParam==PANIC

def requested(message):
    m=wintypes.MSG.from_address(int(message))
    return m.message==0x312 and m.wParam==KEY

def foreground():
    h=USER.GetForegroundWindow()
    pid=wintypes.DWORD()
    tid=USER.GetWindowThreadProcessId(h,ctypes.byref(pid))
    info=GuiInfo();info.size=ctypes.sizeof(info)
    if not tid or pid.value==os.getpid() or not USER.GetGUIThreadInfo(tid,ctypes.byref(info)):return
    if info.active!=h or not info.focus or info.flags & 30:return
    return h,pid.value,info.focus

def compatible(text):
    return (bool(text.strip()) and len(text)<=4000 and not SECRET.search(text)
        and not any(unicodedata.category(c) in {"Cc","Cf","Zl","Zp","Cs"} for c in text))

@contextmanager
def helper():
    base=Path(os.environ["SystemRoot"])/"Microsoft.NET"/"Framework64"/"v4.0.30319"
    with tempfile.TemporaryDirectory(prefix="nexus-field-",ignore_cleanup_errors=True) as tmp:
        exe=Path(tmp)/"Field.exe"
        refs=["/reference:"+str(base/"WPF"/(name+".dll")) for name in ("WindowsBase","UIAutomationTypes","UIAutomationClient")]
        subprocess.run([str(base/"csc.exe"),"/nologo","/target:exe","/utf8output","/codepage:65001",
            "/out:"+str(exe),*refs,"/reference:System.Windows.Forms.dll",str(Path(__file__).with_name("FocusedField.cs").resolve()),str(Path(__file__).with_name("Direct.cs").resolve())],
            check=True,shell=False,timeout=12,creationflags=subprocess.CREATE_NO_WINDOW,cwd=tmp,capture_output=True)
        yield exe

def transfer(text,target,stop):
    if not target or stop.is_set() or not compatible(text):return "unsupported"
    try:
        with helper() as exe:
            if stop.is_set() or foreground()!=target:return "changed"
            with subprocess.Popen([str(exe),*map(str,target)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,shell=False) as proc:
                data=text.encode("utf-8")
                try:
                    for _ in range(100):
                        if stop.is_set() or foreground()!=target:break
                        try:
                            result,_=proc.communicate(data,timeout=.05)
                            return result.decode("ascii","replace") or "unsupported"
                        except subprocess.TimeoutExpired:data=None
                    return "verify"
                finally:
                    if proc.poll() is None:proc.kill();proc.wait()
    except (OSError,subprocess.SubprocessError):return "unsupported"

def self_test():
    with helper() as exe:
        return subprocess.run([str(exe),"--self-test"],input="Hello مرحبا".encode("utf-8"),capture_output=True,timeout=12,
            creationflags=subprocess.CREATE_NO_WINDOW,check=True).stdout.decode("ascii")

if __name__=="__main__":
    try:print(self_test())
    except subprocess.CalledProcessError as e:print(e.stdout.decode("utf8","replace"));raise
