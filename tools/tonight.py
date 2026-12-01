"""Read-only: tonight's long shots like the Irving play -- worth the price after the record, model and book agree, no flags."""
import os, sys
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import long_shots_scan as LSS
day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
for sp in LSS.SPORTS:
    s = LSS.load(sp, day, live=False) or {}
    rows = [r for r in LSS.sorted_rows(s) if (r.get("EV per $1") or 0) > 0 and not r.get("Flags") and LSS.agrees(r)]
    print(f"== {sp}: scan {s.get('at')} games {s.get('games')} saved {len(LSS.sorted_rows(s))} pocket {len(rows)}")
    for r in sorted(rows, key=lambda r: -(r.get("EV per $1") or 0))[:12]:
        print(f"  {r.get('pick')} {r.get('Price'):+.0f} honest {r.get('Honest chance'):.1%} book {r.get('Book says'):.1%} EV {r.get('EV per $1'):+.2f} tested {r.get('tested')} proj {r.get('Projection'):.1f} main {r.get('Main line')} | {r.get('game')} {r.get('time')}")
