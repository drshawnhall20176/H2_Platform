"""Dec 4: today's NCAAF games (public schedule)."""
import requests
j = requests.get("https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard",
                 params={"dates": "20261204", "groups": "80"}, timeout=20).json()
for e in j.get("events", []):
    print("GAME", e.get("date"), e.get("name"))
