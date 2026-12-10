"""research/cto_funnel.py -- Dec 10 (owner: run the pro capper's funnel on tonight's full slate, now and at 6:15).
For NBA, NHL, NCAAMB, NFL props not yet started: sharp books' no-vig chance vs the best retail price (price first),
the model's read on the same line (model and market must agree), injury report + team check, one play per game,
ranked by edge, at most 6 per league. Market prices, model reads and counts only."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import ev_board as EV          # noqa: E402
import injury_check as IC      # noqa: E402
import model_view as MV        # noqa: E402
import sports                  # noqa: E402

day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
api = os.environ.get("ODDS_API_KEY")
now = datetime.now(timezone.utc)
be = lambda p: (-p / (-p + 100)) if p < 0 else 100 / (p + 100)
print(f"FUNNEL run at {(now - timedelta(hours=5)).strftime('%H:%M')} ET for {day}")
for sk in ("NBA", "NHL", "NCAAMB", "NFL"):
    try:
        main_ = BBD.fetch_generic_offers(sk, day, api)
    except Exception as e:  # noqa: BLE001
        print(f"\n===== {sk}: offers failed {type(e).__name__}"); continue
    offers = [o for o in main_ if not o.get("commence_time") or
              datetime.fromisoformat(str(o["commence_time"]).replace("Z", "+00:00")) > now + timedelta(minutes=20)]
    names = {v: k for k, v in (sports.get(sk).market_map or {}).items()}
    reads = MV.latest_reads(sk, day)
    rows = EV.sharp_vs_retail(offers, sk, names, gap=0.0, min_retail=2)
    stats = {"offers": len(offers), "sharp-priced": len(rows), "price edge": 0, "model agrees": 0, "verified": 0}
    cands = []
    for r in rows:
        if not r.get("best_price"):
            continue
        edge = r["sharp"] - be(r["best_price"])
        if edge < 0.02:
            continue
        stats["price edge"] += 1
        rd = reads.get((MV.norm_name(r["player"]), r["market"]))
        if not rd or rd.get("chance") is None:
            continue
        same_line = abs(float(rd["line"]) - float(r["line"])) < 1e-6
        mch = rd["chance"] if str(rd.get("side")).lower() == str(r["side"]).lower() else 1 - rd["chance"]
        if not same_line:
            # model read at another line: only count it if the projection clearly sits on this side
            proj = float(rd["projection"])
            ok = (proj > float(r["line"])) if str(r["side"]).lower() == "over" else (proj < float(r["line"]))
            if not ok:
                continue
            mch = None
        elif mch < be(r["best_price"]) - 0.02:
            continue
        stats["model agrees"] += 1
        inj = IC.status(sk, r["player"]) if IC.covered(sk) else "no report (college)"
        if inj and inj != "no report (college)":
            st = str(inj).lower()
            if any(x in st for x in ("out", "doubt", "question")):
                continue
        stats["verified"] += 1
        cands.append({**r, "edge": edge, "mch": mch, "proj": rd.get("projection"), "team": rd.get("team"), "inj": inj,
                      "use": rd.get("use_tag")})
    cands.sort(key=lambda c: -c["edge"])
    seen, picks, passes = set(), [], []
    for c in cands:
        (passes if c["game"] in seen or len(picks) >= 6 else picks).append(c)
        seen.add(c["game"])
    print(f"\n===== {sk}: " + " -> ".join(f"{k} {v}" for k, v in stats.items()) + f" -> one per game, top {len(picks)}")
    for i, c in enumerate(picks, 1):
        print(f"  {i}. {c['player']} ({c['team']}) {c['market']} {c['side']} {c['line']} | {c['best_price']:+.0f} {c['best_book']} "
              f"(needs {be(c['best_price']):.1%}) | sharp {c['sharp']:.1%} model {('%.1f%%' % (100 * c['mch'])) if c['mch'] is not None else 'proj ' + str(c['proj'])} "
              f"| edge {c['edge']:+.1%} | {c['game']} {(datetime.fromisoformat(str(c['kickoff']).replace('Z','+00:00')) - timedelta(hours=5)).strftime('%I:%M %p') if c.get('kickoff') else ''} | inj {c['inj'] or 'clear'} | tag {c['use']}")
    for c in passes[:3]:
        print(f"  pass (same game or cap): {c['player']} {c['market']} {c['side']} {c['line']} edge {c['edge']:+.1%} | {c['game']}")
