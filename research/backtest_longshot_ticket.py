"""
research/backtest_longshot_ticket.py -- the daily long-shot ticket (longshot_ticket.build) on past days (Nov 28).

For each past day: the saved scan (long_shots_scan KEY) graded from the box scores, or, when it's gone, the day
rebuilt from the saved reads and archived alternate prices (long_shots_scan.rebuild_past, already graded). Build the
ticket with today's rules, grade every leg, and count: tickets that hit, units at one unit a ticket, legs hit vs the
model's expected, and the same for each leg as a single (one unit each at its price). Model picks only.
"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import long_shots_scan as LSS
import longshot_ticket as LT
import model_store as MS

RANGES = {"NBA": (date(2026, 10, 30), date(2026, 11, 27)),
          "NFL": (date(2026, 9, 10), date(2026, 11, 27)),
          "NCAAF": (date(2026, 9, 1), date(2026, 11, 27))}


def rows_for(sport, day):
    saved = MS.get_setting(LSS.KEY.format(sport=sport, date=day))
    if saved and saved.get("rows"):
        return LSS.grade_saved(saved["rows"], sport, day), "saved"
    reb = LSS.rebuild_past(sport, day)
    return reb.get("rows") or [], "rebuilt"


def main():
    for sport, (a, b) in RANGES.items():
        tickets, singles_units, singles_n, singles_hit = [], 0.0, 0, 0
        d = a
        while d <= b:
            day = d.isoformat()
            d += timedelta(days=1)
            if sport in ("NFL", "NCAAF") and date.fromisoformat(day).weekday() not in (3, 4, 5, 6, 0):
                continue
            try:
                rows, src = rows_for(sport, day)
            except Exception as exc:                            # noqa: BLE001
                print(sport, day, "error", type(exc).__name__, exc)
                continue
            if not rows:
                continue
            t = LT.build(rows)
            if not t:
                print(f"{sport} {day} ({src}): no ticket ({len(rows)} value rungs)")
                continue
            legs = t["legs"]
            t["result"] = LT.result_of(legs)
            tickets.append(t)
            for leg in legs:
                if leg.get("Hit") in ("✅", "❌"):
                    singles_n += 1
                    if leg["Hit"] == "✅":
                        singles_hit += 1
                        singles_units += LT.dec(leg["Price"]) - 1
                    else:
                        singles_units -= 1
            marks = " ".join(f"{l.get('pick')} {float(l['Price']):+.0f} {l['Honest chance']:.0%} {l.get('Hit') or '?'}"
                             for l in legs)
            print(f"{sport} {day} ({src}) {t['american']:+,d} model {LT.one_in(t['model_p'])}: {t['result'] or 'open'} | {marks}")
        rec = LT.record(tickets)
        print(f"=== {sport}: {rec['n']} graded tickets, {rec['won']} hit, {rec['units']:+.1f} units "
              f"(one a ticket) | legs {rec['legs_hit']}/{rec['legs']} hit vs {rec['legs_expected']:.1f} expected | "
              f"legs as singles: {singles_hit}/{singles_n}, {singles_units:+.1f} units "
              f"({(singles_units / singles_n if singles_n else 0):+.1%} a bet)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
