"""research/probe_def_longshots.py -- NFL defensive long shots today: reads, quotes, rungs before and after filters."""
import os
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pytz
    import best_bets_data as BBD
    import book_menu as BM
    import long_shots as LS
    import odds_api as O
    import position_lines as PL
    import props_engine as PE
    import sports
    key = os.environ["ODDS_API_KEY"]
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    sp = sports.get("NFL")
    _, meta = sp.engine.build_slate(day)
    offers = BBD.recent_offers("NFL", day, key)
    reads = BBD.slate_reads_for("NFL", day, meta, offers, "draftkings") or {}
    print("reads by market:", dict(Counter(r.get("market") for r in reads.values()).most_common()))
    evs = O.fetch_events_all(key, sport=sp.odds_sport_key)
    defk = ["player_sacks_alternate", "player_solo_tackles_alternate", "player_tackles_assists_alternate"]
    allrows = []
    def _today(m):
        d = sports.game_dt(m.get("game_date"))
        return d.strftime("%Y-%m-%d") == day if d else str(m.get("game_date") or day)[:10] == day
    for g in [m for m in meta if _today(m)][:5]:
        ev = PL.match_event(evs, g["home_name"], g["away_name"])
        if not ev:
            continue
        res = BM.fetch_menu(key, sp.odds_sport_key, [ev["id"]], defk, "draftkings",
                            feed_by_event={ev["id"]: ev.get("_feed") or sp.odds_sport_key})
        q = res.get("quotes") or []
        rows = LS.finder({k: v for k, v in reads.items() if v.get("game") == g["label"]}, q, PE.norm_name, PE.prob_over,
                         sport="NFL")
        print(g["label"], "quotes", Counter(x.get("market") for x in q), "rungs", len(rows),
              "value +400:", sum(1 for r in rows if r["Price"] >= 400 and r["EV per $1"] > 0))
        allrows += rows
    for r in sorted(allrows, key=lambda r: -r["EV per $1"])[:12]:
        print("  ", r["pick"], r["Price"], round(r["Honest chance"], 3), round(r["Book says"], 3), round(r["EV per $1"], 2),
              r["Flags"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
