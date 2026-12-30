"""Search only explicit local roots. No drive scans, shortcut execution or link traversal."""
from pathlib import Path
import os, re, stat, time
from dataclasses import dataclass
from rapidfuzz.fuzz import ratio
from intent import norm

SAFE=set(".txt .log .md .pdf .rtf .png .jpg .jpeg .gif .bmp .webp .heic .tiff .mp3 .mp4 .m4a .mkv .flac .wav .ogg .mov .avi .docx .xlsx .pptx .odt .ods .odp .epub .csv".split())
def local(path):
    s=str(path)
    return (path.is_absolute() and not s.startswith(("\\\\","//")) and len(path.parts)>1
            and ":" not in s[2:] and not re.search(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]",s))
def clean(p):
    if not local(p): return False
    try:
        return not (p.lstat().st_file_attributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT|stat.FILE_ATTRIBUTE_OFFLINE|stat.FILE_ATTRIBUTE_SYSTEM))
    except OSError: return False
def approve(path):
    p=Path(path)
    if not clean(p): raise ValueError("اختار مسار محلي عادي، مش رابط أو قرص كامل.")
    q=p.resolve(strict=True)
    if not local(q) or not clean(q) or (not q.is_dir() and (q.suffix.lower() not in SAFE or not q.is_file())):
        raise ValueError("النوع أو المسار مش مسموح. البرامج بتتضاف من صفحة البرامج.")
    return str(q)

@dataclass(frozen=True)
class Target:
    path:str
    root:str
    identity:tuple
    @property
    def name(self): return Path(self.path).name
    @property
    def label(self): return "\u2066"+self.path+"\u2069"
    def verify(self,roots):
        if self.root not in roots: return False
        try:
            p=Path(approve(self.path))
            s=p.stat()
            return p==Path(self.path) and p.is_relative_to(Path(self.root)) and (s.st_dev,s.st_ino)==self.identity
        except (OSError,ValueError): return False
    def launch(self,roots):
        if not self.verify(roots): raise ValueError("الهدف اتغير أو الإذن اتمسح. اختاره من جديد.")
        os.startfile(self.path,"open")

def target(path,root):
    s=Path(path).stat()
    return Target(str(path),str(root),(s.st_dev,s.st_ino))

def search(q,roots,stop,kind="",limit=16000):
    n=norm(q)
    if not n or n in (".","..") or re.search(r'[\\/:*?"<>|]',q): return [],False
    cutoff=time.monotonic()+4
    todo=[(Path(x),x) for x in roots]
    results={}
    incomplete=False
    while todo:
        p,root=todo.pop()
        if stop.is_set(): return [],True
        limit-=1
        if limit<0 or time.monotonic()>cutoff: return sorted(results.values(),key=lambda a:-a[0]),True
        try:
            if not clean(p) or p.name.startswith("."): continue
            folder=p.is_dir()
            if folder:
                with os.scandir(p) as listing:
                    for entry in listing:
                        if len(todo)>limit: incomplete=True; break
                        if entry.name.lower() not in ("appdata","node_modules","$recycle.bin","windowsapps") and not entry.name.startswith("."):
                            todo.append((Path(entry.path),root))
            elif p.suffix.lower() not in SAFE: continue
            if (kind=="file" and folder) or (kind=="folder" and not folder): continue
            names=[norm(p.name)] if folder else [norm(p.stem),norm(p.name)]
            score=max(100 if n==v else max(78 if n in v else 0,ratio(n,v)) for v in names)
            if score>=74: results[str(p).casefold()]=(score,target(p,root))
        except OSError: incomplete=True
    return sorted(results.values(),key=lambda a:-a[0]),incomplete

def extract(path):
    p=Path(path)
    if not clean(p) or p.stat().st_size>16*1024*1024: raise ValueError("الملف مش محلي أو أكبر من 16 MB")
    if p.suffix.lower()==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(p)
        return "\n".join((page.extract_text() or "")[:6000] for page in list(reader.pages)[:12])[:16000]
    if p.suffix.lower() not in (".py",".md",".txt",".cpp",".c",".js",".ts",".css",".java",".html",".cs",".json",".log",".csv",".xml",".sql"):
        raise ValueError("اختار ملف نصي أو PDF")
    return p.read_bytes()[:64000].decode("utf-8-sig","replace")[:16000]
