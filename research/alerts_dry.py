"""research/alerts_dry.py -- alerts and who-gains on today's real data, nothing sent or claimed (Nov 29)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    from datetime import datetime
    import pytz
    import alerts as AL
    import best_bets_data as BBD
    import injury_check as IC
    import who_benefits as WB
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    for sp in ("NBA", "NFL", "NHL", "NCAAMB"):
        offs = BBD.saved_offers(sp, day, max_age_min=90)
        print(sp, "saved offers (<=90 min):", None if offs is None else len(offs))
        if offs:
            rows = AL.edge_alerts(sp, day, offs, datetime.now(pytz.utc))
            print("   edges that would alert:", len(rows))
            for r in rows[:4]:
                print("   ", AL.edge_line(r))
    ents = [e for e in IC.parse(IC._get_json("NBA")) if e["status"] == "out"]
    print("NBA out now:", len(ents))
    for e in ents[:3]:
        g = WB.for_absence("NBA", e["name"], e.get("abbr"))
        print("  ", AL.out_line("NBA", e, g))
    sent = []
    AL._send = lambda text, post=None: sent.append(text) or "dry"
    store = {}
    r = AL.run(day, claim=lambda items: len(items), get=lambda k, d=None: store.get(k, d),
               put=lambda k, v: store.__setitem__(k, v),
               offers_for=lambda sp: BBD.saved_offers(sp, day, max_age_min=90) or [])
    print("dry run:", r)
    print(sent[0][:1500] if sent else "(nothing)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
