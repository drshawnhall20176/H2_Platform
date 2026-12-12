"""Which role / matchup fields the saved model reads carry today -- field names and counts only."""
import os, sys
from collections import Counter
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.getcwd())
import todays_best as TB  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
for sk in ("NBA", "NHL", "NCAAMB", "NFL"):
    for name, fn in (("reads", TB.load_reads), ("all_props", TB.load_all_props), ("props", lambda s, d: (TB.load_props(s, d) or {}).get("rows"))):
        rows = fn(sk, day) or []
        c = Counter(k for r in rows for k, v in r.items() if v not in (None, "", [], {}))
        print(f"{sk} {name}: {len(rows)} rows")
        if rows:
            print("  FIELDS", sorted(c.items()))
            r = rows[0]
            for k in ("values", "mins", "minutes", "factor", "opp", "opponent", "position", "pos", "l5", "l10", "season_avg",
                      "usage", "matchup", "def_rank", "why", "games"):
                if k in r:
                    v = r[k]
                    print("  SAMPLE", k, (v[:6] if isinstance(v, list) else str(v)[:120]))
