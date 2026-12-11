"""research/capper_post_preview.py -- Dec 11: what the Capper Filter's Discord card and update look like, built from
Dec 10's real runs with the record through Dec 10. Model data only; nothing is posted."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import capper_filter as CF  # noqa: E402
import capper_post as CP  # noqa: E402
runs = CF.runs("2026-12-10")
print("RUNS", [(r.get("label"), r.get("at")) for r in runs])
card = CP.card_text("2026-12-11", runs[0], CP.record("2026-12-10"), "2026-12-10", CP.graded("2026-12-10"))
print("=====CARD=====")
print(card)
print("=====CHARS", len(card), "parts", len(CP.chunks(card)))
if len(runs) > 1:
    first = CP.run_plays(runs[0])
    print("=====UPDATE (Dec 10, last run vs first)=====")
    print(CP.update_text("2026-12-10", runs[-1], [CP.play_key(p) for p in first], first) or "(no change -> no post)")
