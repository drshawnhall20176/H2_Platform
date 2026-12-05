"""Dec 5: Jacksonville State @ Liberty (Dec 4) box score for six players (public game stats)."""
import requests
sb = requests.get("https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard",
                  params={"dates": "20261204", "groups": "80"}, timeout=20).json()
ev = next(e for e in sb["events"] if "Liberty" in e["name"])
print("GAME", ev["name"], ev["status"]["type"]["name"], [(c["team"]["abbreviation"], c.get("score")) for c in ev["competitions"][0]["competitors"]])
s = requests.get("https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary", params={"event": ev["id"]}, timeout=20).json()
want = ("Creel", "Johnson", "Purdie", "Person", "Davis", "Gilbert")
for team in s["boxscore"]["players"]:
    for cat in team["statistics"]:
        for a in cat["athletes"]:
            nm = a["athlete"]["displayName"]
            if any(w in nm for w in want):
                print("STAT", team["team"]["abbreviation"], cat["name"], nm, dict(zip(cat["labels"], a["stats"])))
