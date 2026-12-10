"""research/cto_pickem_exact_dec10.py -- CTO step 5 pick'em check for Dec 10: for every PrizePicks / Pick6 line, the
books' no-vig chance at THAT exact line (books that post the same number; exchanges count), versus the app's 6-leg
break-even. Whole-number lines skipped (a tie is a push). Market data only."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import ev_board as EV          # noqa: E402
import model_view as MV        # noqa: E402
import pickem as PK            # noqa: E402

api = os.environ.get("ODDS_API_KEY")
now = datetime.now(timezone.utc)
day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
cut = now + timedelta(minutes=45)
BE6 = {a: (1 / PK.APPS[a]["power"][6]) ** (1 / 6) for a in ("prizepicks", "pick6")}
print("NOW", now.isoformat(), BE6)
legs = {a: [] for a in BE6}
for sk in ("NBA", "NHL", "NFL", "NCAAMB"):
    main_ = BBD.fetch_generic_offers(sk, day, api)
    ids = tuple(sorted({o["event_id"] for o in main_ if o.get("event_id")}))
    offers = BBD.merge_offers(main_, BBD.fetch_pickem_extra_offers(sk, day, api, ids))
    for o in offers:
        t = o.get("commence_time")
        if not t or datetime.fromisoformat(str(t).replace("Z", "+00:00")) < cut:
            continue
        pt = float(o.get("point") or 0)
        if abs(pt - round(pt)) < 1e-6:
            continue
        tw = {b: v for b, v in EV.two_way(o).items() if b not in EV.OFFSHORE}
        if len(tw) < 2:
            continue
        fo = EV.fair_over(tw)
        if not fo:
            continue
        for app in BE6:
            e = (o.get("pickem") or {}).get(app) or {}
            for pside in ("over", "under"):
                if pside not in e:
                    continue
                ch = fo[0] if pside == "over" else 1 - fo[0]
                if ch > BE6[app]:
                    legs[app].append((ch, sk, f"{o.get('away_team')} @ {o.get('home_team')}", o.get("player"),
                                      o.get("market"), "More" if pside == "over" else "Less", pt, t, len(tw)))
for app, xs in legs.items():
    xs.sort(key=lambda x: -x[0])
    games = {}
    for x in xs:
        games.setdefault(x[2], x)
    print(f"===== {app}: {len(xs)} legs above {BE6[app]:.1%}, distinct games {len(games)}")
    for x in sorted(games.values(), key=lambda x: -x[0])[:12]:
        print(f"  {x[1]} {x[2]} | {x[3]} {x[4]} {x[5]} {x[6]} | books {x[0]:.1%} ({x[8]} books) | {x[7]}")
