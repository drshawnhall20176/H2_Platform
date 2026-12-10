"""research/cto_today.py -- what the CTO record holds for today (CTO's own picks; not the owner's bets)."""
import json, os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
for s in MS.get_setting(f"cto:submitted:{day}", None) or []:
    print("CTO", json.dumps(s)[:400])
