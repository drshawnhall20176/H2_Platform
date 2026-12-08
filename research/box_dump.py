"""research/box_dump.py -- every player's box score for one day (public game data, all players)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sports  # noqa: E402

DAY = "2026-12-07"
for sk in ("NBA", "NHL", "NFL"):
    eng = sports.get(sk).engine
    res = eng.get_player_results(DAY) or {}
    print(f"\n===== {sk}: {len(res)} players")
    for k, v in sorted(res.items(), key=lambda kv: str(kv[1].get('name') if isinstance(kv[1], dict) else kv[0])):
        print("R", json.dumps({"k": str(k), "v": v}, default=str)[:400])
