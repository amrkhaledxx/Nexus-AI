"""Deterministic, fail-closed intent grammar. Never parse model output."""
import re, ast, operator as op, math, unicodedata
from rapidfuzz import fuzz
from dataclasses import dataclass

def norm(t):
    t=unicodedata.normalize("NFKC",t).casefold().translate(str.maketrans("أإآٱى","ااااي"))
    return " ".join(re.sub("[ـ\u064b-\u065f\u0670\u200c-\u200f]","",t).split()).strip(" .!،")
GROUPS={
"notepad|المفكره|المفكرة":"المفكره|المفكرة|مفكرة|مفكره|نوت باد|نوتباد|النوت باد|note pad|النوتباد",
"google chrome|chrome":"كروم|جوجل كروم|غوغل كروم|جوجل chrome|google كروم|chrome|google chrome|كرومم|جوجل كرومم|googel chrome|google crome",
"spotify":"سبوتفاي|سبوتيفاي|سبوت فاي|سبوتي فاي|سبوتيفاى|spotfy",
"visual studio code|microsoft visual studio code":"vs code|vs كود|في اس كود|فيجوال ستوديو كود|في اس code|vscode|فيجوال ستوديو code|ڤي اس كود",
"visual studio|visual studio 2022|visual studio 2026":"فيجوال ستوديو|فيجوال ستوديو نفسه",
"calculator|الحاسبة|الالة الحاسبة":"الحاسبة|الحاسبه|الالة الحاسبة|الة حاسبة|الحاسبة الالية|الكالكوليتر|calc",
"paint|الرسام":"الرسام|رسام|بينت",
"microsoft edge|msedge":"ايدج|مايكروسوفت ايدج|edge|إدج",
"whatsapp":"واتس اب|واتس آب|واتساب|الواتساب|الواتس|واتس|whats app|what sapp",
"file explorer":"مستكشف الملفات|الملفات|فايل اكسبلورر","task manager":"مدير المهام|تاسك مانجر","discord":"ديسكورد|ديس كورد|الديسكورد","telegram|telegram desktop":"تليجرام|تيليجرام",
"word|microsoft word|winword":"وورد|الوورد","excel|microsoft excel":"اكسل|الاكسل",
"firefox|mozilla firefox":"فايرفوكس|فاير فوكس"}
def names(app):
    n=norm(app.name)
    pool={n,*map(norm,getattr(app,"alternate",()))}
    for keys,items in GROUPS.items():
        if n in keys.split('|'): pool.update(map(norm,items.split("|")))
    return pool

@dataclass
class Match:
    hit:object=None
    options:tuple=()
    score:float=0

def resolve(text,apps,aliases=None,weak=False,last=None):
    n=norm(text)
    if not n or len(n)>100 or re.search(r'[?؟"“”<>;|&:/\\$%\x00-\x1f]',text): return Match()
    preferred=(aliases or {}).get(n)
    if preferred:
        a=next((a for a in apps if a.key==preferred),None)
        return Match(a if not weak else None,(a,) if weak and a else (),100)
    # A common ASR confusion is never an executable alias. Offer a correction only.
    if n in ("في اسكوت","في اس كوت","في اسكود"):
        return Match(None,tuple(a for a in apps if "vs code" in names(a)))
    scores=[]
    for a in apps:
        best=0
        for name in names(a):
            if name==n: best=100; break
            score=max(fuzz.ratio(n,name),.95*fuzz.token_sort_ratio(n,name),.94*fuzz.ratio(n.replace(" ",""),name.replace(" ","")))
            if len(n)>=4 and any(fuzz.ratio(n,t)>87 for t in name.split()): score=max(score,79)
            if n in name.split() and len(n)>2: score=max(score,79)
            if a.key==last: score=min(99,score+1)
            best=max(best,score)
        scores.append((best,a))
    scores.sort(key=lambda x:-x[0])
    if not scores: return Match()
    top,app=scores[0]
    margin=top-(scores[1][0] if len(scores)>1 else 0)
    if top<73: return Match()
    if not weak and len(n)>=3 and top==100 and margin>0:
        return Match(app,(),top)
    return Match(None,tuple(a for s,a in scores if s>=max(73,top-15))[:8],top)

OPEN=r"(?:(?:ممكن|لو سمحت|من فضلك|please) )?(?:افتحلي|افتح لي|افتح لى|افتح|شغللي|شغلي|شغل لي|شغل|وريني|open|launch|start|run)(?: (?:تطبيق|برنامج|البرنامج|the app))? (.+)"
HARM=r'(?:امسح|احذف|اطفي|اقفل الجهاز|ابعت|ارسل|نزل|ثبت|shutdown|shut down|delete|send|install|overwrite|format|restart|remove)\b'
FOLLOW={"ايه اللي فتحته","ايه الي فتحته","فتحت ايه","انت فتحت ايه","ايه اخر برنامج فتحته","what did you open","what did you just open"}
CONTROLS={"min":"صغره|صغرها|صغر|minimize|minimize it","max":"كبره|كبرها|كبر|maximize|maximize it","restore":"رجعه|رجعها|رجع|restore|restore it","focus":"بدل ل|حول ل|switch to|focus","close":"اقفله|اقفلها|اقفل|close|close it"}
KEYS={"louder":"علي الصوت|اعلي الصوت|volume up","quieter":"وطي الصوت|اخفض الصوت|volume down","mute":"اكتم الصوت|mute sound","play":"وقف الموسيقي|شغل الموسيقي|play pause","next":"التالي|next track","previous":"السابق|previous track"}
# Explicit requests only. A search is a single, confirmation-gated action,
# even when it starts with "open Google and ...".
_POLITE = re.compile(r"^(?:please[, ]+|(?:can|could|would|will) you |ممكن |لو سمحت[، ]+|من فضلك ){0,3}")
_SEARCH = (
    ("chrome", r"(?:go to|open) (?:google )?chrome,? and (?:search(?: for)?|look up)"),
    ("chrome", r"search (?:(?:in|on) )?(?:google )?chrome(?: for)?|(?:ابحث|دور) في كروم (?:عن|علي)"),
    ("google", r"(?:go to|go on|open|visit) google(?:\.com)?,? (?:and )?(?:search(?: for| up)?|look up)"),
    ("google", r"(?:do |run )?(?:a )?(?:google|web|internet) search(?: for)?"),
    ("google", r"search (?:(?:on|in) )?(?:google(?:\.com)?|(?:the )?(?:web|internet)|online)(?: for)?"),
    ("google", r"(?:(?:افتح|تفتح|روح|تروح|خش|تخش) (?:ل|علي )?(?:جوجل|غوغل|google) و ?)?(?:ابحث|تبحث|دور|تدور|دورلي|تدورلي|ابحثلي|تبحثلي)(?: (?:في|علي) (?:جوجل|غوغل|google|النت|الانترنت|الويب))? (?:عن|علي)"),
    ("chrome",r"اكتب (?:في )?(?:سيرش|بحث) (?:كروم|chrome)(?: عن| علي)?"),
    ("google",r"اكتب (?:في )?(?:سيرش|بحث) (?:جوجل|غوغل|google)(?: عن| علي)?"),
    ("youtube",r"اكتب (?:في )?(?:سيرش|بحث) (?:يوتيوب|youtube)(?: عن| علي)?"),
    ("spotify", r"search (?:on )?spotify(?: for)?|(?:دور|ابحث|سيرش) (?:علي|في) (?:سبوتيفاي|سبوتفاي|spotify) (?:عن|علي)"),
    ("google", r"(?:سيرش|اعمل سيرش|اعمل بحث|ابحثلي|ابحث لي)(?: (?:علي|في) (?:جوجل|كروم|النت))?(?: عن| علي)?"),
    ("youtube", r"search (?:on )?youtube for|youtube|يوتيوب"),
    ("google", r"search(?: for| up)?|look up|find (?:information|info) (?:on|about)"),
)
_TRAILING = re.compile(r"[,،]? (?:please|لو سمحت|من فضلك|for me)$",re.I)
_SOURCE = re.compile(r" (?:on google|on the (?:web|internet)|online|في جوجل|علي جوجل|علي النت|في الانترنت)$")
_CHAIN = re.compile(r"\b(?:and (?:open|run|launch|search|send|delete|shut down|install)|then (?:open|run|launch|search)|وبعدين|وافتح|وامسح|واطفي)\b")

def search_request(raw):
    """Parse only an explicit command. Keep query text separate from OS commands."""
    if re.search(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]",raw):
        return None
    original=_TRAILING.sub("", " ".join(raw.split()).rstrip(" ؟?!.،")).rstrip(" ؟?!.،")
    text=norm(original)
    request=_POLITE.sub("",text,count=1)
    patterns=_SEARCH
    if text!=request and request.startswith("google ") and not request.startswith(("google chrome","google search")):
        patterns=(("google","google"),)
    for provider,pattern in patterns:
        match=re.fullmatch(r"(?:"+pattern+r")(?: (.+))?",request)
        if not match:continue
        tail=match[1] or ""
        if not tail:return provider,""
        if _CHAIN.search(tail):return "invalid",""
        # Count words on the normalized copy so mixed-case, Arabic and C++
        # terms reach the confirmation and URL with their original spelling.
        words=original.split()
        count=len(tail.split())
        if count>=len(words):return "invalid",""
        query=" ".join(words[-count:])
        if norm(query)!=norm(tail):return "invalid",""
        if provider=="google":
            suffix=_SOURCE.search(tail)
            if suffix:
                query=" ".join(query.split()[:-len(suffix[0].split())])
        if len(query)>512:return "invalid",""
        if norm(query) in ("for","on google","google for","عن"):query=""
        return provider,query
    return None

def parse(raw):
    n=norm(raw)
    if n.rstrip("؟?") in FOLLOW: return "last",[]
    request=search_request(raw)
    if request is not None:return "search",request
    if re.search(r"(?:^|\s|و)"+HARM,n): return "blocked",[]
    if "'" in raw or re.search(r'["“”‘’«»<>;|&\x60$%\\/\r\n؟?]',raw) or re.search(r"(?:^| )(?:مش|بلاش|ما تفتحش|متفتحش|لا تفتح|ازاي|ازايه|don.t|not|never|how|then|وبعدين|وبعدها)(?: |$)",n):
        return "talk",[]
    for key,words in KEYS.items():
        if n in words.split("|"): return "media",[key]
    for key,words in CONTROLS.items():
        for word in sorted(words.split("|"),key=len,reverse=True):
            if n==word: return key,[]
            if n.startswith(word+" "): return key,[n[len(word)+1:]]
    m=re.fullmatch(r"(?:لما اقول|when i say) (.+?) (?:اقصد|i mean) (.+)",n)
    if m: return "alias",list(m.groups())
    m=re.fullmatch(r"(?:(?:لا|no)[،, ]+)?(?:قصدي|i meant) (.+)",n)
    if m: return "correct",[m[1]]
    m=re.fullmatch(OPEN,n)
    if m:
        target=re.sub(r" (?:لو سمحت|من فضلك|please)$","",m[1])
        return "open",[target]
    return "talk",[]
def split_targets(n):
    return [p.strip() for p in re.split(r"\s+and\s+|\s+و\s+|\s+و(?=ال|كروم|سبوت|جوجل|في |نوت|مايكرو|[a-z])",n) if p.strip()]

def calc(expr):
    expr="".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in expr.strip()).replace("×","*").replace("÷","/").replace("^","**")
    if len(expr)>96 or not re.fullmatch(r"[0-9()+ .*/%-]+",expr): raise ValueError()
    tree=ast.parse(expr,mode='eval')
    ops={ast.Add:op.add,ast.Sub:op.sub,ast.Mult:op.mul,ast.Div:op.truediv,ast.Pow:op.pow,ast.Mod:op.mod,ast.FloorDiv:op.floordiv}
    def rec(v):
        if isinstance(v,ast.Constant) and type(v.value) in (int,float): value=v.value
        elif isinstance(v,ast.UnaryOp) and type(v.op) in (ast.UAdd,ast.USub): value=rec(v.operand)*(-1 if isinstance(v.op,ast.USub) else 1)
        elif isinstance(v,ast.BinOp) and type(v.op) in ops:
            x,y=rec(v.left),rec(v.right)
            if isinstance(v.op,ast.Pow) and (abs(y)>12 or not isinstance(y,int)): raise ValueError()
            value=ops[type(v.op)](x,y)
        else: raise ValueError()
        if abs(value)>10**24 or not math.isfinite(value): raise ValueError()
        return value
    return rec(tree.body)
