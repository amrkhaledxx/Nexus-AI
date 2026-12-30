"""Local conversation policy. Dictated words are data and never become commands."""
import re
from dataclasses import dataclass
from intent import norm, HARM
from speech import wake

def words(text):
    return norm(text).strip("؟?.,،!…")

STOPS={"stop listening","stop voice mode","turn off voice mode","mic off","stop","اسكت","اقفل المايك","وقف الاستماع","وقف المايك","كفاية"}
STOPS.update({"وقف الكلام","خلاص اسكت","اقفل الميكروفون","اقفل الميك","قفل المايك","وقف الميكروفون","وقف المايكروفون","اسكت يا نيكسس","end conversation","stop talking","turn off the microphone","switch off the mic"})
SLEEP={"go to sleep","sleep nexus","sleep","stand by","استني يا نيكسس","وضع الانتظار","نام يا نيكسس"}

START_NOTE={"type what i say","type","write what i tell you","write down what i say","take a message","اكتب اللي هقوله لك","اكتب الي انا بقوله","اكتب اللي انا هقوله","إملاء","املاء","اكتب لي رسالة","اكتب رسالة","ابدأ الكتابة","ابدا الكتابه","dictation","reply","write a reply","dictate a reply","reply to this chat","start dictation","اكتب","اكتبلي","اكتب لي","رد على الشات","رد علي الشات","رد عليه","رد عليها","اكتب رد","اكتب اللي انا بقوله","اكتب اللي هقولهولك","اكتب الي هقوله","اكتب اللي بقوله","ابدا الكتابة","ابدأ الكتابه","ابدأ إملاء","dictate","take dictation","take a note","write what i say","start typing","ابدأ الاملاء","ابدا الاملاء","ابدا املاء","اكتب اللي هقوله","اكتب اللي هقولو","اكتب ورايا","اكتب كلامي","وضع الاملاء","املا"}
FINISH={"finish dictation","finish dictating","stop typing","done writing","خلصت","خلصت الكتابه","خلاص كده","انهاء الاملاء","اوقف الاملاء","انهي الكتابه","end dictation","stop dictation","review draft","done dictating","انهي الاملاء","وقف الاملاء","خلصت املاء","راجع المسودة","خلصت كتابه","خلصت كتابة"}
DISCARD={"cancel dictation","الغ الاملاء","الغي الاملاء"}
UNDO={"undo last line","undo last phrase","امسح اخر جملة","امسح اخر جمله","تراجع عن اخر جملة"}
BREAKLINE={"new line","سطر جديد","انزل سطر"}
READ={"read it back","read my draft","read back","اقرا المسودة","اقراها"}
SCREEN={"explain my screen","what's on my screen","what is on my screen","can you see my screen","explain this error on my screen","شايف ايه علي الشاشة","اشرحلي الشاشة","اشرحلي اللي علي الشاشة","اشرحلي اللي علي الشاشه","اقرا الشاشة","اشرحلي الخطا اللي علي الشاشة","اشرحلي الخطا اللي علي الشاشه","اشرح الشاشة","explain the error on screen"}

@dataclass(frozen=True)
class Turn:
    kind:str
    text:str=""
    fresh:bool=False

def dictation_turn(text,weak=False):
    n=words(text)
    if weak:return Turn("review",text)
    if n in FINISH or n in STOPS:return Turn("review")
    if n in DISCARD:return Turn("review")
    if n in BREAKLINE:return Turn("line")
    if n in UNDO:return Turn("undo")
    if n in READ:return Turn("read")
    return Turn("append",re.sub(r"^(?:literal|حرفيا) +","",text.strip(),flags=re.I))

START_PHRASES={norm(x) for x in START_NOTE}

def composition(text):
    """Recognize explicit dictation, preserving punctuation and both writing systems."""
    if words(text) in START_PHRASES:return Turn("dictate")
    if re.match(r"^اكتب (?:في )?(?:سيرش|بحث) (?:كروم|جوجل|غوغل|يوتيوب|google|chrome|youtube)\b",words(text)):return None
    if re.search(r"[\r\n]",text):return None
    m=re.fullmatch(r"(?i)(?:(?:can|could|would) you |please |ممكن |لو سمحت )?"
                   r"(?:type(?: this)?|dictate|write this|reply (?:with|saying)|reply to (?:him|her|them|this chat) (?:with|saying)|draft a reply(?: saying)?|"
                   r"اكتب رد|اكتب(?:لي| لي)?(?: كده| كدا)?|رد (?:عليه |عليها |عليهم |على الشات |علي الشات )?(?:و?قول(?:ه|ها|هم)?|و?قوله?ا|بـ?))[:،, ]+(.+)",text.strip())
    if not m:return None
    payload=m[1].strip()
    if re.match(r"^(?:a (?:story|poem)|لي (?:قصة|قصه)|قصة|قصه|كود|برنامج|مقال|موضوع|رسالة عن|رساله عن|شرح)\b",payload,re.I):
        return None
    return Turn("draft",payload)

def compose_in_app(text):
    m=re.fullmatch(r"(?i)(?:please |ممكن |لو سمحت )?(?:open|launch|افتح(?:لي)?) ([^؟?;|&\n]{2,65}?)"
                   r"(?:,? (?:and|then|and then) | و ?| وبعدها )((?:type|write|reply|dictate|start dictation|اكتب|رد|ابدأ الإملاء|ابدا الاملاء)\b.*)",text.strip())
    if not m or re.search(r'(?i)(?:^|\s|و)'+HARM,norm(m[1])):return None
    if not re.fullmatch(r'[\w .+-]+',m[1]) or '--' in m[1]:return None
    part=composition(m[2]) or composition(re.sub("(?i)^write ","type ",m[2]))
    if not part:return None
    return (m[1],part.text if part.kind=="draft" else None)

def quick_reply(text):
    """Exact small talk from a live turn. Gives no instructions or access to tools."""
    n=words(text)
    if n in {"hello","hi","hey","hey there","hello there","hello nexus","hi nexus","هاي","اهلا","اهلا يا نيكسس","هالو","الو","سلام","السلام عليكم"}:
        return "Hi! How's your day going?"
    if n in {"can you hear me","do you hear me","are you there","are you listening","انت سامعني","انت سمعني","سامعني","انت معايا","انت موجود"}:
        return "Yes, I can hear you. Go ahead."
    if n in {"how are you","how are you doing","how's it going","عامل ايه","ازيك","ازيك يا نيكسس","ايه الاخبار","اخبارك ايه"}:
        return "I'm ready to chat. How are you doing?"
    if n in {"lets talk","let's talk","can we talk","عايز اتكلم معاك","تعالي نتكلم","تعالي ندردش"}:
        return "Sure. What's on your mind?"

def spoken_turn(text,weak,standby):
    text=text.strip()
    if not text:return Turn("ignore")
    if words(text) in STOPS:return Turn("stop")
    trigger=wake(text)
    if trigger is not None:
        if weak:return Turn("ignore") if standby else Turn("unclear")
        if not trigger:return Turn("greet",fresh=True)
        return Turn("send",trigger,True)
    if standby:return Turn("ignore")
    if weak:return Turn("unclear",text)
    if words(text) in SLEEP:return Turn("sleep")
    return Turn("send",text)


def natural_open(raw):
    """Small conversational grammar. Never extract from arbitrary prose."""
    n=words(raw)
    if re.search(r"""["“”‘’'«»<>;|&\x60$%\\/\r\n]""",raw):return None
    if re.search(r"\b(?:not|never|dont|how|explain|tell me|write|مش|لا|متفتحش|بلاش|ازاي|ليه|قبل|لو بس)\b",n):
        return None
    m=re.fullmatch(r"(?:(?:hey |hi )?nexus[,، ]+)?(?:(?:can|could|would|will) you (?:please )?|i(?: would like| want) you to |please )"
                   r"(?:open|start|launch|bring up|pull up|switch on) (?:the app )?(.+?)(?: for me)?(?:,? please)?",n)
    if not m:
        m=re.fullmatch(r"(?:(?:لو سمحت|ممكن|عايزك|عاوزك|من فضلك|ياريت) )+(?:تفتح|تشغل)(?:لي| لي)? (?:برنامج |تطبيق )?(.+?)(?: لو سمحت)?",n)
    if not m:return None
    name=m[1].strip()
    return name if name and not re.search(r"(?:\bthen\b|وبعدين|بعدها|[؟?]|--)",name) else None

def nav_action(text):
    n=words(text)
    for op,phrases in {
        "scroll_down":("scroll down","انزل تحت","انزل لتحت"),
        "scroll_up":("scroll up","اطلع فوق","اطلع لفوق"),
        "left":("move mouse left","move the mouse left","حرك الماوس شمال"),
        "right":("move mouse right","move the mouse right","حرك الماوس يمين"),
        "up":("move mouse up","move the mouse up","حرك الماوس فوق"),
        "down":("move mouse down","move the mouse down","حرك الماوس تحت"),
        "center":("center the mouse","center mouse","وسط الماوس")
    }.items():
        if n in phrases:return op
    return None
