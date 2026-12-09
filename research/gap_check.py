"""research/gap_check.py -- Dec 9: are today's saved basketball reads pulled toward the line? |projection - line| by
market, and how many sit 3+ off (model data only)."""
import os
import statistics as S
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_view as MV  # noqa: E402

for sp, day in (("NCAAMB", "2026-12-09"), ("NBA", "2026-12-08"), ("NBA", "2026-12-10")):
    rd = MV.latest_reads(sp, day)
    by = defaultdict(list)
    for (p, m), r in rd.items():
        try:
            by[m].append((abs(float(r["projection"]) - float(r["line"])), r.get("ts") or ""))
        except (TypeError, ValueError, KeyError):
            pass
    print(f"== {sp} {day}: {len(rd)} reads")
    for m, xs in sorted(by.items(), key=lambda kv: -len(kv[1]))[:8]:
        g = [x for x, _ in xs]
        far = [t for x, t in xs if x > 3]
        print(f"  {m:<14} n={len(g):>4} mean|gap| {S.mean(g):.2f}  3+ off {len(far)}  latest {max(t for _, t in xs)[:16]}"
              f"  far-ts {sorted(set(t[:13] for t in far))[:4]}")
