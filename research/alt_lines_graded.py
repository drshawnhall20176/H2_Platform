"""research/alt_lines_graded.py -- Dec 7 (owner: "how many of [the alt lines] actually would have hit had they been picks").

Every rung the Alt-line hit rates page showed (archived alternate prices x the board's last-10 history), graded against
the final box scores, flat 1 unit at the rung's own price. Read-only; prints counts and model/market data only.
"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alt_hits as AH          # noqa: E402
import pick_ledger as PL       # noqa: E402
import props_engine as PE      # noqa: E402
import todays_best as TB       # noqa: E402

START, END = date(2026, 11, 25), date(2026, 12, 6)
SPORTS = ("NBA", "NFL", "NHL", "NCAAF")


def profit(price, hit):
    return (price / 100 if price > 0 else 100 / -price) if hit else -1.0


def summ(label, rows):
    n = len(rows)
    if not n:
        print(f"  {label:<44} n=0")
        return
    h = sum(r["hit"] for r in rows)
    be = sum(r["break_even"] for r in rows) / n
    u = sum(profit(r["price"], r["hit"]) for r in rows)
    print(f"  {label:<44} n={n:>5}  hit {h:>5} ({h / n:5.1%})  needed {be:5.1%}  units {u:+8.2f}  ROI {u / n:+6.1%}")


all_rows = []
for sport in SPORTS:
    graded = []
    d = START
    while d <= END:
        day = d.isoformat()
        d += timedelta(days=1)
        try:
            rows = TB.load_reads(sport, day) or TB.load_all_props(sport, day)
            rs = AH.for_day(sport, day, rows or [])
            if not rs:
                continue
            act = PL.prop_actuals(sport, day)
        except Exception as e:                                  # noqa: BLE001
            print(f"{sport} {day}: skipped ({type(e).__name__})")
            continue
        for r in rs:
            a = act.get((PE.norm_name(r["player"]), r["market"]))
            if a is None:
                continue
            graded.append(dict(r, hit=a >= r["need"], sport=sport))
    all_rows += graded
    print(f"\n== {sport}: {len(graded)} rungs graded")
    summ("every rung", graded)
    summ("last-10 >= 70%", [r for r in graded if r["rate"] >= 0.7])
    summ("history above break-even (+10 pts)", [r for r in graded if r["margin"] >= AH.EDGE])
    summ("about right (within 10 pts)", [r for r in graded if abs(r["margin"]) < AH.EDGE])
    summ("history below break-even", [r for r in graded if r["margin"] <= -AH.EDGE])

print("\n== ALL SPORTS")
summ("every rung", all_rows)
summ("last-10 >= 70%", [r for r in all_rows if r["rate"] >= 0.7])
summ("last-10 10 of 10", [r for r in all_rows if r["rate"] >= 0.999])
summ("history above break-even (+10 pts)", [r for r in all_rows if r["margin"] >= AH.EDGE])
summ("above break-even, price -200 or shorter", [r for r in all_rows if r["margin"] >= AH.EDGE and r["price"] <= -200])
summ("above break-even, price -199 to +100", [r for r in all_rows if r["margin"] >= AH.EDGE and -200 < r["price"] <= 100])
summ("above break-even, price longer than +100", [r for r in all_rows if r["margin"] >= AH.EDGE and r["price"] > 100])
summ("history below break-even", [r for r in all_rows if r["margin"] <= -AH.EDGE])
print("\nCalibration (last-10 bucket -> actual hit rate):")
for lo in (0.0, 0.3, 0.5, 0.7, 0.9):
    hi = lo + (0.3 if lo == 0 else 0.2 if lo < 0.9 else 0.11)
    summ(f"last-10 {lo:.0%}-{min(hi, 1):.0%}", [r for r in all_rows if lo <= r["rate"] < hi])
