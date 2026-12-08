"""research/bets_today_count.py -- Dec 8: how many Bet Log rows were saved for today, by sport (counts only)."""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import betlog as B  # noqa: E402

rows = [b for b in B.list_bets() if str(b.get("slate_date") or "")[:10] == "2026-12-08"]
print("COUNT", dict(Counter(b.get("sport") for b in rows)), "max id", max((int(b.get("id") or 0) for b in B.list_bets()), default=0))
