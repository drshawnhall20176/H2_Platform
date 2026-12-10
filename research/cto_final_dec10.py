"""research/cto_final_dec10.py -- CTO step 4 final check for Dec 10: current prices on the two singles, current
PrizePicks line on the six entry legs, the read's game/team, and the injury report. Market/model data only."""
import os, sys, json
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import injury_check as IC      # noqa: E402
import model_view as MV        # noqa: E402

api = os.environ.get("ODDS_API_KEY")
now = datetime.now(timezone.utc)
day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
print("NOW", now.isoformat())
want = {"NHL": [("Mason McTavish", "player_points", "Points"), ("Adam Fantilli", "player_points", "Points"),
                ("Morgan Barron", "player_points", "Points")],
        "NBA": [("Oso Ighodaro", "player_points", "Points"), ("Moussa Diabate", "player_points_assists", "PA"),
                ("Kris Dunn", "player_points_rebounds_assists", "PRA"), ("Keegan Murray", "player_points", "Points")],
        "NFL": [("Tai Felton", "player_reception_yds", "Receiving Yards")]}
for sk, xs in want.items():
    main_ = BBD.fetch_generic_offers(sk, day, api)
    ids = tuple(sorted({o["event_id"] for o in main_ if o.get("event_id")}))
    offers = BBD.merge_offers(main_, BBD.fetch_pickem_extra_offers(sk, day, api, ids))
    rd = MV.latest_reads(sk, day)
    for name, mk, lab in xs:
        hits = [o for o in offers if MV.norm_name(o.get("player")) == MV.norm_name(name) and o.get("market") == mk]
        for o in sorted(hits, key=lambda o: float(o.get("point") or 0)):
            pp = (o.get("pickem") or {}).get("prizepicks")
            ex = {k: v for k, v in (o.get("pickem") or {}).items() if k in ("novig", "prophetx")}
            if not (o.get("over") or pp or ex):
                continue
            print(f"LINE {sk} {name} {mk} {o.get('point')} | {o.get('away_team')} @ {o.get('home_team')} "
                  f"{o.get('commence_time')} | over {json.dumps(o.get('over'))} | under {json.dumps(o.get('under'))} "
                  f"| PP {json.dumps(pp)} | ex {json.dumps(ex)}")
        r = rd.get((MV.norm_name(name), lab)) or {}
        print(f"  READ game={r.get('game')} team={r.get('team')} line={r.get('line')} side={r.get('side')} "
              f"chance={r.get('chance')} kickoff={r.get('kickoff')} flags={r.get('flags')}")
        try:
            print(f"  INJURY {IC.status(sk, name)}")
        except Exception as e:  # noqa: BLE001
            print(f"  INJURY error {type(e).__name__}")
