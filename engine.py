import time, re, threading, datetime
from intent import norm,parse,resolve,split_targets,calc,Match
from actions import Desktop,media
from catalog import discover
from workflows import Review,plan
from controls import control_command,permits
from music import spotify_request,spotify_reply
STATUS={
"opened":("فتحت","Opened"),"running":("شغّال بالفعل","Already running"),
"background":("شغّال، بس مقدرتش أنقله للمقدمة","Running in background"),"missing":("المسار اتغيّر، حدّث الفهرس","Missing target"),
"unverified":("طلبت الفتح أو التغيير، ملحقتش أتأكد","Requested but unverified"),
"blocked":("ويندوز منع الفتح","Launch blocked"),"cancelled":("وقفت","Cancelled"),
"stale":("أنهي نافذة؟ افتحها أو حدّد اسمها تاني","Which window? Select it again"),
"done":("تم","Done"),"close_requested":("طلبت القفل، راجع أي رسالة حفظ","Close requested. Check save prompts")}
from features import Features
from conversation import natural_open, nav_action
class Engine(Features):
    def __init__(self,store,desktop=None):
        self.store=store
        self.desktop=desktop or Desktop()
        self.apps=[]
        self.pending=None
        self.last=[]
        self.history=[]
        self.summary=""
        self.bot=None
        self.data=None;self.last_file=None;self.sensitive=False
        self.mixed=False;self.spoken_dialogue=False
    def refresh(self):
        self.apps=discover(self.store.all("portables").items())
    def tr(self,a,b): return b if self.en else a
    def match(self,n,weak=False):
        aliases=self.store.all("aliases")
        return resolve(n,self.apps,aliases,weak,self.last[-1].key if self.last and hasattr(self.last[-1],"key") else None)
    def opened(self,a,stop):
        t=self.tr
        if not self.store.get("apps",True) or not permits(self.store,a): return t("فتح البرامج مقفول من الإعدادات","App control disabled")
        status=self.desktop.open(a,stop)
        if status in ("running","opened","background"): self.last.append(a)
        self.last=self.last[-6:]
        if status=="missing": self.refresh()
        return t(*STATUS[status])+" · "+a.name
    def choose(self,items,callback):
        t=self.tr
        items=list(items)
        if not items: return t("مش لاقي اختيار مناسب","No match")
        self.pending=(items,callback)
        if len(items)==1 and isinstance(items[0],Review):
            return items[0].label+"\n\n"+t("راجع الخطوات واختار Approve plan أو Cancel.","Review the steps and choose Approve plan or Cancel.")
        return t("تقصد إيه؟ اختار الرقم أو الاسم","Select the number or name")+"\n"+"\n".join(f"{i+1}   {getattr(x,'label',str(x))}" for i,x in enumerate(items))
    def turn(self,raw,stop,emit=lambda *_:None,weak=False,attachment=None):
        from personal import private_phrase,personal,follow_context
        n=norm(raw)
        last_sensitive=self.sensitive
        self.sensitive=bool(attachment) or private_phrase(raw) or n in {"summarize it","لخصه","لخصهولي","لخص الملف ده"} or bool(self.pending and last_sensitive)
        mode=self.store.get("reply","auto")
        if stop.is_set(): return ""
        prev,self.pending=self.pending,None
        if n in ("كلمني بالمصري","اتكلم مصري","answer in egyptian arabic"):
            self.store.set("reply","ar")
            return "حاضر، هكلمك بالمصري."
        if n in ("answer in english","كلمني بالانجليزي","english only"):
            self.store.set("reply","en")
            return "Sure, I'll reply in English."
        self.en=mode=="en" or (mode=="auto" and (self.spoken_dialogue or not re.search("[ء-ي]",raw)))
        t=self.tr
        if stop.is_set(): return ""
        kind,parts=parse(raw)
        if attachment: return self.chat(raw,stop,emit,attachment)
        if weak and kind=="alias":return t("اكتب الاسم للتأكيد","Type the alias to confirm")
        if prev and not weak:
            items,cb=prev
            if n in ("لا","الغاء","cancel","no"): return t("لغيت الطلب","Cancelled")
            matches=[x for i,x in enumerate(items,1) if n in (str(i),norm(getattr(x,"name",str(x))))]
            choice=matches[0] if len(matches)==1 else None
            if len(matches)>1: return self.choose(matches,cb)
            if isinstance(choice,Review):return cb(choice,stop,emit)
            if choice is not None: return cb(choice,stop)
        if not weak and self.spoken_dialogue and self.en and not prev:
            from conversation import quick_reply
            answer=quick_reply(raw)
            if answer:return answer
        result=personal(self,raw,stop,emit,weak)
        if result is not None:return result
        continuation=follow_context(self,n)
        if continuation:kind,parts=continuation,[]
        if kind=="blocked": return t("الأمر ده محظور. إيقاف التشغيل محتاج العبارة المحددة والتأكيد على الشاشة.","This action is blocked. Shutdown requires the exact request and confirmation on screen.")
        if kind!="search":
            reply=plan(self,raw,stop,emit,weak)
            if reply is not None:return reply
        transport=spotify_request(raw)
        if transport:
            if weak or not self.store.get("controls",True) or not self.store.get("spotify",True):
                return t("راجع إذن التحكم في سبوتيفاي ووضوح الصوت.","Check Spotify controls and speech clarity.")
            emit("Executing","")
            if any(a.name.casefold()=="spotify" and not permits(self.store,a,"control") for a in self.apps):
                return t("التحكم مقفول.","Spotify controls disabled.")
            return spotify_reply(transport,stop,t)
        special=control_command(self,raw,stop,weak)
        if special is not None:return special
        if kind=="search":
            provider,query=parts
            return self.search_web(raw,provider,query,emit)
        if kind=="last":
            return (t("آخر فتح اتأكدت منه كان ","Last verified open was ")+", ".join(a.name for a in self.last)) if self.last else t("لسه متأكدتش من فتح حاجة.","No verified launch yet.")
        if kind=="correct":
            if not (prev or self.last): return t("تقصد تفتح برنامج؟","Did you mean to open an app?")
            kind="open"
        if kind=="alias":
            alias,target=parts
            m=self.match(target)
            if not m.hit: return t("اختار البرنامج من صفحة البرامج عشان تحفظ الاسم","Choose the app under Apps to save an alias")
            def save(x,s):
                if not self.store.get("private") and self.store.put("aliases",alias,m.hit.key): return t("حفظت الاسم","Alias saved")
                return t("الحفظ مقفول","Saving disabled")
            return self.choose([t("حفظ ","Save ")+alias+" → "+m.hit.name],save)
        if kind=="talk" and not weak:
            name=natural_open(raw)
            if name:
                # Conversational form is deliberately limited to catalog apps.
                if not self.store.get("apps",True):return t("فتح البرامج مقفول","App control disabled")
                m=self.match(name)
                return self.opened(m.hit,stop) if m.hit else self.choose(m.options,self.opened)
            op=nav_action(raw)
            if op:
                if not self.store.get("controls",True) or not self.store.get("pointer",False):
                    return t("فعّل حركة الماوس من الإعدادات","Enable pointer controls in Settings first.")
                if self.desktop.last and not permits(self.store,self.desktop.last[0],"control"):return t("التحكم مقفول.","App controls disabled.")
                return t(*STATUS[self.desktop.navigate(op,stop)])
        if kind=="open":
            emit("Executing","")
            args=parts if self.match(parts[0]).score==100 else split_targets(parts[0])
            if len(args)>6: return t("جرّب ست حاجات أو أقل","At most six requests")
            before=self.last
            self.last=[]
            replies=[]
            for x in args:
                if stop.is_set(): break
                replies.append(self.target(x,stop,weak))
                if self.pending: break
            if not self.last: self.last=before
            return "\n".join(replies)
        if kind not in ("talk",):
            if weak or not self.store.get("controls",True): return t("التحكم متوقف أو الكلام مش واضح","Controls disabled or unclear speech")
            emit("Executing","")
            if kind=="media":
                media(parts[0])
                return t("بعت أمر الصوت لويندوز","Media key sent")
            selected=self.match(parts[0]).hit if parts else None
            if parts and not selected: return t("أنهي نافذة؟","Which window?")
            def control(x,s):
                app=selected or (self.desktop.last and self.desktop.last[0])
                if s.is_set() or not self.store.get("controls",True) or (app and not permits(self.store,app,"control")):return t("التحكم مقفول.","App controls disabled.")
                return t(*STATUS[self.desktop.control(kind,selected)])
            if kind=="close":
                who=selected or (self.desktop.last and self.desktop.last[0])
                return self.choose([t("طلب قفل ","Request close ")+who.name],control) if who else t(*STATUS["stale"])
            return control(None,stop)
        if n in ("الساعه كام","الساعة كام","الوقت","time","what time is it"):
            return datetime.datetime.now().strftime("%H:%M")
        expr=re.sub(r"^(?:احسب|calculate|كام|what is) ","",n)
        if re.fullmatch(r"[\d\s()+*/%^.×÷-]+",expr):
            try: return str(calc(expr))
            except (ValueError,SyntaxError,ArithmeticError): return t("راجع المسألة وحجم الأرقام","Invalid or oversized calculation")
        return self.extra(raw,n,stop,emit,weak)
