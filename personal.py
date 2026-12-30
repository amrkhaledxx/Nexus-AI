"""Explicit memories and short follow-ups. A note can never become a command."""
import re,time,uuid
from storage import SECRET
from intent import norm
from pathlib import Path
from localfiles import extract

def private_phrase(line):
    return bool(re.match(r"^(?:remember (?:that )?|save a note |افتكر |احفظ ان |خلي في بالك |i prefer |انا بفضل |my preferences$|what do you remember|انت فاكر ايه عني|show my notes)",norm(line)))

def personal(engine,line,stop,emit,weak):
    key=norm(line);t=engine.tr;store=engine.store
    if key in {"summarize it","summarise it","لخصه","لخص الملف ده","لخصهولي"}:
        item=engine.last_file
        if not item or not item.verify(store.all("roots")) or not store.get("files",True) or weak:
            return t("افتح ملف معتمد الأول.","Open an approved file first.")
        def run(_,token):
            if token.is_set() or not store.get("files",True) or not item.verify(store.all("roots")):return t("الملف اتغير.","File changed.")
            try:body=extract(item.path)
            except Exception:return t("اختار ملف نصي أو PDF.","Choose a text file or a readable PDF.")
            return engine.chat(t("لخص النص ده.","Summarize this text."),token,emit,("text",body))
        return engine.choose([t("تلخيص محلي • ","Summarize locally • ")+item.name],run)
    if not private_phrase(line):return
    if store.get("private") or not store.get("personal",True) or weak:return t("الذاكرة مقفولة أو الإملاء مش واضح.","Memory disabled or unclear speech.")
    if key in {"what do you remember","what do you remember about me","انت فاكر ايه عني","my preferences","show my notes"}:
        data=list(store.all("preferences").values())+list(store.all("memory").values())
        return "\n".join("• "+v for v in data[-20:]) if data else t("مفيش ملاحظات محفوظة.","No saved preferences or notes.")
    m=re.match(r"(?i)^(remember(?: that)?|save a note|افتكر(?: ان| إن)?|احفظ ان|خلي في بالك|i prefer|انا بفضل|أنا بفضل)\s+(.+)$",line.strip())
    if not m:return t("قول المعلومة بعد افتكر.","Say the fact after remember.")
    section="preferences" if norm(m[1]) in ("i prefer","انا بفضل") else "memory"
    note=m[2].strip()
    if not note or len(note)>320 or SECRET.search(note) or SECRET.search(norm(note)):return t("شيل المعلومات الحساسة واختصر النص.","Avoid secrets. Use up to 320 characters.")
    def save(_,token):
        if token.is_set() or store.get("private") or not store.get("personal",True):return t("اتلغى.","Cancelled.")
        if not store.put(section,uuid.uuid4().hex,note):return t("تعذر الحفظ.","Could not save.")
        return t("حفظتها على الجهاز. تقدر تعدلها من History.","Saved on this device. Review it in History.")
    return engine.choose([t("حفظ محلي • ","Save locally • ")+note],save)

def follow_context(engine,n):
    phrases={"min":{"صغرهولي","صغر البرنامج ده","ممكن تصغره","minimize that app"},
            "max":{"كبرهولي","كبر البرنامج ده","ممكن تكبره","maximize that app"},
            "focus":{"رجعني ليه","ارجع للبرنامج","bring it back","focus it"},
            "restore":{"رجعه لحجمه","restore that window"}}
    return next((op for op,choices in phrases.items() if n in choices),None)

def notes(store):
    if store.get("private") or not store.get("personal",True):return ""
    rows=[]
    for kind in ("preferences","memory"):
        rows.extend(kind+" • "+str(x)[:250] for x in list(store.all(kind).values())[-6:])
    return "\n".join(rows)[:800]
