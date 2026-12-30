import json, winreg, os, re, hashlib
from dataclasses import dataclass
from pathlib import Path
from diagnostics import ps

REJECT=re.compile(r"uninst|unins\d|remove |setup\b|install(?:er)?\b|إلغاء التثبيت|ازاله التثبيت|\b(?:cmd|powershell|pwsh|wscript|cscript|mshta|regedit|rundll32|msiexec|shutdown|diskpart|taskkill|format|regsvr32|conhost|wt|terminal|explorer)\b|^control(?:\.exe)?$",re.I)
def allowed(path):
    p=Path(path)
    return (p.is_absolute() and not str(p).startswith("\\\\") and p.suffix.lower()==".exe"
            and not REJECT.search(p.name) and p.is_file())
@dataclass(frozen=True)
class App:
    name:str
    path:str
    kind:str="exe"
    alternate:tuple=()
    @property
    def key(self):
        return hashlib.sha256((self.kind+self.path.lower()).encode()).hexdigest()[:20]
    @property
    def label(self):
        return self.name+"  ·  "+(self.path.split("!")[0].split("_")[0] if self.kind=="package" else Path(self.path).name)
    def exists(self):
        if self.kind=="folder_browser":
            return self.path==str(Path(os.environ["SystemRoot"])/"explorer.exe") and Path(self.path).is_file()
        return self.kind=="package" or allowed(self.path)

def reg_apps():
    for root in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
        for flags in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
            for area in ("App Paths","Uninstall"):
                try:
                    base=winreg.OpenKey(root,r"SOFTWARE\Microsoft\Windows\CurrentVersion"+"\\"+area,0,winreg.KEY_READ|flags)
                except OSError: continue
                with base:
                    for i in range(winreg.QueryInfoKey(base)[0]):
                        try:
                            name=winreg.EnumKey(base,i)
                            with winreg.OpenKey(base,name) as k:
                                if area=="Uninstall":
                                    name=winreg.QueryValueEx(k,"DisplayName")[0]
                                    path=re.sub(r",\s*-?\d+$","",winreg.QueryValueEx(k,"DisplayIcon")[0])
                                else:
                                    path=winreg.QueryValueEx(k,"")[0]
                                    name=Path(name).stem
                            path=os.path.expandvars(path.strip('" '))
                            if allowed(path) and not REJECT.search(name) and (area=="App Paths" or
                                any(t in Path(path).stem.lower() for t in re.findall(r"\w{3,}",name.lower()))):
                                yield App(name,path)
                        except (OSError,ValueError,TypeError): pass

def discover(portables=()):
    import pythoncom, win32com.client
    pythoncom.CoInitialize()
    index={}
    def add(a):
        if not a.name or (a.kind!="folder_browser" and REJECT.search(a.name)):return
        original=index.setdefault(a.key,a)
        if a.name.casefold()!=original.name.casefold() and a.name not in original.alternate:
            from dataclasses import replace
            index[a.key]=replace(original,alternate=original.alternate+(a.name,))
    try:
        sh=win32com.client.Dispatch("WScript.Shell")
        for location in ["Programs","AllUsersPrograms","Desktop","AllUsersDesktop"]:
            folder=sh.SpecialFolders(location)
            if not folder or folder.startswith("\\\\"): continue
            for f in Path(folder).glob("**/*.lnk" if "Programs" in location else "*.lnk"):
                try:
                    link=sh.CreateShortCut(str(f))
                    target=os.path.expandvars(link.TargetPath)
                    # Never forward link arguments, URIs or scripts.
                    if not allowed(target): continue
                    # A few standard shortcuts specify a profile or startup mode.
                    # Index the executable only. Never forward the shortcut's options.
                    safe_main={"chrome.exe":"google chrome","grammarly.desktop.exe":"grammarly",
                               "wmplayer.exe":"windows media player legacy","taskmgr.exe":"task manager"}
                    if not link.Arguments or safe_main.get(Path(target).name.casefold())==f.stem.casefold():
                        add(App(f.stem,target))
                except (OSError,pythoncom.com_error): pass
    finally:
        link=sh=None
        pythoncom.CoUninitialize()
    data=ps("ConvertTo-Json -Compress -InputObject @(Get-StartApps | Select-Object Name,AppID)")
    try: packages=json.loads(data)
    except (ValueError,TypeError): packages=[]
    for item in packages:
        ident=item["AppID"]
        if ident=="Microsoft.Windows.Explorer":
            a=App(item["Name"],str(Path(os.environ["SystemRoot"])/"explorer.exe"),"folder_browser")
            if a.exists():add(a)
            continue
        if ident.casefold().endswith(".exe") and re.fullmatch(r"\{[0-9A-Fa-f-]{36}\}\\[\w .()-]+\.exe",ident,re.I):
            try:
                from win32com.shell import shell
                import pywintypes
                folder,leaf=ident.split("\\",1)
                target=str(Path(shell.SHGetKnownFolderPath(pywintypes.IID(folder),0,None))/leaf)
                if allowed(target):add(App(item["Name"],target))
            except Exception:pass
        if re.fullmatch(r"[\w.-]+_[\w]+![\w.-]+",ident): add(App(item["Name"],ident,"package"))
    for a in reg_apps():
        if "\\windowsapps\\" not in a.path.lower(): add(a)
    for name,path in portables:
        if allowed(path): add(App(name,path))
    win=Path(os.environ["SystemRoot"])/"System32"
    for name,file in (("Notepad","notepad.exe"),("Calculator","calc.exe"),("Paint","mspaint.exe")):
        if allowed(str(win/file)) and not any(a.name.lower()==name.lower() for a in index.values()):
            add(App(name,str(win/file)))
    return sorted(index.values(),key=lambda a:a.name.casefold())
