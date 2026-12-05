"""Dec 5: Providence / Rhode Island game (public schedule)."""
import requests
j = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard",
                 params={"dates": "20261205", "groups": "50", "limit": 400}, timeout=20).json()
for e in j.get("events", []):
    if "Providence" in e["name"] or "Rhode Island" in e["name"]:
        print("GAME", e["date"], e["name"])
