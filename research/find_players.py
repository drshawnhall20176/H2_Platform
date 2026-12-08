"""research/find_players.py -- Dec 8: tonight's game for a few NCAAMB players (from the board reads; model data only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_view as MV  # noqa: E402

names = ("mercy miller", "drew fielder", "amari allen", "dedan thomas jr.", "dedan thomas", "aden holloway")
rd = MV.latest_reads("NCAAMB", "2026-12-08")
seen = set()
for (p, m), r in rd.items():
    if p in names and p not in seen:
        seen.add(p)
        print("FOUND", p, {k: r.get(k) for k in ("team", "game", "opp", "player")})
print("MISSING", [n for n in names if n not in seen])
