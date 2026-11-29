"""research/probe_def_alts.py -- do the books post NFL defensive alternate ladders today? (Nov 29)"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import odds_api as O
    import requests
    key = os.environ["ODDS_API_KEY"]
    evs = O.fetch_events_all(key, sport="americanfootball_nfl")[:3]
    mk = "player_sacks_alternate,player_solo_tackles_alternate,player_tackles_assists_alternate,player_sacks,player_tackles_assists"
    for ev in evs:
        r = requests.get(f"https://api.the-odds-api.com/v4/sports/americanfootball_nfl/events/{ev['id']}/odds",
                         params={"apiKey": key, "regions": "us,us2", "markets": mk, "oddsFormat": "american"}, timeout=30)
        d = r.json()
        c = Counter()
        for b in d.get("bookmakers") or []:
            for m in b.get("markets") or []:
                c[(m["key"], b["key"])] += len(m.get("outcomes") or [])
        print(ev.get("away_team"), "@", ev.get("home_team"), dict(sorted(c.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
