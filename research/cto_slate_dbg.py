"""research/cto_slate_dbg.py -- what TB.load_all_props / load_props hold for tonight (keys and counts only)."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import todays_best as TB  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
for sk in ("NBA", "NHL", "NCAAMB"):
    a = TB.load_all_props(sk, day) or []
    lp = TB.load_props(sk, day) or {}
    print("DBG", sk, "all", len(a), sorted(a[0].keys())[:60] if a else None)
    print("DBG", sk, "load_props keys", list(lp.keys())[:10] if isinstance(lp, dict) else type(lp))
    for r in a[:200]:
        if "Vassell" in str(r.get("player") or r.get("Player")) or "Harper" in str(r.get("player") or r.get("Player")) \
                or "Hill" in str(r.get("player") or r.get("Player")) or "Svechnikov" in str(r.get("player") or r.get("Player")):
            print("DBG ROW", {k: (v if not isinstance(v, list) else v[:8]) for k, v in r.items()
                              if k in ("player", "market", "side", "line", "values", "mins", "factor", "why", "warnings", "l5", "l10")})
