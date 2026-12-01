"""Read-only: FanDuel prices vs the market's fair price, games not started (market data only)."""
import os, sys
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import best_bets_data as BBD, ev_board as EV, props_engine as PE, sports
ET = pytz.timezone("US/Eastern"); day = datetime.now(ET).strftime("%Y-%m-%d"); now = datetime.now(timezone.utc)
api = os.environ.get("ODDS_API_KEY")
def started(k):
    try: return datetime.fromisoformat(str(k).replace("Z", "+00:00")) <= now
    except Exception: return True
for sp in ("NBA", "NHL", "NFL"):
    print(f"\n===== {sp} =====", flush=True)
    try:
        main = BBD.fetch_generic_offers(sp, day, api)
        ids = tuple(sorted({o["event_id"] for o in main if o.get("event_id")}))
        offers = BBD.merge_offers(main, BBD.fetch_pickem_extra_offers(sp, day, api, ids))
        names = {v: k for k, v in (sports.get(sp).market_map or {}).items()}
        rows = [r for r in EV.find(offers, sp, names, min_ev=-0.02, books=["fanduel"]) if not started(r.get("kickoff")) and not r["stale"]]
        rows = [r for r in rows if r["n_books"] >= 4]
        reads = {}
        try: reads = BBD.load_slate_reads(sp, day, BBD.O.DEFAULT_BOOK) or {}
        except Exception: pass
        by = {(PE.norm_name(rd.get("player") or ""), mk): rd for (_p, mk), rd in reads.items()}
        print(f"FanDuel rows (4+ books, not started): {len(rows)}")
        for r in rows[:20]:
            rd = by.get((PE.norm_name(r["player"] or ""), r["market_key"]))
            m = None
            if rd and rd.get("p_final") is not None and rd.get("line") is not None and float(rd["line"]) == float(r["line"]):
                p = float(rd["p_final"]); m = p if r["side"] == "Over" else 1 - p
            print(f"  {r['player']} {r['side']} {r['line']} {r['market']} {r['price']:+.0f} fair {r['fair']:.1%} edge {r['ev']:+.1%} books {r['n_books']} model {'-' if m is None else f'{m:.1%}'} | {r['game']} {r['kickoff']}")
    except Exception as e:
        print("  ERR", type(e).__name__, e)
