"""research/cto_verify_dec9.py -- CTO step 5 (verify) for Dec 9: tip times, every book's current price on the two
candidates, the player's team on the platform's read, and the NHL injury report. Public market/model data only."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import injury_check as IC  # noqa: E402
import model_view as MV  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
offers = BBD.fetch_generic_offers("NHL", day, os.environ.get("ODDS_API_KEY"))
rd = MV.latest_reads("NHL", day)
print("KEYS", sorted(offers[0].keys()))
for o in offers:
    if "Paul" in str(o) and "Nick" in str(o) or "Hischier" in str(o):
        print("RAW", {k: o.get(k) for k in o if k not in ("raw",)})
for name, mk, line in (("Nick Paul", "player_shots_on_goal", 1.5), ("Nico Hischier", "player_shots_on_goal", 2.5),
                       ("Luca Cagnoni", "player_shots_on_goal", 1.5)):
    xs = [o for o in offers if o.get("player") == name and o.get("market_key") == mk and float(o.get("line") or -1) == line]
    for o in xs[:1]:
        print(f"GAME {name}: {o.get('away_team')} @ {o.get('home_team')} commence {o.get('commence_time')}")
    for o in sorted(xs, key=lambda o: (o.get("side") or "", o.get("book") or "")):
        print(f"  PRICE {name} {o.get('side')} {line} {o.get('book')} {o.get('price')}")
    r = rd.get((name.lower(), "Shots on Goal")) or {}
    print(f"  READ team={r.get('team')} opp={r.get('opp')} side={r.get('side')} chance={r.get('chance')} proj={r.get('projection')}")
    print(f"  INJURY {IC.status('NHL', name)}")
