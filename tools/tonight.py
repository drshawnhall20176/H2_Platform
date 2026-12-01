"""Read-only: tonight's NFL long-shot scan (saved rows, market data only)."""
import os, sys
from datetime import datetime
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import long_shots_scan as LSS
day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
s = LSS.load("NFL", day, live=False) or {}
rows = LSS.sorted_rows(s)
print("scan at", s.get("at"), "games", s.get("games"), "rows", len(rows), "top", len(s.get("top") or []))
for r in sorted(rows, key=lambda r: -(r.get("EV per $1") or -9))[:30]:
    print(f"  {r.get('pick')} {r.get('Price'):+.0f} honest {r.get('Honest chance') or 0:.1%} before {r.get('Before record') or 0:.1%} book {r.get('Book says') or 0:.1%} EV {r.get('EV per $1') or 0:+.2f} tested {r.get('tested')} proj {r.get('Projection')} main {r.get('Main line')} flags {r.get('Flags')}")
