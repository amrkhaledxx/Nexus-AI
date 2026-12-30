"""Session-only noise estimation and user-reviewed local spelling mappings."""
import re
from collections import deque
from intent import norm
from storage import SECRET

class NoiseFloor:
    def __init__(self):
        self.levels=deque(maxlen=50)
        self.threshold=.008
        self.hits=0
    def speech(self,level):
        self.levels.append(level)
        if len(self.levels)>=8:
            levels=sorted(self.levels)
            floor=levels[len(levels)//6]
            # Estimate background on the quietest frames. Avoid following speech peaks.
            self.threshold=max(.005,min(.048,floor*1.95+.001))
        self.hits=self.hits+1 if level>=self.threshold else 0
        return self.hits>=2

def valid_pair(old,new):
    return all(0<len(x.strip())<=80 and not SECRET.search(x) and not SECRET.search(norm(x))
               and not re.search(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]",x) for x in (old,new))

def corrected(store,line):
    """Used only by the local draft editor, after command recognition."""
    if store.get("private") or not line:return line
    pairs={k.casefold():v for k,v in store.all("spellings").items() if valid_pair(k,v)}
    if not pairs:return line
    pattern=r"(?<!\w)(?:"+"|".join(re.escape(k) for k in sorted(pairs,key=len,reverse=True))+r")(?!\w)"
    return re.sub(pattern,lambda m:pairs.get(m[0].casefold(),m[0]),line,flags=re.I)
