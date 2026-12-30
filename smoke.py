"""Interactive acceptance. Never manipulates a pre-existing Notepad window."""
import sys, tempfile, time
from pathlib import Path
from main import Window,QApplication,Store,QTimer
from actions import find_window
from intent import norm
app=QApplication([])
scratch=tempfile.TemporaryDirectory()
w=Window(Store(Path(scratch.name)))
w.show()
t0=time.perf_counter()
steps=iter(["افتح المفكرة","إيه اللي فتحته؟","صغّره","رجّعه"])
results=[]
def step():
    if time.perf_counter()-t0>55: app.exit(5); return
    if not w.entry.isEnabled() or w.status.text()!="Idle": return
    if not results:
        target=w.engine.match("المفكرة").hit
        if not target or find_window(target):
            print("Existing window or no unique Notepad. Skipping.",target)
            app.exit(3);return
    elif len(results)==1 and (not w.engine.last or w.engine.last[-1].name.lower()!="notepad"):
        print(w.view.toPlainText());app.exit(4);return
    text=next(steps,None)
    print(round(time.perf_counter()-t0,3),text,flush=True)
    if not text:
        transcript=w.view.toPlainText()
        print(transcript)
        app.exit(0 if transcript.count("Notepad")>=2 and transcript.count("تم")>=2 else 6)
        return
    results.append(text)
    w.entry.setText(text)
    w.send()
timer=QTimer()
timer.timeout.connect(step)
timer.start(350)
code=app.exec()
w.store.db.close()
scratch.cleanup()
sys.exit(code)
