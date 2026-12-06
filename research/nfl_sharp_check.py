"""research/nfl_sharp_check.py -- per-book prices (sharp vs retail) for a list of NFL props today. Market data only."""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

WATCH = ["Jahmyr Gibbs", "Bucky Irving", "Stefon Diggs", "Odafe Oweh", "Boye Mafe", "Chris Rodriguez", "Jakobi Meyers",
         "Rome Odunze", "Drake London", "Chase Brown", "Shedeur Sanders", "Justin Herbert", "Derrick Moore", "Cam Ward"]


def main() -> int:
    import best_bets_data as BBD
    day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
    api = os.environ.get("ODDS_API_KEY")
    main_ = BBD.fetch_generic_offers("NFL", day, api)
    ids = tuple(sorted({o["event_id"] for o in main_ if o.get("event_id")}))
    offers = BBD.merge_offers(main_, BBD.fetch_pickem_extra_offers("NFL", day, api, ids))
    print("OFFERS", len(offers), "KEYS", sorted(offers[0].keys()) if offers else None)
    by = defaultdict(list)
    for o in offers:
        nm = str(o.get("player") or o.get("description") or "")
        if any(w in nm for w in WATCH):
            by[(nm, o.get("market_key") or o.get("market"), o.get("side") or o.get("name"), o.get("line") or o.get("point"))].append(
                (o.get("book"), o.get("price")))
    for k, v in sorted(by.items(), key=lambda kv: str(kv[0])):
        print("O " + json.dumps({"k": [str(x) for x in k], "books": sorted(v, key=lambda x: str(x[0]))}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
