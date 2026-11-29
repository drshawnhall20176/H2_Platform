"""research/ref_probe.py -- what ESPN's summary carries for officials and fouls (Nov 29)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import intl_hoops as I
    for path, day in (("basketball/nba", "20261128"), ("football/nfl", "20261127"), ("hockey/nhl", "20261128")):
        sb = I._http(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard", {"dates": day}) or {}
        ev = (sb.get("events") or [{}])[0]
        s = I._http(f"https://site.api.espn.com/apis/site/v2/sports/{path}/summary", {"event": ev.get("id")}) or {}
        gi = s.get("gameInfo") or {}
        print(path, "event", ev.get("id"), "officials:", [(o.get("fullName") or o.get("displayName"), (o.get("position") or {}).get("name")) for o in gi.get("officials") or []][:5])
        for t in (s.get("boxscore") or {}).get("teams") or []:
            print("   team stat names:", [x.get("name") for x in t.get("statistics") or []][:40])
            break
        comp = (ev.get("competitions") or [{}])[0]
        print("   scores:", [c.get("score") for c in comp.get("competitors") or []])
    sb = I._http("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", {"dates": "202611"}) or {}
    print("NBA Nov month events:", len(sb.get("events") or []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
