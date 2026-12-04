"""Dec 4: tonight's NHL games in each feed the pages use (public schedule data)."""
import os, sys; sys.path.insert(0, os.getcwd())
from datetime import date
import live_games as LG
import schedule_board as SB
gs = LG.games("NHL", date(2026, 12, 4))
print("live feed", len(gs))
for g in gs:
    print("  ", g.get("kickoff"), g.get("away"), "@", g.get("home"), g.get("state"))
res = SB.todays_schedule("NHL", "2026-12-04")
def walk(x, out):
    if isinstance(x, dict):
        if "home" in x and "away" in x: out.append(x); return
        for v in x.values(): walk(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x: walk(v, out)
out = []; walk(res, out)
print("schedule board", len(out))
for g in out:
    print("  ", g.get("dt") or g.get("kickoff"), g.get("away"), "@", g.get("home"))
try:
    import espn_schedule as ES
except Exception:
    ES = None
import requests
j = requests.get("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard", params={"dates": "20261204"}, timeout=20).json()
print("espn raw", len(j.get("events", [])))
for e in j.get("events", []):
    print("  ", e.get("date"), e.get("shortName"), e.get("status", {}).get("type", {}).get("name"))
j = requests.get("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard", params={"dates": "20261205"}, timeout=20).json()
print("espn raw dec5", [(e.get("date"), e.get("shortName")) for e in j.get("events", [])][:6])
