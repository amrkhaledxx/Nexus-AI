import sqlite3, json, threading, re
from assets import ROOT
from intent import norm
SECRET=re.compile(r"(?i)(password|passwd|passcode|secret key|otp[=:]|[a-z0-9]{32,}|private key|كلمه السر|كلمه المرور|رمز الدخول|api[ _-]?key|secret|token[=:]|كلمة (?:سر|المرور)|باسورد|رمز التحقق|sk-[\w-]{10}|bearer\s|\b\d{13,19}\b)")
class Store:
    def __init__(self,folder=ROOT/"data"):
        folder.mkdir(exist_ok=True,parents=True)
        self.lock=threading.RLock()
        self.db=sqlite3.connect(folder/"nexus.db",check_same_thread=False)
        with self.db:
            self.db.execute("pragma secure_delete=on")
            self.db.execute("create table if not exists kv(section text,k text,v text,primary key(section,k))")
    def all(self,section):
        with self.lock:
            return {k:json.loads(v) for k,v in self.db.execute("select k,v from kv where section=? order by rowid",(section,))}
    def get(self,k,default=None): return self.all("prefs").get(k,default)
    def set(self,k,v): self.put("prefs",k,v)
    def put(self,section,k,v):
        if section in ("memory","aliases","history","reminders","tasks","spellings","contact_names","preferences") and SECRET.search((k+" " if section=="aliases" else "")+str(v)): return False
        with self.lock,self.db:
            self.db.execute("insert or replace into kv values (?,?,?)",(section,k,json.dumps(v,ensure_ascii=False)))
        return True
    def delete(self,section,k=None):
        with self.lock,self.db:
            if k is None: self.db.execute("delete from kv where section=?",(section,))
            else: self.db.execute("delete from kv where section=? and k=?",(section,k))
    def export(self):
        return {k:self.all(k) for k in ["prefs","history","memory","aliases","portables","roots","routines","reminders","tasks","checks","spellings","preferences","contact_names"]}
