"""Office adapter. Only an already focused, blank, unsaved Word document."""
from pathlib import Path
from actions import matches
import field,win32gui

def editor(apps,target):
    if not target:return
    try:
        if win32gui.GetClassName(target[2])!="_WwG" or win32gui.GetClassName(target[0])!="OpusApp":return
        candidates=[a for a in apps if a.kind=="exe" and Path(a.path).name.casefold()=="winword.exe" and matches(target[0],a)]
        return candidates[0] if len(candidates)==1 else None
    except Exception:return

def commit(word,app,target,body,stop,allowed):
    if not field.compatible(body) or stop.is_set() or not allowed():return "changed"
    def active():
        return (not stop.is_set() and allowed() and field.foreground()==target
                and matches(target[0],app) and word.ActiveWindow.Hwnd==target[0])
    if not active():return "changed"
    doc=word.ActiveDocument
    sel=word.Selection
    if (doc.Path or doc.ReadOnly or doc.ProtectionType!=-1 or doc.TrackRevisions or
        sel.StoryType!=1 or sel.Start!=0 or sel.End!=0 or doc.Content.Text!="\r" or
        doc.Shapes.Count or doc.InlineShapes.Count or doc.Tables.Count):return "notempty"
    point=doc.Range(0,0)
    if not active() or doc.Content.Text!="\r" or doc.Path or doc.ActiveWindow.Hwnd!=target[0]:return "changed"
    point.Text=body
    return "inserted" if doc.Content.Text==body+"\r" else "verify"

def insert(app,target,text,stop,allowed):
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    try:
        word=win32com.client.GetActiveObject("Word.Application")
        return commit(word,app,target,text,stop,allowed)
    except Exception:return "verify"
    finally:pythoncom.CoUninitialize()
