"""research/lean_report.py -- the Dec 6 paper lean test (lean_road_mid, lean_dog), by sport and by slate day. Model data."""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rule_scoreboard as RS  # noqa: E402

out = RS.from_lean_splits(RS.LEAN_FROM, "2026-12-07")
for key, picks in sorted(out.items()):
    byday = defaultdict(lambda: [0, 0, 0.0])
    for p in picks:
        day, hit, price = p[0], p[1], p[2]
        d = RS._dec(price) or 1.909
        byday[day][0 if hit else 1] += 1
        byday[day][2] += (d - 1) if hit else -1
    w = sum(v[0] for v in byday.values()); l = sum(v[1] for v in byday.values()); u = sum(v[2] for v in byday.values())
    print(f"{key}: {w}-{l} {u:+.2f}u | " + " | ".join(f"{dd} {v[0]}-{v[1]} {v[2]:+.2f}" for dd, v in sorted(byday.items())))
