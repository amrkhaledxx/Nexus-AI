"""Recognize an isolated request to open a chat, keeping the original spelling of the name."""
import re
from dataclasses import dataclass
from intent import norm
from storage import SECRET

@dataclass(frozen=True)
class ChatName:
    name:str
    approximate:bool=False
    specified:bool=False
    retry:bool=False

# These variants are hints for a review screen, never permission to act.
OPEN={"open","افتح","افتحلي"}
HEARD_OPEN={"اوبين","اوبن","اوبان","اوبون","اوبينلي","اوبني","اوبانلي","اوبنلي"}
CHAT={"chat","الشات","شات","محادثة","محادثه","المحادثة","المحادثه","تشات"}
HEARD_CHAT={"شاد","الشاد","تشاد","شاتس","تشاتس","شت","شيت","chatt","chad","shat","shad"}
WA=r"(?:whats ?app|الواتساب|الواتس|واتساب|واتس ?اب|واتس)"
PROHIBITED=re.compile(r"(?:^| )(?:not|don't|never|how|why|if|unless|send|type|then|write|reply|delete|open|launch|call|search|and|cancel|لا|مش|بلاش|لو|ليه|ازاي|ابعت|ارسل|امسح|اتصل|اكتب|افتح|رد|وبعدين|واكتب|وافتح|وابعت|وقوله|وقولها|وامسح|بعدها|الغي|الغاء)(?: |$)")

def valid_name(value):
    if not value or len(value)>80 or value!=value.strip():return False
    if not re.fullmatch(r"[\w\u064b-\u065f .+'’()-]+",value) or not any(c.isalpha() for c in value):return False
    if value.startswith(("-","'","’",".")) or value.endswith(("'","’")) or "--" in value:return False
    name=norm(value)
    return bool(name and not SECRET.search(value) and not PROHIBITED.search(name)
        and name not in {"gpt","chatgpt","gpt app","جي بي تي","جي بي تي شات","with","مع","whatsapp","واتساب","here","this","my","the","new","a new","the new","a","group","voice","private","secret","archived","جديد","جديدة","جديده","الواتس","it"})

def parse_chat(text):
    if not text or len(text)>180 or re.search(r"[\x00-\x1f\"“”«»؟?;\\/:|&$%<>\x60]",text):return
    original=" ".join(text.strip().rstrip(".!،,").split())
    tokens=original.split()
    keys=[norm(t.rstrip(",،")) for t in tokens]
    for polite in (["can","you","please"],["can","you"],["could","you"],["please"],["لو","سمحت"],["ممكن"]):
        if keys[:len(polite)]==polite:
            keys=keys[len(polite):];tokens=tokens[len(polite):];break
    if len(keys)<3 or keys[0] not in OPEN|HEARD_OPEN:return
    guess=keys[0] in HEARD_OPEN
    i=1;j=len(tokens);specified=False
    suffix=re.search(r" (?:on|in|علي|في) "+WA+r"$"," ".join(keys))
    if suffix:
        j-=len(suffix[0].split());specified=True
    elif re.fullmatch(WA,keys[i]) and j>i+2:
        i+=1;specified=True
    if i<j and keys[i]=="the":i+=1
    if j-i<2:return
    markers=CHAT|HEARD_CHAT
    if keys[i] in markers:
        marker=keys[i];i+=1
        if i<j and keys[i] in {"with","for","مع","بتاع","بتاعة","بتاعه"}:i+=1
        name=" ".join(tokens[i:j])
    elif keys[j-1] in markers:
        marker=keys[j-1]
        name=re.sub(r"(?:['’]s)$",""," ".join(tokens[i:j-1]),flags=re.I)
    else:return
    if not valid_name(name):return
    guess=guess or marker in HEARD_CHAT
    retry=bool((keys[0] in HEARD_OPEN or keys[0]=="open") and (guess or re.search("[ء-ي]",name)))
    return ChatName(name,guess,specified,retry)

def approved_open(text):
    return bool(re.fullmatch(r"(?:open chat|open the chat|افتح الشات|افتح المحادثة|افتح المحادثه)[.!]?",text.strip(),re.I))
