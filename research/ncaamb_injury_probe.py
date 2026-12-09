"""research/ncaamb_injury_probe.py -- Dec 9: ESPN rejects ?team= injury lookups for college. Which ESPN endpoints
carry college basketball injuries? Status codes and counts only."""
import requests
B = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
C = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball"
def show(label, u, **p):
    try:
        r = requests.get(u, params=p, timeout=20)
        j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        print(f"PROBE {label:<34} {r.status_code} keys={list(j)[:8]} ", end="")
        return j
    except Exception as e:  # noqa: BLE001
        print(f"PROBE {label:<34} {type(e).__name__}", end="")
        return {}
j = show("league /injuries", f"{B}/injuries"); print("teams", len(j.get("injuries") or []))
j = show("league /injuries?groups=50", f"{B}/injuries", groups=50); print("teams", len(j.get("injuries") or []))
sb = requests.get(f"{B}/scoreboard", params={"dates": "20261209", "groups": 50, "limit": 400}, timeout=20).json()
ev = next(e for e in sb["events"] if "PITT" in e["shortName"])
tid = ev["competitions"][0]["competitors"][0]["team"]["id"]
print("PROBE pitt game", ev["id"], "team id", tid)
j = show("team /injuries?team=id", f"{B}/injuries", team=tid); print()
j = show("teams/{id}/injuries", f"{B}/teams/{tid}/injuries"); print(str(j)[:200])
j = show("teams/{id}?enable=injuries", f"{B}/teams/{tid}", enable="injuries")
print("team.injuries" , len((j.get("team") or {}).get("injuries") or []))
j = show("summary?event", f"{B}/summary", event=ev["id"])
inj = j.get("injuries") or []
print("summary injuries teams", len(inj), [len(t.get("injuries") or []) for t in inj])
for t in inj:
    for i in (t.get("injuries") or [])[:5]:
        print("   ", (t.get("team") or {}).get("abbreviation"), (i.get("athlete") or {}).get("displayName"), i.get("status"),
              (i.get("shortComment") or "")[:60])
j = show("core teams/{id}/injuries", f"{C}/teams/{tid}/injuries"); print("count", j.get("count"))
# a bigger sample: how many of tonight's prop games' summaries carry injuries
for e in sb["events"]:
    if any(k in e["shortName"] for k in ("MICH @ RUTG", "MSU @ MD", "USU @ BYU", "WVU")):
        s = requests.get(f"{B}/summary", params={"event": e["id"]}, timeout=20).json()
        print("PROBE summary", e["shortName"], [(t.get("team") or {}).get("abbreviation") for t in s.get("injuries") or []],
              [len(t.get("injuries") or []) for t in s.get("injuries") or []])
