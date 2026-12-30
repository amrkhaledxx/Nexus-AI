"""Only trusted catalog records enter the Windows action layer."""
import os, time, ctypes, subprocess, re
from ctypes import wintypes
from pathlib import Path
import win32gui as gui, win32con as wc, win32process, psutil
from catalog import App,allowed
from assets import HIDE

K=ctypes.WinDLL("kernel32")
K.OpenProcess.restype=wintypes.HANDLE
def package_id(pid):
    handle=K.OpenProcess(0x1000,False,pid)
    if not handle: return ""
    try:
        n=wintypes.DWORD(1024)
        buf=ctypes.create_unicode_buffer(1024)
        if not K.GetApplicationUserModelId(wintypes.HANDLE(handle),ctypes.byref(n),buf): return buf.value
    finally: K.CloseHandle(wintypes.HANDLE(handle))
    return ""

def window_pid(h): return win32process.GetWindowThreadProcessId(h)[1]
def frame_id(h):
    import pythoncom
    from win32com.propsys import propsys,pscon
    pythoncom.CoInitialize()
    props=None
    try:
        props=propsys.SHGetPropertyStoreForWindow(h,propsys.IID_IPropertyStore)
        return props.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or ""
    finally:
        props=None
        pythoncom.CoUninitialize()

def matches(h,app):
    try:
        if not gui.IsWindow(h) or not gui.IsWindowVisible(h): return False
        pid=window_pid(h)
        if app.kind=="folder_browser" and gui.GetClassName(h) not in ("CabinetWClass","ExploreWClass"):return False
        if app.kind=="package":
            cls=gui.GetClassName(h)
            # The CoreWindow can detach or outlive its top-level host.
            if cls=="Windows.UI.Core.CoreWindow":return False
            if cls=="ApplicationFrameWindow":return frame_id(h).casefold()==app.path.casefold()
            return package_id(pid).casefold()==app.path.casefold()
        return os.path.normcase(psutil.Process(pid).exe())==os.path.normcase(app.path)
    except Exception: return False
def find_window(app):
    result=[]
    def visit(h,_):
        if not result and gui.GetWindowTextLength(h) and matches(h,app):
            result.append(h)
    gui.EnumWindows(visit,None)
    return result[0] if result else 0
def activate(h):
    if gui.IsIconic(h): gui.ShowWindow(h,wc.SW_RESTORE)
    try: gui.SetForegroundWindow(h)
    except Exception: pass
    return gui.GetForegroundWindow()==h

MEDIA={"louder":0xaf,"quieter":0xae,"mute":0xad,"play":0xb3,"next":0xb0,"previous":0xb1}
def media(key):
    vk=MEDIA[key]
    ctypes.windll.user32.keybd_event(vk,0,0,0)
    ctypes.windll.user32.keybd_event(vk,0,2,0)

class Desktop:
    def __init__(self):
        self.last=None
    def open(self,app,stop):
        assert isinstance(app,App)
        if stop.is_set(): return "cancelled"
        if not app.exists(): return "missing"
        h=find_window(app)
        if h:
            focus=activate(h)
            self.last=(app,h,window_pid(h))
            return "running" if focus else "background"
        if stop.is_set(): return "cancelled"
        try:
            if app.kind=="package" and re.fullmatch(r"[\w.-]+_[\w]+![\w.-]+",app.path):
                subprocess.Popen([os.environ["SystemRoot"]+r"\explorer.exe",r"shell:AppsFolder"+"\\"+app.path])
            elif app.kind=="folder_browser" and app.exists():
                subprocess.Popen([app.path])
            elif allowed(app.path):
                subprocess.Popen([app.path],cwd=str(Path(app.path).parent),creationflags=HIDE)
            else: return "blocked"
        except OSError: return "blocked"
        for i in range(48):
            if stop.wait(.13): return "cancelled"
            h=find_window(app)
            if h:
                self.last=(app,h,window_pid(h))
                activate(h)
                return "opened"
        return "unverified"
    def navigate(self,op,stop):
        # Do not click, drag, issue shortcuts or scroll an unrelated background app.
        if not self.last:return "stale"
        app,h,pid=self.last
        if gui.GetForegroundWindow()!=h or not matches(h,app) or window_pid(h)!=pid:return "stale"
        user=ctypes.windll.user32
        if any(user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,16,17,18,91,92)):return "blocked"
        x,y=gui.GetCursorPos()
        l,t,r,b=gui.GetWindowRect(h)
        if stop.is_set():return "cancelled"
        if op in ("scroll_up","scroll_down"):
            hit=gui.WindowFromPoint((x,y))
            if not hit or gui.GetAncestor(hit,2)!=h or gui.GetForegroundWindow()!=h:return "stale"
            user.mouse_event(0x0800,0,0,120 if op=="scroll_up" else -120,0)
            return "done"
        offsets={"left":(-100,0),"right":(100,0),"up":(0,-100),"down":(0,100)}
        if op=="center":nx,ny=(l+r)//2,(t+b)//2
        elif op in offsets:
            dx,dy=offsets[op];nx,ny=x+dx,y+dy
        else:return "blocked"
        if not (l<=nx<r and t<=ny<b) or gui.GetForegroundWindow()!=h:return "stale"
        return "done" if user.SetCursorPos(nx,ny) else "unverified"
    def control(self,op,selected=None):
        if selected:
            h=find_window(selected)
            if not h: return "stale"
            target=(selected,h,window_pid(h))
        else: target=self.last
        if not target: return "stale"
        app,h,pid=target
        if not matches(h,app) or pid!=window_pid(h): return "stale"
        if op=="close":
            gui.PostMessage(h,wc.WM_CLOSE,0,0)
            self.last=None
            return "close_requested"
        if op=="focus": return "running" if activate(h) else "background"
        flag={"min":wc.SW_MINIMIZE,"max":wc.SW_MAXIMIZE,"restore":wc.SW_RESTORE}[op]
        ctypes.windll.user32.ShowWindowAsync(h,flag)
        for step in range(40):
            time.sleep(.05)
            if not matches(h,app): return "stale"
            if step==12:
                command={"min":wc.SC_MINIMIZE,"max":wc.SC_MAXIMIZE,"restore":wc.SC_RESTORE}[op]
                gui.PostMessage(h,wc.WM_SYSCOMMAND,command,0)
            state=gui.GetWindowPlacement(h)[1]
            if ((op=="min" and (gui.IsIconic(h) or state in (2,6,7))) or
                (op=="max" and state==3) or (op=="restore" and not gui.IsIconic(h) and state in (1,3))):
                self.last=target
                return "done"
        return "unverified"
