"""research/nhl_reads_dec10.py -- model reads for two NHL points props (model data only)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_view as MV  # noqa: E402
rd = MV.latest_reads("NHL", "2026-12-10")
for p in ("mason mctavish", "adam fantilli", "vince dunn"):
    for (pl, mk), r in rd.items():
        if pl == MV.norm_name(p) and mk in ("Points", "Shots on Goal"):
            print("READ", p, mk, r.get("line"), r.get("side"), r.get("chance"), r.get("projection"))
