"""Read-only: tonight's strongest singles across the boards (market data only, no bets)."""
import os, sys
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import best_bets_data as BBD, ev_board as EV, todays_best as TB, props_money as PMS, props_engine as PE, sports
ET = pytz.timezone("US/Eastern"); day = datetime.now(ET).strftime("%Y-%m-%d"); now = datetime.now(timezone.utc)
api = os.environ.get("ODDS_API_KEY")
def started(k):
    try: return datetime.fromisoformat(str(k).replace("Z", "+00:00")) <= now
    except Exception: return False
for sp in ("NBA", "NHL", "NFL"):
    print(f"\n===== {sp} =====", flush=True)
    try:
        main = BBD.fetch_generic_offers(sp, day, api)
        ids = tuple(sorted({o["event_id"] for o in main if o.get("event_id")}))
        offers = BBD.merge_offers(main, BBD.fetch_pickem_extra_offers(sp, day, api, ids))
        names = {v: k for k, v in (sports.get(sp).market_map or {}).items()}
        rows = [r for r in EV.find(offers, sp, names, exclude=EV.EXCHANGES + EV.OFFSHORE) if not started(r.get("kickoff")) and not r["stale"]]
        reads = BBD.load_slate_reads(sp, day, BBD.O.DEFAULT_BOOK) or {}
        by = {(PE.norm_name(rd.get("player") or ""), mk): rd for (_p, mk), rd in reads.items()}
        print(f"Best prices (licensed, not stale): {len(rows)}")
        for r in rows[:15]:
            rd = by.get((PE.norm_name(r["player"] or ""), r["market_key"]))
            m = None
            if rd and rd.get("p_final") is not None and rd.get("line") is not None and float(rd["line"]) == float(r["line"]):
                p = float(rd["p_final"]); m = p if r["side"] == "Over" else 1 - p
            print(f"  {r['player']} {r['side']} {r['line']} {r['market']} {r['price']:+.0f} @{r['book']} fair {r['fair']:.1%} edge {r['ev']:+.1%} books {r['n_books']} model {'-' if m is None else f'{m:.1%}'} | {r['game']} {r['kickoff']}")
    except Exception as e:
        print("  best prices ERR", type(e).__name__, e)
    allp = TB.load_all_props(sp, day)
    cand = []
    for r in allp:
        e, pr = r.get("earned"), r.get("price")
        if e is None or pr is None or r.get("pickem_only"):
            continue
        need = PMS.needed(pr)
        if need is None: continue
        vals = [v for v in (r.get("values") or []) if v is not None][:5]
        k = None
        try:
            import player_card as PC
            if len(vals) >= 5 and r.get("line") is not None: k = sum(PC.cleared(v, float(r["line"]), r.get("side")) for v in vals)
        except Exception: pass
        cand.append((e - need, r, need, k))
    cand.sort(key=lambda x: -x[0])
    print(f"Earned picks: {len(allp)} rows; top by earned minus break-even:")
    for gap, r, need, k in cand[:12]:
        print(f"  {r.get('pick')} {float(r['price']):+.0f} @{r.get('book')} earned {r['earned']:.1%} need {need:.1%} gap {gap:+.1%} L5 {k}/5 use {r.get('use')} money {r.get('money')} | {r.get('game')} {r.get('time')}")
