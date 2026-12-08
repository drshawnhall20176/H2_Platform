"""research/cto_sharp_scan.py -- CTO method step 3 (second opinion): for tonight's NBA + NFL props and game lines,
where the sharp books (exchanges, Pinnacle, FanDuel) disagree with retail, plus the exchanges' own no-vig chance.
Market data only."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import ev_board as EV          # noqa: E402
import sports                  # noqa: E402

day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
api = os.environ.get("ODDS_API_KEY")
now = datetime.now(timezone.utc)
for sk in ("NBA", "NHL", "NCAAMB"):
    main_ = BBD.fetch_generic_offers(sk, day, api)
    ids = tuple(sorted({o["event_id"] for o in main_ if o.get("event_id")}))
    offers = BBD.merge_offers(main_, BBD.fetch_pickem_extra_offers(sk, day, api, ids))
    offers = [o for o in offers if not o.get("commence_time") or
              datetime.fromisoformat(str(o["commence_time"]).replace("Z", "+00:00")) > now]
    names = {v: k for k, v in (sports.get(sk).market_map or {}).items()}
    games = sorted({(o.get("commence_time"), f"{o.get('away_team')} @ {o.get('home_team')}") for o in offers})
    print(f"\n===== {sk}: {len(offers)} offers not started; games:")
    for t, g in games:
        print("  ", t, g)
    print(f"--- {sk} sharp vs retail (gap >= 3 pts), top 45")
    for r in EV.sharp_vs_retail(offers, sk, names)[:45]:
        print(f"  {r['game']} | {r['player']} {r['market']} {r['side']} {r['line']} | sharp {r['sharp']:.1%} "
              f"retail {r['retail']:.1%} | best {r['best_price']:+.0f} {r['best_book']} ev {r['ev_at_best']:+.1%} "
              f"| {','.join(r['sharp_books'])}")
    print(f"--- {sk} +EV vs full-market fair (exchanges count), top 30")
    for r in EV.find(offers, sk, names, min_ev=0.03, exclude=EV.OFFSHORE)[:30]:
        print(f"  {r.get('game')} | {r['player']} {r['side']} {r['line']} {r['market']} | {r['price']:+.0f} {r['book']} "
              f"fair {r['fair']:.1%} ev {r['ev']:+.1%} books {r['n_books']}")
