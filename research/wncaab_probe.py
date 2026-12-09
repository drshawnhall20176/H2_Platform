"""research/wncaab_probe.py -- Dec 9 (owner: any value in NCAA women's basketball?). What the odds feed carries for it
tonight: games, game lines, player props (sportsbooks and pick'em apps). Counts only; never prints the key."""
import os, requests
K = os.environ.get("ODDS_API_KEY")
B = "https://api.the-odds-api.com/v4/sports"
sp = [s for s in requests.get(B, params={"apiKey": K}, timeout=30).json() if "ncaa" in s["key"] or "wncaa" in s["key"]]
for s in sp:
    print("SPORT", s["key"], s["title"], "active" if s.get("active") else "inactive")
ev = requests.get(f"{B}/basketball_wncaab/events", params={"apiKey": K}, timeout=30).json()
print("EVENTS upcoming", len(ev) if isinstance(ev, list) else ev)
odds = requests.get(f"{B}/basketball_wncaab/odds", params={"apiKey": K, "regions": "us", "markets": "h2h,spreads,totals"}, timeout=30).json()
if isinstance(odds, list):
    print("GAMELINES games", len(odds), "avg books", round(sum(len(g.get("bookmakers", [])) for g in odds) / max(len(odds), 1), 1))
props_games = 0
tot = {}
for e in (ev if isinstance(ev, list) else [])[:12]:
    r = requests.get(f"{B}/basketball_wncaab/events/{e['id']}/odds", params={"apiKey": K, "regions": "us,us_dfs,us_ex",
                     "markets": "player_points,player_rebounds,player_assists,player_points_rebounds_assists"}, timeout=30).json()
    bms = r.get("bookmakers", []) if isinstance(r, dict) else []
    if bms:
        props_games += 1
    for b in bms:
        tot[b["key"]] = tot.get(b["key"], 0) + sum(len(m.get("outcomes", [])) for m in b.get("markets", []))
    print("PROPS", e["commence_time"], e["away_team"], "@", e["home_team"], "books with props:", len(bms))
print("PROPS games with any player props:", props_games, "of", min(len(ev) if isinstance(ev, list) else 0, 12))
print("PROPS outcomes by book:", dict(sorted(tot.items(), key=lambda x: -x[1])))
