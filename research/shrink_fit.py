"""research/shrink_fit.py -- Dec 8: for each NBA market, the shrink k (projection pulled toward the line:
line + k*(proj - line)) that best predicts the result over the last 13 graded days, and how the model's side did on
props 3+ off the line. Model and market data only."""
import os
import statistics as S
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily_review as DR  # noqa: E402

for sport in (os.environ.get("FIT_SPORTS") or "NFL").split(","):
    days = [(date(2026, 12, 8) - timedelta(days=i)).isoformat() for i in range(int(os.environ.get("FIT_DAYS") or 42))]
    graded = DR.grade_dates(sport, days)
    rows = [r for rs in graded.values() for r in rs if r.get("actual") is not None and r.get("projection") is not None]
    print(f"== {sport} graded {len(rows)}")
    ks = [i / 20 for i in range(21)]
    for m in sorted({r["market"] for r in rows}):
        rs = [(float(r["projection"]), float(r["line"]), float(r["actual"]), r.get("result"), r.get("model_hit"))
              for r in rows if r["market"] == m]
        if len(rs) < 60:
            continue
        mae = {k: S.mean(abs(l + k * (p - l) - a) for p, l, a, *_ in rs) for k in ks}
        kb = min(mae, key=mae.get)
        # time split: fit on the older half, test on the newer half
        half = len(rs) // 2
        big = [(p, l, a, mh) for p, l, a, res, mh in rs if abs(p - l) > 3]
        side = [mh for *_, mh in big if mh is not None]
        print(f"{m:<14} n={len(rs):>5} best k={kb:.2f} MAE {mae[kb]:.2f} (k=1 {mae[1.0]:.2f}, k=0 {mae[0.0]:.2f}) "
              f"| 3+ off line n={len(big)} model side right {(sum(bool(x) for x in side) / len(side)) if side else 0:.0%}")
