"""research/cf_show.py -- today's Capper Filter runs (plays and counts; market/model data only)."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import capper_filter as CF  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
for r in CF.runs(day):
    print("RUN", r["label"], r["at"])
    for sk, res in r["leagues"].items():
        for p in res.get("picks") or []:
            ko = (datetime.fromisoformat(str(p["kickoff"]).replace("Z", "+00:00")) - timedelta(hours=5)).strftime("%I:%M %p")
            print(f"  PLAY {sk} {p['player']} {p['side']} {p['line']} {p['market']} {p['price']:+d} {p['book']} | needs {p['break_even']:.1%} sharp {p['sharp']:.1%} model {p['model']} | edge {p['edge']:+.1%} | {p['game']} {ko}")
