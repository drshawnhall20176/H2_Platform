"""research/nhl_flip_check.py -- the 4 NHL flips on Dec 5: are they real ESPN-vs-league differences, or two players
with the same initial and surname? Lists every 'A. Lee' / 'A. Johansson' in the league box scores with team + stats,
and the graded reads' teams. Public player stats only."""
import os, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily_review as DR  # noqa: E402
d = "2026-12-05"
sc = requests.get(f"https://api-web.nhle.com/v1/score/{d}", timeout=30).json()
for g in sc.get("games", []):
    b = requests.get(f"https://api-web.nhle.com/v1/gamecenter/{g['id']}/boxscore", timeout=30).json()
    for side in ("awayTeam", "homeTeam"):
        team = b[side]["abbrev"]
        for pos in ("forwards", "defense", "goalies"):
            for p in (b.get("playerByGameStats") or {}).get(side, {}).get(pos, []):
                nm = (p.get("name") or {}).get("default", "")
                if nm in ("A. Lee", "A. Johansson"):
                    print(f"LEAGUE {g['id']} {team} {nm} #{p.get('sweaterNumber')} G={p.get('goals')} A={p.get('assists')} "
                          f"SOG={p.get('sog')}")
for r in DR.grade_dates("NHL", [d]).get(d, []):
    if r.get("player") in ("Anders Lee", "Albert Johansson") :
        print(f"GRADED {r.get('player')} team={r.get('team')} opp={r.get('opp')} {r.get('market')} actual={r.get('actual')}")
