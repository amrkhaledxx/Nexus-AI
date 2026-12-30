"""Validated Windows controls. No command strings, simulated shortcuts or model permissions."""
import re,ctypes,time
from pathlib import Path
from intent import norm
from actions import matches,window_pid
import win32api,win32gui as gui,win32con as wc

def permits(store,app,verb="open"):
    return store.get("app."+app.key+"."+verb,True)

def unique_window(app):
    windows=[]
    def visit(h,_):
        if gui.GetWindowTextLength(h) and not gui.GetWindow(h,wc.GW_OWNER) and matches(h,app):
            windows.append(h)
    gui.EnumWindows(visit,None)
    if len(windows)!=1:return None
    h=windows[0]
    return app,h,window_pid(h)

def layout_pair(raw):
    n=norm(raw)
    if re.search(r"[\r\n?؟;|<>]",raw):return
    for pattern in (r"(?:put|snap|place) (.+?) (?:on (?:the )?)?left and (.+?) (?:on (?:the )?)?right",
                    r"(?:split|tile) (.+?) and (.+)",
                    r"(?:حط|خلي) (.+?) (?:علي |ع)?(?:ال)?شمال و ?(.+?) (?:علي |ع)?(?:ال)?يمين",
                    r"(?:قسم الشاشة بين|اقسم الشاشه بين) (.+?) و ?(.+)"):
        m=re.fullmatch(pattern,n)
        if m:return m.groups()
    m=re.fullmatch(r"(?:حط|خلي) (.+?) (?:علي |ع)?(?:ال)?يمين و ?(.+?) (?:علي |ع)?(?:ال)?شمال",n)
    if m:return m[2],m[1]

def position(targets,stop):
    if not targets or len(targets)>2 or any(not t for t in targets):return False
    if len({h for a,h,p in targets})!=len(targets):return False
    try:
        h=targets[0][1]
        monitor=win32api.MonitorFromWindow(h,2)
        l,t,r,b=win32api.GetMonitorInfo(monitor)["Work"]
        positions=[(l,t,(r-l)//2,b-t),(l+(r-l)//2,t,(r-l+1)//2,b-t)]
        for (app,h,pid),rect in zip(targets,positions):
            if stop.is_set() or not matches(h,app) or window_pid(h)!=pid:return False
            if gui.IsIconic(h) or gui.GetWindowPlacement(h)[1]==wc.SW_SHOWMAXIMIZED:
                gui.ShowWindow(h,wc.SW_RESTORE)
            if stop.is_set() or not matches(h,app) or window_pid(h)!=pid:return False
            gui.SetWindowPos(h,0,*rect,wc.SWP_NOZORDER|wc.SWP_NOACTIVATE)
        if stop.wait(.16):return False
        for (app,h,pid),(x,y,w,ht) in zip(targets,positions):
            if not matches(h,app) or window_pid(h)!=pid:return False
            if any(abs(a-b)>18 for a,b in zip(gui.GetWindowRect(h),(x,y,x+w,y+ht))):return False
        return True
    except Exception:return False

def brightness_intent(raw):
    n=norm(raw)
    if n in {"brightness up","raise brightness","increase brightness","علي السطوع","زود السطوع","زود سطوع الشاشة"}:return "+10"
    if n in {"brightness down","lower brightness","decrease brightness","قلل السطوع","وطي السطوع","قلل سطوع الشاشة"}:return "-10"
    m=re.fullmatch(r"(?:(?:set )?brightness(?: to)?|(?:خلي |ظبط )?(?:سطوع الشاشة|السطوع)(?: علي)?) (\d{1,3})\s*(?:%|٪|percent|في المية)?",n)
    if m:return str(int(m[1]))

def brightness(value,stop):
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    try:
        svc=win32com.client.GetObject(r"winmgmts:\\.\root\wmi")
        screens=list(svc.ExecQuery("SELECT * FROM WmiMonitorBrightness WHERE Active=True"))
        if len(screens)!=1:return None
        current=int(screens[0].CurrentBrightness)
        new=current+int(value) if value in ("+10","-10") else int(value)
        new=min(100,max(10,new))
        methods=[m for m in svc.ExecQuery("SELECT * FROM WmiMonitorBrightnessMethods WHERE Active=True")
                 if m.InstanceName==screens[0].InstanceName]
        if len(methods)!=1 or stop.is_set():return None
        call=methods[0].Methods_("WmiSetBrightness").InParameters.SpawnInstance_()
        call.Properties_("Timeout").Value=0;call.Properties_("Brightness").Value=new
        methods[0].ExecMethod_("WmiSetBrightness",call)
        if stop.wait(.25):return None
        actual=list(svc.ExecQuery("SELECT * FROM WmiMonitorBrightness WHERE Active=True"))
        return new if len(actual)==1 and int(actual[0].CurrentBrightness)==new else None
    except Exception:return None
    finally:pythoncom.CoUninitialize()

def control_command(engine,raw,stop,weak):
    n=norm(raw);t=engine.tr
    pair=layout_pair(raw);value=brightness_intent(raw)
    tab=n in ("new tab","open a new tab","open new tab","افتح تاب جديد","افتح تاب جديدة","افتح علامة تبويب جديدة")
    song=re.fullmatch(r"(?:play (.+?) on spotify|شغل (?:اغنية |اغنيه )?(.+?) (?:علي|من) (?:سبوتيفاي|spotify))",n)
    if not (pair or value or tab or song):return
    if weak or stop.is_set():return t("أكد طلبك كتابة.","Please type a clear request.")
    if tab:return engine.web("https://www.google.com/",False,t("افتح صفحة جوجل؟","Open a Google page in your browser?"))
    if not engine.store.get("controls",True):return t("التحكم مقفول.","Controls disabled.")
    if song:
        if not engine.store.get("spotify",True):return t("تحكم سبوتيفاي مقفول.","Spotify controls disabled.")
        from music import play_title
        return play_title(engine,song[1] or song[2],stop)
    if pair:
        apps=[engine.match(x).hit for x in pair]
        if not all(apps) or apps[0].key==apps[1].key or not all(permits(engine.store,a,"control") for a in apps):
            return t("حدد برنامجين مختلفين مسموح بيهم.","Choose two distinct, permitted apps.")
        wins=[unique_window(a) for a in apps]
        if not all(wins):return t("لازم نافذة واحدة مفتوحة لكل برنامج.","Open exactly one window per app first.")
        ok=position(wins,stop)
        return t("قسمت الشاشة.","Arranged both windows.") if ok else t("راجع وضع النوافذ.","Check the window positions.")
    if not engine.store.get("brightness",True):return t("السطوع مقفول.","Brightness controls disabled.")
    if value not in ("-10","+10") and not 10<=int(value)<=100:return t("اختار من ١٠ لـ ١٠٠.","Choose 10–100 percent.")
    level=brightness(value,stop)
    return t("السطوع ","Brightness ")+str(level)+"%" if level else t("مش قادر أأكد تغيير السطوع.","Display did not confirm brightness.")

def can_type(store,apps,target):
    prefs=store.all("prefs")
    return not any(matches(target[0],a) for a in apps if prefs.get("app."+a.key+".write",True) is False)
