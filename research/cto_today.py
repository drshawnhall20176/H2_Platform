"""research/cto_today.py -- the CTO's own picks recorded today (not the owner's bets)."""
import json, os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cto_picks as CP  # noqa: E402
import pick_ledger as PL  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
for kind in (CP.KIND_SINGLE, getattr(CP, "KIND_LEG", None)):
    if not kind:
        continue
    for sp in CP.LEDGER_SPORTS:
        for r in PL.rows(kind, sp, day):
            print("CTO", kind, sp, json.dumps({k: r.get(k) for k in ("player", "market", "side", "line", "price", "book", "game", "kickoff")}))
