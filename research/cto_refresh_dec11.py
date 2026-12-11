"""research/cto_refresh_dec11.py -- Dec 11 (owner: "build it now and refresh the picks"; method approved): clear
today's CTO singles that haven't started (they came from the Capper Filter) and submit the CTO method's pick through
cto_picks.submit, the same validated path the cto-submit workflow runs. Model and market data only."""
import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cto_picks as CP  # noqa: E402
import model_store as MS  # noqa: E402
import pick_ledger as PL  # noqa: E402

DAY = "2026-12-11"
now = datetime.now(timezone.utc)
gone = []
for sp in CP.LEDGER_SPORTS:
    key = PL.KEY.format(kind=CP.KIND_SINGLE, sport=sp, day=DAY)
    cur = MS.get_setting(key, None) or {}
    rows = dict(cur.get("rows") or {})
    keep = {k: v for k, v in rows.items() if PL.started(DAY, v, now)}
    gone += [v.get("pick") for k, v in rows.items() if k not in keep]
    if len(keep) != len(rows):
        PL._save(key, dict(cur, rows=keep))
print("CLEARED", gone)
sub = {"day": DAY, "entries": [], "singles": [
    {"sport": "NBA", "player": "Dylan Harper", "market": "Rebounds", "side": "Under", "line": 4.5, "price": -120,
     "book": "betmgm", "game": "San Antonio Spurs @ Boston Celtics", "kickoff": "2026-12-12T01:10:00Z"}]}
out = CP.submit(sub)
print("SUBMIT", out)
print("NOW", [r.get("pick") for sp in CP.LEDGER_SPORTS for r in CP.ledger_rows(DAY) if r.get("sport") == sp][:10]
      if hasattr(CP, "ledger_rows") else "")
