import os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import model_store as MS
from datetime import date, timedelta
for i in range(0, 4):
    d = (date.today() - timedelta(days=i)).isoformat()
    rec = MS.get_setting(f"health:checks:{d}") or {}
    for it in rec.get("issues") or []:
        if it.get("check") == "prices":
            print(d, it.get("ids"))     # bet ids only -- no odds or stakes in this public log
