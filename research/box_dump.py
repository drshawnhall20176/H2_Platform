"""research/box_dump.py -- every player's box score for one day from ESPN (public game data, all players)."""
import os
import sys

import requests

DAY = "20261207"
PATHS = {"NBA": "basketball/nba", "NHL": "hockey/nhl", "NFL": "football/nfl"}
B = "https://site.api.espn.com/apis/site/v2/sports/"
for sk, p in PATHS.items():
    sb = requests.get(f"{B}{p}/scoreboard", params={"dates": DAY}, timeout=30).json()
    for ev in sb.get("events", []):
        comp = ev["competitions"][0]
        score = " ".join(f"{c['team']['abbreviation']} {c.get('score')}" for c in comp["competitors"])
        print(f"\n##### {sk} {ev.get('shortName')} | {score} | {comp.get('status', {}).get('type', {}).get('description')}")
        sm = requests.get(f"{B}{p}/summary", params={"event": ev["id"]}, timeout=30).json()
        for tm in (sm.get("boxscore") or {}).get("players", []):
            for st in tm.get("statistics", []):
                labels = st.get("labels") or st.get("keys") or []
                for a in st.get("athletes", []):
                    stats = a.get("stats") or []
                    if not stats:
                        continue
                    print(f"{tm['team']['abbreviation']} {st.get('name') or ''} | {a['athlete']['displayName']} | "
                          + " ".join(f"{l}={v}" for l, v in zip(labels, stats)))
