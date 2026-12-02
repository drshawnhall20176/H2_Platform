"""Dec 2: sample ESPN shapes for the DMV Daily (team schedule, scoreboard odds). Prints trimmed JSON only."""
import json, requests
B = "https://site.api.espn.com/apis/site/v2/sports/"
def trim(o, d=0):
    if d > 7: return "…"
    if isinstance(o, dict): return {k: trim(v, d+1) for k, v in list(o.items())[:40]}
    if isinstance(o, list): return [trim(v, d+1) for v in o[:2]] + ([f"+{len(o)-2} more"] if len(o) > 2 else [])
    if isinstance(o, str): return o[:120]
    return o
for path, ab in (("hockey/nhl", "wsh"), ("football/nfl", "bal"), ("football/nfl", "wsh"), ("basketball/nba", "wsh")):
    js = requests.get(B + f"{path}/teams/{ab}/schedule", timeout=10).json()
    ev = js.get("events") or []
    print("=====", path, ab, "events", len(ev), "keys", list(js))
    print(json.dumps(trim({k: v for k, v in js.items() if k != "events"}), indent=1)[:2500])
    done = [e for e in ev if ((e.get("competitions") or [{}])[0].get("status") or {}).get("type", {}).get("completed")]
    nxt = [e for e in ev if not ((e.get("competitions") or [{}])[0].get("status") or {}).get("type", {}).get("completed")]
    if done: print("LAST", json.dumps(trim(done[-1]), indent=1)[:5000])
    if nxt: print("NEXT", json.dumps(trim(nxt[0]), indent=1)[:3000])
    if nxt:
        d = nxt[0]["date"][:10].replace("-", "")
        sb = requests.get(B + f"{path}/scoreboard", params={"dates": d}, timeout=10).json()
        for e in sb.get("events") or []:
            if e.get("id") == nxt[0].get("id"):
                print("ODDS", json.dumps(trim((e.get("competitions") or [{}])[0].get("odds")), indent=1)[:3000])
