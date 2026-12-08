"""research/bets_settle_count.py -- how many of one slate's logged bets are settled vs still open, by sport.
Counts only (no bets, picks, results or amounts)."""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import betlog as B  # noqa: E402

DAY = "2026-12-07"
c = Counter()
for b in B.list_bets():
    if str(b.get("slate_date") or b.get("date") or "")[:10] != DAY:
        continue
    kind = "leg" if b.get("parlay_id") or b.get("ticket") else "bet"
    c[(b.get("sport") or "?", kind, "settled" if b.get("result") else "open")] += 1
for k, v in sorted(c.items()):
    print(" ".join(k), v)
