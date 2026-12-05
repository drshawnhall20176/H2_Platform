"""Dec 5: preview today's no-card note (model picks only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import hot_tickets as HT
day = "2026-12-05"
near = HT.candidates(day, near=True)
print("NEARN", len(near))
print(HT.no_card_text(day, near, HT.record_line(HT.record("2026-12-04"))))
