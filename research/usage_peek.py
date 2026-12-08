"""research/usage_peek.py -- Dec 8: today's usage counts by audience (counts only), to confirm robots aren't counted."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

cur = MS.get_setting("usage:2026-12-08", None) or {}
by = {}
for k, v in (cur.get("pages") or {}).items():
    a = k.split("|")[0]
    by[a] = by.get(a, 0) + int(v or 0)
print("USAGE views", by, "sessions", cur.get("sessions"), "note", cur.get("note"))
