"""research/nfl_sunday_reads.py -- print every NFL prop the model read for today plus game-line reads (model data only)."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import model_store as MS
    import todays_best as TB
    day = os.environ.get("DAY") or (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
    reads = TB.load_reads("NFL", day)
    print("READS", len(reads))
    if reads:
        print("KEYS", sorted(reads[0].keys()))
    for r in reads:
        print("R " + json.dumps(r, default=str))
    saved = TB.load_props("NFL", day) or {}
    print("PROPS", len(saved.get("rows") or []), saved.get("at"))
    for r in saved.get("rows") or []:
        print("P " + json.dumps(r, default=str))
    for p in MS.load_game_picks("NFL", since=day, until=day):
        print("G " + json.dumps(p, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
