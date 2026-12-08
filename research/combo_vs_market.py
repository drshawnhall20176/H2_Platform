"""research/combo_vs_market.py -- Dec 8: the combined NBA markets (PRA, PR, PA, RA), graded from the saved board reads
against the box scores (the same grading the morning review runs): model projection vs line vs actual. Model and market
data only."""
import os
import statistics as S
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily_review as DR  # noqa: E402

days = [(date(2026, 12, 7) - timedelta(days=i)).isoformat() for i in range(14)]
graded = DR.grade_dates("NBA", days)
rows = [r for rs in graded.values() for r in rs if r.get("actual") is not None and r.get("projection") is not None]
print("graded NBA reads with actuals:", len(rows), "days", len(graded))
for m in ("PRA", "PR", "PA", "RA", "Points", "Rebounds", "Assists"):
    rs = [r for r in rows if r.get("market") == m]
    if len(rs) < 20:
        print(m, "n", len(rs))
        continue
    p = [float(r["projection"]) for r in rs]
    l = [float(r["line"]) for r in rs]
    a = [float(r["actual"]) for r in rs]
    print(f"{m:<9} n={len(rs):>4} proj-line {S.mean(x - y for x, y in zip(p, l)):+.2f}  proj-act "
          f"{S.mean(x - y for x, y in zip(p, a)):+.2f}  line-act {S.mean(x - y for x, y in zip(l, a)):+.2f}  "
          f"MAE proj {S.mean(abs(x - y) for x, y in zip(p, a)):.2f}  MAE line {S.mean(abs(x - y) for x, y in zip(l, a)):.2f}  "
          f"|gap|>3: {sum(abs(x - y) > 3 for x, y in zip(p, l))}")
    big = [(x, y, z) for x, y, z in zip(p, l, a) if abs(x - y) > 3]
    if big:
        cl = sum(abs(z - y) < abs(z - x) for x, y, z in big) / len(big)
        print(f"          where |proj-line|>3 (n={len(big)}): the line was closer to the result {cl:.0%} of the time; "
              f"MAE proj {S.mean(abs(x - z) for x, y, z in big):.2f} vs line {S.mean(abs(y - z) for x, y, z in big):.2f}")
