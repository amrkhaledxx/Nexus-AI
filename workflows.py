"""Reviewed, bounded plans composed only from exact catalog entries and safe actions."""
import datetime,time,re
from dataclasses import dataclass
from pathlib import Path
from intent import norm,parse,split_targets
from localfiles import target
from controls import permits,layout_pair,position,unique_window,brightness_intent,brightness
from actions import media
from music import spotify_reply,spotify_request

MODES={
    "Gaming":("gaming mode","gaming routine","start gaming","وضع الالعاب","وضع الجيمنج","شغل وضع الجيمينج","وضع الجيمينج"),
    "Study":("study mode","study routine","start studying","ابدا المذاكرة","ابدا المذاكره","وضع المذاكرة","وضع المذاكره"),
    "Programming":("programming mode","programming routine","coding mode","وضع البرمجة","ابدا البرمجة","ابدا البرمجه"),
    "Good Morning":("good morning","good morning mode","good morning routine","صباح الخير","وضع الصباح")
}
DEFAULTS={"Study":("Notepad",),"Programming":("Visual Studio Code",),"Gaming":(),"Good Morning":()}
@dataclass(frozen=True)
class Step:
    kind:str
    label:str
    args:tuple=()
@dataclass(frozen=True)
class Review:
    label:str
    name:str="1"

def mode_name(n):
    return next((m for m,words in MODES.items() if n in words),None)

def valid_app(e,app,control=False):
    return (any(a.key==app.key for a in e.apps) and
         e.store.get("controls" if control else "apps",True) and permits(e.store,app,"control" if control else "open"))

def exact_step(e,line):
    kind,parts=parse(line)
    if kind=="blocked":return []
    pair=layout_pair(line)
    if pair:
        apps=[e.match(q).hit for q in pair]
        if not all(apps) or apps[0].key==apps[1].key:return []
        return [Step("split","Split • "+apps[0].name+" / "+apps[1].name,tuple(apps))]
    if kind=="open":
        app=e.match(parts[0]).hit
        apps=[app] if app else [e.match(q).hit for q in split_targets(parts[0])]
        if apps and all(apps):return [Step("app","Open • "+a.name,(a,)) for a in apps]
    if kind in {"min","restore","max","focus"} and parts:
        app=e.match(parts[0]).hit
        if app:return [Step("window",kind.title()+" • "+app.name,(kind,app))]
    n=norm(line)
    if n in {"system status","حالة الجهاز","system stats","استهلاك الجهاز"}:return [Step("stats","System monitor")]
    player=spotify_request(line)
    if player:return [Step("spotify","Spotify • "+player,(player,))]
    if kind=="media" and parts[0] in {"louder","quieter","mute"}:return [Step("volume","Volume • "+parts[0],(parts[0],))]
    level=brightness_intent(line)
    if level and (level in ("+10","-10") or 10<=int(level)<=100):return [Step("brightness","Brightness • "+level,(level,))]
    m=re.fullmatch(r"(?:start a timer for|timer|مؤقت|اعمل مؤقت)(?: لمدة)? (\d{1,3}) (?:minutes?|دقايق|دقيقة|دقائق)",n)
    if m and 1<=int(m[1])<=180:return [Step("timer","Focus • "+m[1]+" min",(int(m[1]),))]
    return []

def sequence(e,raw):
    if re.search(r"[\r\n;'\"«»|&<>\\$?؟]",raw):return
    chunks=re.split(r"[,،]?\s+(?:and then|then|وبعدين|بعد كده|وبعدها|ثم)\s+|[,،]?\s+(?:and |و ?)(?=open |launch |start a timer |افتح|اعمل مؤقت|شغل |وطي |زود |حط )",raw.strip(),flags=re.I)
    if len(chunks)<2:return
    if len(chunks)>6:return []
    steps=[]
    for text in chunks:
        choices=exact_step(e,text)
        if not choices:return []
        steps+=choices
    return steps if len(steps)<=8 else []

def configured(e,key):
    return e.store.all("routines").get(key,[a.key for name in DEFAULTS[key] if (a:=e.match(name).hit)])

def template(e,key):
    steps=[]
    if key=="Good Morning":steps.append(Step("brief","Local time, date, reminders and tasks"))
    if key=="Gaming":steps.append(Step("stats","System monitor and quiet notifications"))
    for item in configured(e,key):
        app=next((a for a in e.apps if a.key==item),None)
        if app:steps.append(Step("app","Open • "+app.name,(app,)))
        elif item in e.store.all("roots") and Path(item).is_dir():
            steps.append(Step("folder","Folder • "+item,(target(item,item),)))
        else:return []
    if key=="Study":
        minutes=max(1,min(180,int(e.store.get("focus_minutes",25))))
        steps.append(Step("timer",f"Study timer • {minutes} min",(minutes,)))
    if key=="Programming":steps.append(Step("program","Enable code review shortcut"))
    return steps

def briefing(store):
    data=[datetime.datetime.now().strftime("%A, %d %B • %H:%M")]
    if not store.get("private"):
        data.extend(datetime.datetime.fromtimestamp(float(k)).strftime("%a %H:%M")+"  "+str(v)
            for k,v in sorted(store.all("reminders").items()) if float(k)>time.time())
        data.extend("• "+v for v in list(store.all("tasks").values())[:8])
    return "\n".join(data[:16])

def one(e,s,token,emit):
    store=e.store;k=s.kind
    if token.is_set():return "Cancelled"
    if k=="app":
        if valid_app(e,s.args[0]):return e.opened(s.args[0],token)
    elif k=="folder":return e.local_open(s.args[0],token)
    elif k=="timer":emit("FocusTimer",s.args[0]);return "Started"
    elif k=="brief":return briefing(store)
    elif k=="stats":return e.extra("system status","system status",token,emit,False)
    elif k=="program":return "Choose Review code to inspect a source file."
    elif not store.get("controls",True):return "Controls disabled"
    elif k=="window":
        op,app=s.args
        if valid_app(e,app,True) and unique_window(app):return e.desktop.control(op,app)
    elif k=="split" and all(valid_app(e,a,True) for a in s.args):
        return "Arranged" if position([unique_window(a) for a in s.args],token) else "Check the selected windows"
    elif k=="spotify" and store.get("spotify",True):
        if not any(a.name.lower()=="spotify" and not permits(store,a,"control") for a in e.apps):
            return spotify_reply(s.args[0],token,e.tr)
    elif k=="volume":media(s.args[0]);return "Requested"
    elif k=="brightness" and store.get("brightness",True):
        value=brightness(s.args[0],token)
        return str(value)+"%" if value else "Display unavailable"
    return "Missing, ambiguous or disabled"

def plan(e,raw,stop,emit,weak):
    n=norm(raw)
    date=re.fullmatch(r"(?:appointment|meeting|ميعاد|موعد) (\d{4}-\d\d-\d\d \d\d:\d\d) (.{1,120})",raw.strip(),re.I)
    if date:
        e.sensitive=True
        try:when=datetime.datetime.strptime(date[1],"%Y-%m-%d %H:%M").timestamp()
        except ValueError:return "Invalid local date or time."
        if weak or when<=time.time() or e.store.get("private"):return "Check the date, privacy setting and transcript."
        def save(_,token,emit):
            if token.is_set() or e.store.get("private") or when<=time.time():return "Appointment cancelled."
            key=str(when)
            if key in e.store.all("reminders"):return "A reminder is already set for that time."
            return "Local reminder saved." if e.store.put("reminders",key,date[2]) else "Sensitive text blocked."
        return e.choose([Review("Save local appointment • "+date[1]+" • "+date[2])],save)
    if n in {"end mode","leave mode","stop focus","cancel timer","الغاء المؤقت","انهي الوضع","اقفل وضع الالعاب","انهي المذاكرة"}:
        if not weak:emit("Mode","")
        return "Mode and focus timer stopped." if not weak else "Please type the request."
    key=mode_name(n)
    if key=="Good Morning":e.sensitive=True
    steps=template(e,key) if key else sequence(e,raw)
    if steps is None:return
    e.sensitive=True
    if len(steps)>10 or not steps or weak:return e.tr("راجع الأسماء والخطوات. مفيش حاجة اتنفذت.","Check the app names and steps. Nothing ran.")
    title=key or "Task sequence"
    label=title+"\n"+"\n".join(f"    {i}. {s.label}" for i,s in enumerate(steps,1))
    expires=time.monotonic()+90
    def go(_,token,emit):
        if token.is_set() or time.monotonic()>expires:return "Plan expired. Request a fresh review."
        if key:emit("Mode",key)
        results=[]
        for i,s in enumerate(steps,1):
            if token.is_set():break
            emit("Progress",f"{title}   ·   {i}/{len(steps)}   ·   {s.label}")
            try:message=one(e,s,token,emit)
            except Exception:message="Could not verify step"
            results.append(s.label+"  →  "+message)
            if i<len(steps) and token.wait(.35):break
        return "\n".join(results)
    return e.choose([Review(label)],go)
