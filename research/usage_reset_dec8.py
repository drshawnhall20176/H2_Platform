"""research/usage_reset_dec8.py -- Dec 8 (owner: "yes"): today's QC crawls were counted as member page views. Resets
the Dec 8 usage counts (page-view counters only; no picks, bets or records). Prints totals before, counts only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

for d in ("2026-12-06", "2026-12-07", "2026-12-08"):
    cur = MS.get_setting(f"usage:{d}", None) or {}
    pages = cur.get("pages") or {}
    by_aud = {}
    for k, v in pages.items():
        a = k.split("|")[0]
        by_aud[a] = by_aud.get(a, 0) + int(v or 0)
    print("BEFORE", d, "views", by_aud, "sessions", cur.get("sessions"))
ok = MS.save_setting("usage:2026-12-08", {"pages": {}, "sessions": {}, "note": "reset Dec 8: QC crawler views removed"})
print("RESET usage:2026-12-08", bool(ok))
print("AFTER", MS.get_setting("usage:2026-12-08", None))
