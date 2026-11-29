"""research/ev_probe.py -- Price Edge rows and raw prices for a few players (Nov 29). Public prices and model reads."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WHO = ("yves missi", "dyson daniels", "draymond green")


def main() -> int:
    from datetime import datetime
    import pytz
    import best_bets_data as BBD
    import ev_board as EV
    import props_engine as PE
    import sports
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    api = BBD.get_odds_api_key()
    main = BBD.fetch_generic_offers("NBA", day, api)
    ids = tuple(sorted({o["event_id"] for o in main if o.get("event_id")}))
    offers = BBD.merge_offers(main, BBD.fetch_pickem_extra_offers("NBA", day, api, ids))
    names = {v: k for k, v in sports.get("NBA").market_map.items()}
    rows = EV.find(offers, "NBA", names)
    reads = BBD.slate_reads_for("NBA", day, None, offers, BBD.O.DEFAULT_BOOK) if False else BBD.load_slate_reads("NBA", day, BBD.O.DEFAULT_BOOK) or {}
    by = {(PE.norm_name(rd.get("player") or ""), mk): rd for (_p, mk), rd in reads.items()}
    for w in WHO:
        print(f"===== {w}")
        for r in rows:
            if PE.norm_name(r["player"]).lower() == w:
                print(f"  ROW {r['side']} {r['line']} {r['market']} @ {r['book']} {r['price']:+.0f} fair {r['fair']:.3f} "
                      f"ev {r['ev']:+.3f} books {r['n_books']} stale {r['stale']}")
        for o in offers:
            if PE.norm_name(o.get("player") or "").lower() != w:
                continue
            tw = EV.two_way(o)
            ex = {b: ((v.get('over') or {}).get('price'), (v.get('under') or {}).get('price')) for b, v in (o.get('pickem') or {}).items()}
            print(f"  OFFER {o['market']} {o['point']}: two-way {tw} | pickem {ex}")
        for (n, mk), rd in by.items():
            if n.lower() == w:
                print(f"  READ {mk}: line {rd.get('line')} proj {rd.get('projection')} p_final {rd.get('p_final')} "
                      f"side {rd.get('side')} out {rd.get('out')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
