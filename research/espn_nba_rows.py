"""research/espn_nba_rows.py -- Dec 9: the last 7 days of NBA graded reads (ESPN-graded) as compact rows, so they can be
compared with the NBA's own box scores in a browser the NBA doesn't block. Public stats and model reads only."""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily_review as DR  # noqa: E402
DAYS = [(date.today() - timedelta(days=i)).isoformat() for i in range(1, 8)]
seen = set()
for d, rows in DR.grade_dates("NBA", DAYS).items():
    for r in rows:
        if r.get("actual") is None or r.get("line") is None:
            continue
        k = (d, r.get("player"), r.get("market"), r.get("line"), r.get("side"))
        if k in seen:
            continue
        seen.add(k)
        print(f"ESPNROW {d}|{r.get('player')}|{r.get('market')}|{r.get('line')}|{r.get('side')}|{r.get('actual')}")
