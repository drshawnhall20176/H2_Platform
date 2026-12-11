"""research/nfl_final.py -- a public NFL final: 49ers @ Giants, week 13 (Dec 2026)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sports  # noqa: E402
eng = sports.get("NFL").engine
for g in eng.get_schedule(2026):
    s = str(g)
    if ("SF" in s and "NYG" in s) or ("49ers" in s and "Giants" in s):
        print("GAME", {k: g.get(k) for k in ("gameday", "week", "away_team", "home_team", "away_score", "home_score")})
