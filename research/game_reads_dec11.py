"""Model reads (saved board) for one NBA game tonight -- model data only."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.getcwd())
import model_view as MV  # noqa: E402

day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
reads = MV.latest_reads("NBA", day)
n = 0
for (p, m), s in sorted(reads.items()):
    g = str(s.get("game") or "")
    if "Spurs" in g and "Celtics" in g:
        n += 1
        print(f"READ {s.get('player')} | {m} | line {s.get('line')} | side {s.get('side')} | chance {s.get('chance')} "
              f"| proj {s.get('projection')} | raw {s.get('projection_raw')} | ts {str(s.get('ts'))[11:16]}")
print("COUNT", n, "of", len(reads))
