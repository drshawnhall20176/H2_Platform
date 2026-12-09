"""research/shrink_repro.py -- Dec 9: build today's/next NBA slate reads with current code and list reads where a
line exists but the projection wasn't pulled toward it (model data only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import props_engine as PE  # noqa: E402

for sp, day in (("NCAAMB", "2026-12-09"), ("NBA", "2026-12-10")):
    rd = BBD.load_slate_reads(sp, day, "draftkings") or {}
    bad, ok = [], 0
    for k, r in rd.items():
        ln, p, raw, m = r.get("line"), r.get("projection"), r.get("projection_raw"), r.get("market")
        if ln is None or p is None:
            continue
        want, kk = PE.shrink_to_line(sp, m, raw if raw is not None else p, ln)
        if kk < 1.0 and abs(float(want) - float(p)) > 0.05:
            bad.append((r.get("player"), m, ln, round(p, 2), raw, round(want, 2), r.get("line_src")))
        else:
            ok += 1
    print("REPRO", sp, day, "reads", len(rd), "ok", ok, "unpulled", len(bad))
    for b in bad[:12]:
        print("  BAD", b)
