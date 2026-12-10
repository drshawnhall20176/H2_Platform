"""research/cto_verify_dec10.py -- CTO step 4 for Dec 10: current prices on the singles candidates, injury report,
and the detail behind the PrizePicks legs (app line vs books' line, multiplier / goblin-demon tags). Market/model data."""
import os, sys, json
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import injury_check as IC      # noqa: E402
import model_view as MV        # noqa: E402
import pickem as PK            # noqa: E402
import sports                  # noqa: E402

api = os.environ.get("ODDS_API_KEY")
now = datetime.now(timezone.utc)
day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
print("NOW", now.isoformat())
want = {"NHL": [("Frederick Gaudreau", "player_shots_on_goal", 1.5), ("Steven Stamkos", "player_goals", 0.5),
                ("Mason McTavish", "player_points", 0.5), ("Tristan Luneau", "player_assists", 0.5),
                ("Kirill Kaprizov", "player_shots_on_goal", 2.5), ("John Carlson", "player_assists", 0.5)],
        "NBA": [("Tari Eason", "player_points", 8.5), ("Darius Garland", "player_points", 18.5),
                ("Jalen Green", "player_points", 12.5)]}
cache = {}
for sk, xs in want.items():
    main_ = BBD.fetch_generic_offers(sk, day, api)
    ids = tuple(sorted({o["event_id"] for o in main_ if o.get("event_id")}))
    offers = BBD.merge_offers(main_, BBD.fetch_pickem_extra_offers(sk, day, api, ids))
    cache[sk] = offers
    rd = MV.latest_reads(sk, day)
    for name, mk, line in xs:
        hits = [o for o in offers if MV.norm_name(o.get("player")) == MV.norm_name(name) and o.get("market") == mk
                and float(o.get("point") or -1) == line]
        for o in hits:
            print(f"PRICE {sk} {name} {mk} {line} | {o.get('away_team')} @ {o.get('home_team')} {o.get('commence_time')} "
                  f"| over {json.dumps(o.get('over'))} | under {json.dumps(o.get('under'))} "
                  f"| ex {json.dumps({k: v for k, v in (o.get('pickem') or {}).items() if k in ('novig', 'prophetx')})}")
        if not hits:
            print(f"PRICE {sk} {name} {mk} {line} | NOT POSTED NOW")
        lab = {v: k for k, v in (sports.get(sk).market_map or {}).items()}.get(mk)
        r = rd.get((MV.norm_name(name), lab)) or {}
        print(f"  READ game={r.get('game')} team={r.get('team')} opp={r.get('opp')} proj={r.get('projection')} "
              f"line={r.get('line')} side={r.get('side')} chance={r.get('chance')} ts={r.get('ts')} flags={r.get('flags')}")
        try:
            print(f"  INJURY {IC.status(sk, name)}")
        except Exception as e:  # noqa: BLE001
            print(f"  INJURY error {type(e).__name__}")
# pick'em detail: sample PrizePicks offers -- what the feed carries per entry
for sk in ("NBA", "NHL"):
    n = 0
    for o in cache[sk]:
        pp = (o.get("pickem") or {}).get("prizepicks")
        if not pp:
            continue
        others = sorted({float(x.get("point")) for x in cache[sk] if x.get("player") == o.get("player")
                         and x.get("market") == o.get("market") and (x.get("over") or {})})
        print(f"PP {sk} {o.get('player')} {o.get('market')} app_line {o.get('point')} | entry {json.dumps(pp)} "
              f"| book lines posted {others[:6]} | books over {json.dumps(o.get('over'))}")
        n += 1
        if n >= 12:
            break
