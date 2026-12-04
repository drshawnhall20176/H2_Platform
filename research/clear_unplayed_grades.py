"""Dec 4: clear only the grades on games not played yet (NBA / NHL / WNBA); report the rest by ET day."""
import os
import sys
from datetime import datetime, timedelta, timezone

import pytz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intl_picks as IP  # noqa: E402
import model_store as MS  # noqa: E402

now = datetime.now(timezone.utc)
ET = pytz.timezone("US/Eastern")
for lg in IP.PRO_LEAGUES:
    res = MS.load_results(lg)
    for p in MS.load_game_picks(lg):
        if p.get("final_home") is None:
            continue
        ko = datetime.fromisoformat(str(p["kickoff"]).replace("Z", "+00:00"))
        if ko > now - timedelta(hours=IP.GRADE_AFTER_H):
            ok = MS.ungrade_game_pick(lg, p["game_id"])
            print(f"CLEARED {lg} {p.get('away')} @ {p.get('home')} {p['kickoff']} -> {ok}")
    for when, away, home in (("2026-11-12T03:10", "Thunder", "Trail Blazers"), ("2026-11-18T01:10", "Trail Blazers", "Timberwolves"),
                             ("2026-11-29T00:10", "Jets", "Devils"), ("2026-11-29T03:10", "Oilers", "Kraken")):
        k = datetime.fromisoformat(when + ":00+00:00")
        for g in res:
            if (away in g["away_team"] or away in g["home_team"]) and (home in g["home_team"] or home in g["away_team"]) \
                    and abs((datetime.fromisoformat(str(g["date"])[:10]).date() - k.astimezone(ET).date()).days) <= 3:
                print(f"  {lg} {when} ET day {k.astimezone(ET).date()}: result filed {g['date']} "
                      f"{g['away_team']} {g['away_points']} @ {g['home_team']} {g['home_points']}")
