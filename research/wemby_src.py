"""research/wemby_src.py -- Dec 9: every saved snapshot for two players on Dec 8 (model data only): which builder wrote
the unpulled projection."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

print("COLS", MS.SNAP_COLS)
for s in MS.load_snapshots("NBA", ["2026-12-08"]):
    if str(s.get("player") or "").lower() in ("victor wembanyama", "ty jerome", "jalen johnson") and s.get("market") in ("PRA", "Points"):
        print("SNAP", {k: s.get(k) for k in ("player", "market", "projection", "line", "source", "ts", "first_ts", "chance") if k in s})
