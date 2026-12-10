"""research/outlook_dec10.py -- Dec 10: today's slate size per sport (ESPN) and the members' site memory heartbeat.
Counts and memory numbers only."""
import json, os, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
for sp, path in (("NBA", "basketball/nba"), ("NFL", "football/nfl"), ("NHL", "hockey/nhl"), ("NCAAMB", "basketball/mens-college-basketball")):
    p = {"dates": "20261210", "limit": 400, **({"groups": 50} if sp == "NCAAMB" else {})}
    ev = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard", params=p, timeout=30).json().get("events", [])
    print(f"SLATE {sp}: {len(ev)} games", "; ".join(e["shortName"] for e in ev[:14]))
for a in ("public", "owner"):
    print("BEAT", a, json.dumps(MS.get_setting(f"memory:{a}", None)))
    h = MS.get_setting(f"memory_history:{a}", None) or []
    print("TAIL", a, [(p["at"][11:16], p["rss"]) for p in h[-8:]])
