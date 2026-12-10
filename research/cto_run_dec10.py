"""research/cto_run_dec10.py -- CTO method steps 1-4 for Dec 10: platform card, model reads, pick'em legs, sharp
no-vig vs best retail price, the 3-part model check, and verification (team on read, injury report, start time) for
survivors. Prints market prices, model reads and counts only."""
import os, sys, json
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import ev_board as EV          # noqa: E402
import injury_check as IC      # noqa: E402
import model_store as MS       # noqa: E402
import model_view as MV        # noqa: E402
import pickem as PK            # noqa: E402
import sports                  # noqa: E402
import todays_best as TB       # noqa: E402

api = os.environ.get("ODDS_API_KEY")
now = datetime.now(timezone.utc)
day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
cut = now + timedelta(minutes=50)            # eligible: starts 30+ min after submission (20 min slack for this run)
morning = day
NOT_BET = set(EV.OFFSHORE) | {"novig", "prophetx", "pinnacle"}
SPORTS = ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF")
BE6 = {a: (1 / PK.APPS[a]["power"][6]) ** (1 / 6) for a in ("prizepicks", "pick6")}
print("DAY", day, "NOW", now.isoformat(), "6-leg break-even", {a: round(v, 4) for a, v in BE6.items()})


def ts(x):
    try:
        return datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return None


cands, pk_legs = [], {"prizepicks": [], "pick6": []}
for sk in SPORTS:
    try:
        spec = sports.get(sk)
    except Exception as e:  # noqa: BLE001
        print(f"===== {sk}: no sport spec ({type(e).__name__})")
        continue
    # --- step 1: platform card
    try:
        rows = TB.winner_rows(day, leagues=[sk]) or []
    except Exception as e:  # noqa: BLE001
        rows = []
        print(f"  CARD error {type(e).__name__}: {e}")
    print(f"\n===== {sk} card: {len(rows)} rows")
    for r in rows[:20]:
        print("  CARD", {k: r.get(k) for k in ("game", "player", "market", "side", "line", "price", "book", "chance",
                                                 "use", "tag", "type", "record", "kickoff") if r.get(k) not in (None, "")})
    try:
        rev = MS.load_daily_review(sk, morning) or {}
        for n in (rev.get("notes") or [])[:12]:
            if "PROJ vs LINE" in n or "line" in n.lower():
                print("  REVIEW", n[:260])
    except Exception as e:  # noqa: BLE001
        print(f"  REVIEW error {type(e).__name__}")
    reads = MV.latest_reads(sk, day)
    mm = spec.market_map or {}
    if reads:
        r0 = next(iter(reads.values()))
        print("  READ KEYS", sorted(r0.keys()))
        print("  READ MARKETS", sorted({str(r.get("market")) for r in reads.values()})[:40])
        print("  MAP", dict(list(mm.items())[:40]))
    if rows:
        print("  CARD KEYS", sorted(rows[0].keys()))
    combo = {"PRA": "player_points_rebounds_assists", "PR": "player_points_rebounds", "PA": "player_points_assists",
             "RA": "player_rebounds_assists"}
    for r in reads.values():
        if not r.get("market_key"):
            r["market_key"] = mm.get(r.get("market")) or combo.get(r.get("market")) or MV.market_of(r.get("market"))
    by_mk = {}
    for r in reads.values():
        if r.get("player") and r.get("market_key"):
            by_mk[(MV.norm_name(r["player"]), r["market_key"])] = r
    print(f"  READS {len(reads)}")
    # --- offers
    try:
        main_ = BBD.fetch_generic_offers(sk, day, api)
        ids = tuple(sorted({o["event_id"] for o in main_ if o.get("event_id")}))
        offers = BBD.merge_offers(main_, BBD.fetch_pickem_extra_offers(sk, day, api, ids))
    except Exception as e:  # noqa: BLE001
        print(f"  OFFERS error {type(e).__name__}: {e}")
        continue
    offers = [o for o in offers if ts(o.get("commence_time")) and ts(o["commence_time"]) > cut]
    names = {v: k for k, v in (spec.market_map or {}).items()}
    games = sorted({(o.get("commence_time"), f"{o.get('away_team')} @ {o.get('home_team')}") for o in offers})
    print(f"  OFFERS {len(offers)} eligible; games {len(games)}")
    for t, g in games:
        print("    GAME", t, g)
    # --- step 1b: pick'em legs
    for app in ("prizepicks", "pick6"):
        try:
            L = PK.legs(reads, offers, app, sk)
        except Exception as e:  # noqa: BLE001
            print(f"  LEGS {app} error {type(e).__name__}: {e}")
            continue
        good = [x for x in L if x["basis"] == "books" and x.get("books_over_at_app") is not None]
        rk = {(MV.norm_name(r.get("player")), r.get("market_key")): r for r in reads.values()}
        for x in good:
            pb = x["books_over_at_app"] if x["side"] == "More" else 1 - x["books_over_at_app"]
            L0 = float(x["app_line"])
            if abs(L0 - round(L0)) < 1e-6:          # whole-number line: a tie is a push (pick removed), not a win
                rd_ = rk.get((MV.norm_name(x["player"]), x["market_key"]))
                try:
                    hi = PK.books_chance_at(rd_, x["book_line"], x["book_over"], L0 + 0.5)   # P(>= L+1)
                    lo = PK.books_chance_at(rd_, x["book_line"], x["book_over"], L0 - 0.5)   # P(>= L)
                    push = max(0.0, lo - hi)
                    win = hi if x["side"] == "More" else 1 - lo
                    pb = win / (1 - push) if push < 1 else 0.0
                except Exception:  # noqa: BLE001
                    pb = 0.0
            x["books_side"] = pb
            if pb > BE6[app] and not x.get("far"):
                pk_legs[app].append(x)
        print(f"  LEGS {app}: {len(L)} total, {len(good)} books-checked, "
              f"{sum(1 for x in good if x['books_side'] > BE6[app] and not x.get('far'))} above 6-leg BE")
    # --- steps 2+3: sharp no-vig vs best bettable price, joined to the model
    nsharp = 0
    for off in offers:
        tw = EV.two_way(off)
        sharp = {b: v for b, v in tw.items() if b in EV.SHARP}
        if not sharp:
            continue
        fo = EV.fair_over(sharp)
        if not fo:
            continue
        nsharp += 1
        p_sh_over = fo[0]
        mk = off.get("market")
        read = by_mk.get((MV.norm_name(off.get("player")), mk))
        for side in ("Over", "Under"):
            pr = {b: p for b, p in (off.get("over" if side == "Over" else "under") or {}).items() if b not in NOT_BET}
            pr = {b: p for b, p in pr.items() if EV._dec(p)}
            if not pr:
                continue
            bb = max(pr, key=lambda b: EV._dec(pr[b]))
            be = 1 / EV._dec(pr[bb])
            sh = p_sh_over if side == "Over" else 1 - p_sh_over
            if sh - be < 0.02:
                continue
            pm = None
            if read and read.get("chance") is not None and abs(float(read["line"]) - float(off["point"])) < 1e-6:
                rs = "Over" if read.get("side") in ("Over", "Yes") else "Under" if read.get("side") == "Under" else None
                if rs:
                    pm = float(read["chance"]) if rs == side else 1 - float(read["chance"])
            c = {"sport": sk, "player": off.get("player"), "market_key": mk, "market": names.get(mk, mk),
                 "line": off.get("point"), "side": side, "sharp": sh, "sharp_books": sorted(sharp), "be": be,
                 "price": int(float(pr[bb])), "book": bb, "edge": sh - be, "model": pm,
                 "proj": read and read.get("projection"), "p_model": read and read.get("p_model"), "read_line": read and read.get("line"),
                 "team": read and (read.get("team_name") or read.get("team")), "opp": read and read.get("opp"),
                 "read_game": read and read.get("game"), "read_ts": read and read.get("ts"),
                 "game": f"{off.get('away_team')} @ {off.get('home_team')}", "kickoff": off.get("commence_time"),
                 "all": {b: p for b, p in (off.get("over" if side == "Over" else "under") or {}).items()}}
            c["qual"] = pm is not None and pm > 0.5 and pm >= be - 0.02
            cands.append(c)
    print(f"  SHARP-priced offers {nsharp}")

cands.sort(key=lambda c: -c["edge"])
print("\n===== STEP 3: sharp edge >= 2 pts (all), top 60")
for c in cands[:60]:
    m = ("no read" if not c["proj"] else f"read at other line {c['read_line']}") if c["model"] is None else \
        f"model {c['model']:.1%} proj {c['proj']} p_model {c['p_model']}"
    print(f"  {'QUAL' if c['qual'] else 'fail'} {c['sport']} {c['game']} | {c['player']} {c['market']} {c['side']} "
          f"{c['line']} | sharp {c['sharp']:.1%} ({','.join(c['sharp_books'])}) | best {c['price']:+d} {c['book']} "
          f"BE {c['be']:.1%} edge {c['edge']:+.1%} | {m}")
print("\n===== STEP 4: verify qualifiers")
for c in [c for c in cands if c["qual"]]:
    g = c["game"]
    on_team = c["team"] and any(str(c["team"]).lower() in g.lower() or g.lower().find(w) >= 0
                               for w in str(c["team"]).lower().split()[-1:])
    try:
        inj = IC.status(c["sport"], c["player"]) if c["sport"] not in ("NCAAMB", "NCAAF") else "college: no report"
    except Exception as e:  # noqa: BLE001
        inj = f"error {type(e).__name__}"
    print(f"  VERIFY {c['sport']} {c['player']} {c['market']} {c['side']} {c['line']} | read team={c['team']} "
          f"opp={c['opp']} read_game={c['read_game']} on_game={bool(on_team)} | injury={inj} | kickoff {c['kickoff']} "
          f"| read ts {c['read_ts']} read line {c['read_line']} | books {json.dumps(c['all'])}")
print("\n===== PICK'EM legs above 6-leg break-even (books no-vig at app line)")
for app, xs in pk_legs.items():
    xs.sort(key=lambda x: -(x["books_side"] - BE6[app]))
    gs = []
    for x in xs:
        tag = "" if x.get("game") not in gs else " (same game)"
        gs.append(x.get("game"))
        print(f"  {app} {x['sport']} {x['game']} | {x['player']} {x['market']} {x['side']} {x['app_line']} | bookline {x['book_line']} books "
              f"{x['books_side']:.1%} (BE {BE6[app]:.1%}) blended {x['chance']:.1%} | kick {x['kickoff']}{tag}")
    print(f"  {app}: distinct games {len(set(gs))}")
