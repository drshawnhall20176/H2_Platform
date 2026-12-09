"""research/ncaamb_early_props.py -- Dec 9 (owner: top 3-4 player props per early NCAAMB game, for singles + a Pick6).
1) every NCAAMB game today with ET tip and whether the books posted props for it; 2) for games with props, the
platform's own Pick'em legs (DK Pick6, PrizePicks, Underdog) with model chance, books' no-vig chance at the app line,
and the injury/started flags; 3) sportsbook singles (best price) from today's reads. Public lines and model data only."""
import os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import pickem as PK  # noqa: E402

day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
api = os.environ.get("ODDS_API_KEY")
sb = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard",
                  params={"dates": day.replace("-", ""), "groups": 50, "limit": 400}, timeout=30).json()
main = BBD.fetch_generic_offers("NCAAMB", day, api)
posted = defaultdict(int)
for o in main:
    posted[f"{o.get('away_team')} @ {o.get('home_team')}"] += 1
print(f"ESPN games today: {len(sb.get('events', []))}; odds-feed games with player props: {len(posted)}")
for ev in sorted(sb.get("events", []), key=lambda e: e["date"]):
    et = (datetime.fromisoformat(ev["date"].replace("Z", "+00:00")) - timedelta(hours=5)).strftime("%I:%M %p")
    print(f"SLATE {et} ET  {ev['shortName']:<14} {ev['name']}  status={ev['status']['type']['description']}")
for g, n in sorted(posted.items()):
    t = next((o.get("commence_time") for o in main if f"{o.get('away_team')} @ {o.get('home_team')}" == g), "")
    print(f"PROPS {g} offers={n} tip={t}")

ids = tuple(sorted({o["event_id"] for o in main if o.get("event_id")}))
offers = BBD.merge_offers(main, BBD.fetch_pickem_extra_offers("NCAAMB", day, api, ids))
reads = BBD.load_slate_reads("NCAAMB", day, BBD.O.DEFAULT_BOOK)
try:
    import injury_check as IC
    inj = IC.report("NCAAMB")
except Exception as e:  # noqa: BLE001
    IC, inj = None, {}
    print("injury report failed", type(e).__name__)
for app in ("pick6", "prizepicks", "underdog"):
    legs = PK.legs(reads or {}, offers or [], app, "NCAAMB")
    for x in legs:
        PK.flag(x, None, inj.get(IC._norm(x["player"])) if IC else None)
    by = defaultdict(list)
    for x in legs:
        by[(x.get("kickoff") or "", x.get("game"))].append(x)
    print(f"\n######## {PK.APPS[app]['name']}: {len(legs)} legs")
    for (k, g), xs in sorted(by.items()):
        print(f"== {g} tip {k}")
        for x in sorted(xs, key=lambda x: -(x.get("_score") or x.get("chance") or 0))[:8]:
            print(f"   {x['player']:<24} {x.get('team') or '':<14} {x['market']:<12} {x['side']:<5} app {x['app_line']!s:>5} "
                  f"book {x.get('book_line')!s:>5} proj {x.get('projection')!s:>5} chance {x['chance']:.0%} "
                  f"books@app {x.get('books_over_at_app')!s:>6} basis {x.get('basis')} far {x.get('far')} "
                  f"flag {x.get('flag') or '-'}")
