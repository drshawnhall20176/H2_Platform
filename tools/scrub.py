"""Dec 4 evening: tonight's open official + discord picks (model picks only), games not started."""
import os, sys; sys.path.insert(0, os.getcwd())
from datetime import datetime, timezone
import official as OF
import discord_picks as DP
now = datetime.now(timezone.utc)
DAY = "2026-12-04"
def later(r):
    k = OF.kickoff(DAY, r)
    return k and k > now, k
print("NOW", now.isoformat())
for name, rows in (("OFF", OF.rows_between(DAY, DAY)), ("DSC", DP.rows_between(DAY, DAY))):
    for r in rows:
        ok, k = later(r)
        if r.get("result") or not ok:
            continue
        print(name, k.strftime("%H:%M"), r.get("sport"), "|", r.get("player"), "|", r.get("market"), "|", r.get("side"),
              "|", r.get("line"), "|", r.get("price"), "|", r.get("app") or r.get("book"), "|",
              round(float(r.get("chance") or 0), 3), "|", r.get("lane"), "|", r.get("action"), "|", r.get("flag"),
              "|", r.get("trend"), "|", r.get("game"))
