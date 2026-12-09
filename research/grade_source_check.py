"""research/grade_source_check.py -- Dec 9 (owner: is grading from ESPN the right method?). Re-grade the last 7 days of
NBA and NHL model reads against each league's OWN feed (cdn.nba.com box scores; api-web.nhle.com) and count how often
the stat differs and how often hit/miss would flip. Public player stats and model reads only -- no bets."""
import os
import sys
import unicodedata
from collections import Counter
from datetime import date, timedelta

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily_review as DR  # noqa: E402

DAYS = [(date.today() - timedelta(days=i)).isoformat() for i in range(1, 8)]
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in s if c.isalpha())


def init_last(full):
    parts = [p for p in str(full).replace(".", " ").split() if p.lower() not in ("jr", "sr", "ii", "iii", "iv")]
    return norm(parts[0][:1] + parts[-1]) if parts else ""


NBA_MK = {"Points": ["points"], "Rebounds": ["reboundsTotal"], "Assists": ["assists"], "Threes Made": ["threePointersMade"],
          "Steals": ["steals"], "Blocks": ["blocks"], "PRA": ["points", "reboundsTotal", "assists"],
          "PR": ["points", "reboundsTotal"], "PA": ["points", "assists"], "RA": ["reboundsTotal", "assists"],
          "Blocks+Steals": ["blocks", "steals"]}
NHL_MK = {"Shots on Goal": ["sog"], "Goals": ["goals"], "Assists": ["assists"], "Points": ["points"],
          "Blocked Shots": ["blockedShots"], "Saves": ["saves"]}


def nba_official():
    sched = requests.get("https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json", headers=H, timeout=60).json()
    out = {}
    for gd in sched["leagueSchedule"]["gameDates"]:
        for g in gd["games"]:
            d = str(g.get("gameDateEst", ""))[:10]
            if d not in DAYS or g.get("gameStatus") != 3:
                continue
            b = requests.get(f"https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{g['gameId']}.json",
                             headers=H, timeout=30).json()["game"]
            for side in ("homeTeam", "awayTeam"):
                for p in b[side]["players"]:
                    st = p.get("statistics") or {}
                    out[(d, norm(p.get("name") or f"{p.get('firstName')} {p.get('familyName')}"))] = st
    return out


def nhl_official():
    out = {}
    for d in DAYS:
        sc = requests.get(f"https://api-web.nhle.com/v1/score/{d}", timeout=30).json()
        for g in sc.get("games", []):
            if g.get("gameState") not in ("OFF", "FINAL"):
                continue
            b = requests.get(f"https://api-web.nhle.com/v1/gamecenter/{g['id']}/boxscore", timeout=30).json()
            for side in ("awayTeam", "homeTeam"):
                grp = (b.get("playerByGameStats") or {}).get(side) or {}
                for pos in ("forwards", "defense", "goalies"):
                    for p in grp.get(pos, []):
                        nm = (p.get("name") or {}).get("default", "")
                        out[(d, init_last(nm))] = p
    return out


for sport, fetch, mk, key in (("NBA", nba_official, NBA_MK, lambda d, pl: (d, norm(pl))),
                              ("NHL", nhl_official, NHL_MK, lambda d, pl: (d, init_last(pl)))):
    try:
        off = fetch()
    except Exception as e:                                      # noqa: BLE001
        print(f"{sport}: official feed failed {type(e).__name__}: {e}")
        continue
    graded = DR.grade_dates(sport, DAYS)
    c = Counter()
    flips = []
    for d, rows in graded.items():
        for r in rows:
            if r.get("actual") is None or r.get("line") is None or r.get("market") not in mk:
                continue
            c["graded"] += 1
            st = off.get(key(d, r.get("player")))
            if st is None:
                c["no_match"] += 1
                continue
            try:
                ov = float(sum(float(st.get(k) or 0) for k in mk[r["market"]]))
            except Exception:                                   # noqa: BLE001
                c["no_match"] += 1
                continue
            c["matched"] += 1
            ev, line = float(r["actual"]), float(r["line"])
            if abs(ov - ev) > 1e-6:
                c["stat_differs"] += 1
                c[f"differs:{r['market']}"] += 1
                side_over = str(r.get("side") or "Over").lower() == "over"
                if (ev > line) != (ov > line) or ev == line or ov == line:
                    c["hit_flips"] += 1
                    flips.append(f"  FLIP {d} {r['market']:<13} {r.get('player'):<24} {r.get('side'):<5} {line:>5} "
                                 f"espn={ev} official={ov}")
                elif len(flips) < 40:
                    flips.append(f"  diff {d} {r['market']:<13} {r.get('player'):<24} line {line:>5} espn={ev} official={ov}"
                                 + ("" if side_over else ""))
            if abs(ov - line) <= 1.0:
                c["within_1_of_line"] += 1
    print(f"RESULT {sport}: {dict(c)}")
    for f in flips[:40]:
        print(f)
