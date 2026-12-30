"""Route explicit Spotify requests to a single Windows media session."""
import os,re,subprocess,tempfile
from pathlib import Path
from intent import norm

_PLAYER=r"(?:spotify|سبوتيفاي|سبوتيفي|سبوتي فاي|اسبوتيفاي|سبوتفاى|سبوتفاي)"
_ACTIONS={
 "next":r"(?:next(?: song| track)?|skip(?: this| the)?(?: song| track)?|change (?:the )?(?:song|track)|غير(?:لي| لي)?(?: الاغنية| الاغنيه| الاغاني| التراك| المزيكا)|شغل (?:اللي بعدها|الاغنيه اللي بعدها|الاغنية اللي بعدها)|اللي بعدها|الاغني[هة] التالي[هة]|التالي|سكيب)",
 "previous":r"(?:previous(?: track| song)?|go back a track|اللي قبلها|رجع(?: الاغني[هة])? اللي (?:فاتت|قبلها)|شغل اللي قبلها|الاغني[هة] السابق[هة]|السابق)",
 "pause":r"(?:pause(?: (?:the )?(?:song|music|track))?|وقف(?: الموسيقي| المزيكا| الاغني[هة]| الاغاني)?|اوقف الاغني[هة]|اعمل بوز)",
 "play":r"(?:resume(?: (?:the )?(?:song|music|track))?|play(?: (?:the )?(?:song|music|track))?|كمل(?: المزيكا| الاغني[هة]| الاغاني)?|شغل الاغني[هة]|شغل المزيكا)"
}
def spotify_request(raw):
    n=norm(raw)
    if re.search(r"[\r\n?؟\"“”]",raw):return
    n=re.sub(r"^(?:(?:can you |could you |please |لو سمحت |ممكن )){1,2}","",n)
    n=re.sub(r"(?: please| لو سمحت)$","",n)
    n=re.sub(r"^(غير(?:لي| لي)? الاغني[هة]) اللي شغال[هة]","\\g<1>",n)
    explicit=re.fullmatch(_PLAYER+r"[,، ]+(.+)",n) or re.fullmatch(r"(.+?) (?:(?:in|on|from|في|علي|من) )?"+_PLAYER,n)
    command=explicit[1] if explicit else n
    if not explicit and command in ("next","previous","play","pause","التالي","السابق","كمل","وقف","اللي قبلها","اللي بعدها","شغل المزيكا","next track","previous track"):return
    for op,pattern in _ACTIONS.items():
        if re.fullmatch(pattern,command):return op

def control_spotify(action,stop):
    if action not in {"probe","next","previous","play","pause"} or stop.is_set():return "cancelled"
    windows=Path(os.environ["SystemRoot"])
    framework=windows/"Microsoft.NET"/"Framework64"/"v4.0.30319"
    metadata=windows/"System32"/"WinMetadata"
    rt=windows/"Microsoft.NET"/"assembly"/"GAC_MSIL"/"System.Runtime"/"v4.0_4.0.0.0__b03f5f7f11d50a3a"/"System.Runtime.dll"
    refs=[rt,framework/"System.Runtime.WindowsRuntime.dll",metadata/"Windows.Foundation.winmd",metadata/"Windows.Media.winmd"]
    try:
        with tempfile.TemporaryDirectory(prefix="nexus-media-",ignore_cleanup_errors=True) as tmp:
            exe=Path(tmp)/"SpotifyControl.exe"
            subprocess.run([str(framework/"csc.exe"),"/nologo","/target:exe","/out:"+str(exe),
                            *["/reference:"+str(p) for p in refs],str(Path(__file__).with_name("SpotifyControl.cs").resolve())],
                           check=True,creationflags=subprocess.CREATE_NO_WINDOW,shell=False,timeout=12,cwd=tmp,capture_output=True)
            if stop.is_set():return "cancelled"
            result=subprocess.run([str(exe),action],capture_output=True,shell=False,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
            code=result.stdout.decode("ascii","replace").strip()
            return code if code in {"absent","accepted","ambiguous","disabled","available","rejected"} else "unavailable"
    except (OSError,subprocess.SubprocessError):return "unavailable"

def spotify_reply(action,stop,translate):
    code=control_spotify(action,stop)
    status={"accepted":("سبوتيفاي قبل الطلب.","Spotify accepted the "+action+" command."),
            "absent":("افتح سبوتيفاي وشغّل أغنية الأول.","Start a song in Spotify first."),
            "ambiguous":("فيه أكتر من جلسة سبوتيفاي. اختار واحدة بس.","More than one Spotify session is active."),
            "disabled":("سبوتيفاي مش متيح الأمر ده حاليًا.","Spotify has disabled that control for this session."),
            "cancelled":("لغيت الطلب.","Cancelled.")}
    return translate(*status.get(code,("مقدرتش أأكد تحكم سبوتيفاي.","I couldn't verify the Spotify control.")))

def play_title(engine,title,stop):
    from controls import unique_window,permits
    from storage import SECRET
    from field import helper
    from actions import matches,window_pid
    from features import WebPreview
    t=engine.tr
    if len(title)>120 or SECRET.search(title):return "Check your song title."
    player=next((a for a in engine.apps if a.kind=="package" and a.path.casefold()=="spotifyab.spotifymusic_zpdnekdrzrea0!spotify"),None)
    if player and not permits(engine.store,player,"control"):return "Spotify controls disabled."
    window=unique_window(player) if player else None
    def choose_song(_,token):
        if not window or token.is_set():return "No active Spotify window."
        a,h,pid=window
        if not all(engine.store.get(k,True) for k in ("controls","spotify")) or not permits(engine.store,a,"control"):return "Spotify controls disabled."
        try:
            with helper() as exe:
                if token.is_set() or not matches(h,a) or window_pid(h)!=pid:return "The Spotify window changed."
                res=subprocess.run([str(exe),"--song",str(h),str(pid)],input=title.encode("utf-8"),capture_output=True,timeout=6,creationflags=subprocess.CREATE_NO_WINDOW)
                if res.stdout==b"requested":return t("طلبت تشغيل الاغنية.","Spotify playback requested.")
        except (OSError,subprocess.SubprocessError):pass
        return t("مش لاقي زر تشغيل واحد مطابق. جرّب ابحث في سبوتيفاي عن "+title,"No unique visible Play button. Try Search Spotify for "+title)
    if window:return engine.choose([t("تشغيل أغنية ظاهرة مطابقة في سبوتيفاي • ","Play one exact visible Spotify match • ")+title],choose_song)
    return engine.search_web(title,"spotify",title,lambda *_:None)
