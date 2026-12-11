"""research/cto_read_dec11.py (Dec 11): today's Capper Filter runs, as saved. Market prices, model reads and counts only."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import capper_filter as CF
    now = datetime.now(timezone.utc)
    day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
    print("now", now.isoformat(timespec="seconds"), "day", day)
    rs = CF.runs(day)
    print("runs", len(rs))
    for r in rs:
        print("RUN", r.get("at"), "|", r.get("label"))
        print(CF.summary(r))
    if rs:
        r = rs[-1]
        for sk, res in (r.get("leagues") or {}).items():
            for p in res.get("picks") or []:
                print("PICK", sk, json.dumps(p, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
