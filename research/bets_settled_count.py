"""research/bets_settled_count.py -- Dec 9: did yesterday's Bet Log rows settle? Counts only, by sport."""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import betlog as B  # noqa: E402

rows = [b for b in B.list_bets() if str(b.get("slate_date") or "")[:10] == "2026-12-08"]
print("SETTLED", dict(Counter((b.get("sport"), bool(b.get("result"))) for b in rows)))
