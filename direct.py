"""Narrow, local voice commands for user-selected fields. Never consumes model output."""
import base64,re,subprocess,time
from dataclasses import dataclass,replace
from actions import matches
from controls import permits
from intent import norm
from conversation import composition,compose_in_app,words,STOPS
from storage import SECRET
import field

WA_ID="5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"
WA=r"(?:whats ?app|الواتساب|الواتس|واتساب|واتس ?[اآ]ب|واتس)"
CONFIRM=re.compile(r"send it[.!]?",re.I|re.ASCII)
CONFIRM_SEARCH=re.compile(r"(?:confirm search|[أا]كد البحث)[.!]?",re.I)
CANCEL={"cancel","cancel message","cancel sending","stop writing","الغاء","الغي","الغي الرسالة","بلاش","متبعتش","ما تبعتش","don't send","do not send"}
HERE={"write here","type here","insert here","اكتب هنا","اكتب دلوقتي"}
NEW={"new message","رسالة جديدة","رساله جديده"}
@dataclass(frozen=True)
class Request:
    mode:str
    body:str=""
    who:str=""
    launch:bool=False

@dataclass(frozen=True)
class Ticket:
    mode:str
    phase:str
    target:tuple
    identity:str
    who:str
    body:str
    expires:float

def wa_app(apps):
    candidates=[a for a in apps if a.kind=="package" and a.path.casefold()==WA_ID.casefold()]
    return candidates[0] if len(candidates)==1 else None

def request(line,whatsapp=False,external=False):
    """Return a field request, never an executable string."""
    line=line.strip()
    if re.search(r"[\r\n]",line):return
    if re.match(r"^اكتب (?:في )?(?:سيرش|بحث) (?:كروم|جوجل|غوغل|يوتيوب|google|chrome|youtube)\b",words(line)):return
    m=re.fullmatch(r"(?i)(?:type (?:in|into) (?:the )?search(?: (?:box|bar|field))?|اكتب(?:لي)? (?:في|فى) (?:خانة |خانة ال|مربع )?(?:السيرش|البحث|سيرش))(?:[:،, ]+(.+))?",line.rstrip(".!"))
    if m:return Request("search",m[1] or "")
    if whatsapp:
        reply=re.fullmatch(r"(?:قوله|قول له|قولها|قول لها|قله|رد عليه وقوله|رد عليها وقولها|tell (?:him|her|them))[:،, ]+(.+)",line,re.I)
        if reply:return Request("chat",reply[1].strip())
    if whatsapp and not re.search(WA,line,re.I):
        local=re.fullmatch(r"(?i)(?:افتح (?:شات|محادث[هة]) |open (?:the )?chat with )(.+?)(?:(?: و ?(?:اكتب|قول(?:ه|ها))| and (?:type|write|say))[:،, ]+(.+))?",line.rstrip(".!"))
        if local:
            name=local[1].strip()
            if not re.fullmatch(r"[\w .+'’()-]{1,80}",name) or SECRET.search(name):return Request("invalid")
            return Request("chat",local[2] or "",name)
    # Name must be independently confirmed by WhatsApp's accessible composer or title.
    for pattern in (
        r"(?:افتح (?:شات|محادثة|محادثه) |(?:اكتب|ابعت)(?: رسالة| رساله)? ل ?)(.+?) (?:على|علي|في) "+WA+r"(?:[,، ]+(?:و ?)?(?:اكتب|قول(?:ه|ها)?|وقوله|وقولها|رد)[:،, ]+(.+)|[:،, ]+(.+))?",
        r"(?:(?:افتح )?"+WA+r" (?:و ?)?(?:افتح )?(?:شات|محادث[هة]|اكتب ل|رد علي) ?)(.+?)(?: و ?(?:اكتب|قوله|قولها)[:،, ]+(.+))?",
        r"(?:open (?:the )?chat (?:with )?|message |(?:write|message|reply) (?:a message )?to )(.+?) on "+WA+r"(?:[, ]+(?:and )?(?:type|write|say|saying|reply with)[: ,]+(.+))?",
        r"(?:open )?"+WA+r"(?: message)? (?:to |chat with )?(.+?) (?:and )?(?:say|saying|type|write)[: ,]+(.+)"):
        m=re.fullmatch(pattern,line.rstrip(".!"),re.I)
        if not m:continue
        name=m[1].strip()
        if not re.fullmatch(r"[\w .+'’()-]{1,80}",name) or SECRET.search(name):return Request("invalid")
        if words(name) in {"and","here","me","it","this chat","this","واكتب","هنا"}:break
        return Request("chat",next((s.strip() for s in m.groups()[1:] if s),""),name,True)
    m=re.fullmatch(r"(?i)(?:type here|write here|اكتب هنا|اكتب في الشات|اكتب ف الشات|type in (?:the )?chat|reply here)(?:[:،, ]+(.+))?",line)
    if m:return Request("chat" if whatsapp else "here",m[1] or "")
    pair=compose_in_app(line)
    if pair and re.fullmatch(WA,pair[0],re.I):
        return Request("chat",pair[1] or "","",True)
    if whatsapp or external:
        part=composition(line)
        if part and part.kind=="draft":return Request("chat" if whatsapp else "here",part.text)
    return None

def eligible(text):
    return field.compatible(text) and not SECRET.search(norm(text))

def permission(store,mode,send=False):
    if not store.get("mic",True) or not store.get("controls",True) or not store.get("insert",True) or not store.get("direct",True):
        return "Direct writing is off. Check Microphone, Controls, Insert and Direct writing in Settings."
    if mode=="search" and (not store.get("web",False) or not store.get("apps",True)):
        return "Search is off. Enable browser searches and app launches in Settings first."
    if mode=="chat" and not store.get("whatsapp",True):return "WhatsApp voice writing is disabled in Settings."
    if send and not store.get("voice_send",True):return "Voice sending is disabled. Review the message in WhatsApp."
    return ""

def bridge(target,mode,op,who="",identity="",prior="",body="",*,stop,expires,app=None,check=lambda:True):
    if mode not in ("chat","here","search") or op not in ("write","send","probe","open","find"):return ("unsupported","","")
    if op=="send" and (not identity or mode!="chat" or not who or not prior or body):return ("changed","","")
    if any(not eligible(t) for t in (prior,body) if t):return ("unsupported","","")
    if op in ("open","find") and (mode!="chat" or not who or identity or prior or body):return ("unsupported","","")
    def stable():
        current=field.foreground()
        same=target and current and (current==target or op in ("open","find") and current[:2]==target[:2])
        return bool(same and not stop.is_set() and time.monotonic()<expires and check() and
                    (mode!="chat" or (app and matches(target[0],app))))
    if not stable():return ("changed","","")
    payload=b"\n".join(base64.b64encode(s.encode("utf8")) for s in (who,identity,prior,body))+b"\n"
    try:
        with field.helper() as exe:
            if not stable():return ("changed","","")
            with subprocess.Popen([str(exe),*map(str,target),"--direct",mode,op],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW,shell=False) as proc:
                try:
                    for _ in range(120):
                        # Once Invoke may have run, never automatically attempt another send.
                        try:
                            out,_=proc.communicate(payload,timeout=.07)
                            parts=out.decode("ascii","strict").split("|")
                            if len(parts)==1:return (parts[0] or "unsupported","","")
                            if len(parts)==3 and parts[0] in ("written","ready"):
                                code=parts[0]
                                uid,name=[base64.b64decode(p,validate=True).decode("utf8") for p in parts[1:]]
                                if uid and (not who or name.casefold()==who.casefold()):return code,uid,name
                            return ("verify","","")
                        except subprocess.TimeoutExpired:
                            payload=None
                            if not stable():break
                    return ("verify","","")
                finally:
                    if proc.poll() is None:proc.kill();proc.wait()
    except (OSError,ValueError,subprocess.SubprocessError):return ("verify","","")

RESULTS={
    "requested":"WhatsApp Send was invoked. Check the chat for delivery.",
    "nosend":"No unique Send button beside the message. Send manually in WhatsApp.",
    "changed":"The field, text or recipient changed, or the request expired. Check the destination.",
    "notempty":"That box already has text. I left it untouched.",
    "ambiguous":"More than one matching chat. Select the right conversation and dictate again.",
    "recipient":"I couldn't verify that recipient. Select the chat and focus the message box.",
    "unsupported":"Choose a compatible empty text field. Passwords, address bars and command fields are blocked.",
    "verify":"I couldn't verify the result. Check the app before trying again.",
    "missing":"No verified WhatsApp Desktop package found.",
    "blocked":"Open the requested app yourself or enable app launches in Settings.",
    "focus":"Click the intended empty field in the app, then repeat the request.",
    "invalid":"Use a single, short request without sensitive information."
}

def open_chat(name,search,store,app,desktop,stop,voice=False):
    """Navigation only. No text is passed to a composer and no send ticket is created."""
    from chat_intent import valid_name
    if not app:return RESULTS["missing"]
    if not valid_name(name):return RESULTS["invalid"]
    def enabled():
        return (permits(store,app) and permits(store,app,"control") and store.get("whatsapp",True) and store.get("apps",True) and store.get("controls",True)
                and (not voice or store.get("mic",True)) and (not search or (store.get("web",False) and permits(store,app,"write"))))
    if not enabled():return "Check WhatsApp, app launch, controls and search permissions in Settings."
    if stop.is_set():return RESULTS["changed"]
    target=field.foreground()
    if not target or not matches(target[0],app):
        if desktop.open(app,stop) not in ("running","opened","background") or stop.is_set():return RESULTS["focus"]
        for _ in range(25):
            target=field.foreground()
            if target and matches(target[0],app):break
            if stop.wait(.08):return RESULTS["changed"]
        else:return "Bring WhatsApp to the front and try the chat again."
    if not enabled() or stop.is_set():return RESULTS["changed"]
    code,_,_=bridge(target,"chat","find" if search else "open",who=name,stop=stop,app=app,
                    expires=time.monotonic()+15,check=enabled)
    if code=="opened":
        return "WhatsApp chat verified. "+("Say “type here” followed by your message." if voice else "Use Live voice to dictate.")
    if code=="unverified":return "WhatsApp received a chat selection. Check the recipient before continuing."
    if code=="searched":return "The name is in WhatsApp search. Check the results and select the conversation manually."
    if code=="recipient":return "No verified chat match. Check the exact spelling or select the chat in WhatsApp."
    if code=="notempty":return "WhatsApp search already has text. Clear it yourself before searching again."
    if code=="unsupported":return "WhatsApp did not expose a usable chat list or search box. Select the chat manually."
    return RESULTS.get(code,RESULTS["verify"])

def execute(req,target,old,op,store,app,desktop,stop):
    """One use only. No side effects outside a verified app. Returns UI status and a short-lived receipt."""
    mode=req.mode
    def fail(code):return RESULTS.get(code,RESULTS["verify"]),None
    if mode not in ("here","search","chat"):return fail("invalid")
    def allowed():
        return (not permission(store,mode,op=="send") and (mode!="chat" or app is None or
            (permits(store,app,"write") and permits(store,app,"control") and (not req.launch or permits(store,app)))))
    if mode=="chat" and app and not permits(store,app,"write"):return fail("blocked")
    if not allowed():return permission(store,mode,op=="send") or RESULTS["blocked"],None
    if stop.is_set():return fail("changed")
    if (req.body and not eligible(req.body)) or (mode=="search" and len(req.body)>512):return fail("invalid")
    if mode=="chat" and not app:return fail("missing")
    if mode=="chat" and (not permits(store,app,"control") or req.launch and not permits(store,app)):return fail("blocked")
    if old and (time.monotonic()>=old.expires or old.mode!=mode or old.target!=target):return fail("changed")
    if mode=="chat" and (not target or not matches(target[0],app)):
        if old or not req.launch:return fail("changed")
        if not store.get("apps",True):return fail("blocked")
        if desktop.open(app,stop) not in ("running","opened","background") or stop.is_set():return fail("focus")
        target=field.foreground()
        if not target or not matches(target[0],app):return fail("focus")
        if not req.who:
            return ("Select a chat and click the message box. Say “write here” within 45 seconds.",
                    Ticket("chat","select",target,"","",req.body,time.monotonic()+45))
    if not target:return fail("focus")
    if mode=="chat" and req.launch and not req.who and not old:
        return ("Check the chat and focus its message box. Say “write here” within 45 seconds.",
                Ticket("chat","select",target,"","",req.body,time.monotonic()+45))
    if op=="send" and (not old or old.phase!="send" or not old.who):return fail("changed")
    identity=old.identity if old else ""
    prior=old.body if old and old.phase=="send" else ""
    expiry=old.expires if old else time.monotonic()+16
    who=old.who if old else req.who
    if op=="write" and mode=="search" and (not old or old.phase!="search"):return fail("changed")
    code,uid,name=bridge(target,mode,op,who,identity,prior,req.body,stop=stop,app=app,expires=expiry,check=allowed)
    if stop.is_set() or not allowed():return fail("verify")
    if code=="ready" and op=="probe":
        if mode=="search" and req.body:
            return ("Review the search below. Say “confirm search” to fill the box.",
                    Ticket(mode,"search",target,uid,name,req.body,time.monotonic()+30))
        return ("Field ready. Say the text in one phrase, or say “Cancel”.",
                Ticket(mode,"listen",target,uid,name,"",time.monotonic()+45))
    if code=="written" and op=="write":
        if mode=="chat" and name and store.get("voice_send",True):
            return ("Check the recipient and text in WhatsApp. Say “Send it” or “Cancel”.",
                    Ticket(mode,"send",target,uid,name,req.body,time.monotonic()+35))
        if mode=="chat":return "Written in WhatsApp. Voice send unavailable. Review and send manually.",None
        return "Search field filled. Review the results in the app." if mode=="search" else "Text inserted in the selected field.",None
    return fail(code)

def followup(ticket,line):
    """A confirmation must be the whole next utterance, with its own recognition turn."""
    if ticket.phase=="send":
        if CONFIRM.fullmatch(line.strip()):return Request("chat"),"send"
        add=re.fullmatch(r"(?i)(?:add|append|زود|ضيف)[:، ]+(.+)",line.strip())
        if add:return Request("chat",ticket.body+" "+add[1]),"write"
    if ticket.phase=="search" and CONFIRM_SEARCH.fullmatch(line.strip()):return Request("search",ticket.body),"write"
    if ticket.phase=="select" and words(line) in HERE:return Request("chat",ticket.body),"write" if ticket.body else "probe"
    if ticket.phase=="listen" and not CONFIRM.fullmatch(line.strip()) and not CONFIRM_SEARCH.fullmatch(line.strip()):
        body=re.sub(r"^(?:literal|حرفيا) +","",line.strip(),flags=re.I)
        if ticket.mode=="chat" and body==line.strip():
            part=composition(body)
            if part and part.kind=="draft":body=part.text
        return Request(ticket.mode,body),"query" if ticket.mode=="search" else "write"
    return None
