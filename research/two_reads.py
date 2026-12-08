"""research/two_reads.py -- Dec 8: tonight's saved reads for Wembanyama and Ty Jerome (model data only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_view as MV  # noqa: E402
import todays_best as TB  # noqa: E402

rd = MV.latest_reads("NBA", "2026-12-08")
for (p, m), r in sorted(rd.items()):
    if p in ("victor wembanyama", "ty jerome") and m in ("PRA", "Points", "Rebounds", "Assists", "PR", "PA", "RA"):
        print("READ", p, m, {k: r.get(k) for k in ("line", "projection", "side", "chance", "use_tag", "lean", "ts", "book", "price")})
for r in TB.load_all_props("NBA", "2026-12-08"):
    if str(r.get("player", "")).lower() in ("victor wembanyama", "ty jerome"):
        print("PLAYABLE", {k: r.get(k) for k in ("player", "market", "side", "line", "projection", "chance", "use", "use_tag", "tag")})
