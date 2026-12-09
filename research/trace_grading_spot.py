"""research/trace_grading_spot.py -- Dec 9 trace audit, part 3. Spot-check grading against the raw source: pick random
graded model reads from the last two slates, re-pull each player's stat from ESPN's box score independently, and
compare to the stored actual and hit/miss. Public player stats and model reads only -- no bets."""
import os
import random
import sys
import unicodedata
from datetime import date, timedelta

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

PATH = {"NBA": "basketball/nba", "NCAAMB": "basketball/mens-college-basketball", "NHL": "hockey/nhl", "NFL": "football/nfl"}
# market -> (ESPN label(s) summed)
MK = {"NBA": {"Points": ["PTS"], "Rebounds": ["REB"], "Assists": ["AST"], "PRA": ["PTS", "REB", "AST"],
              "PR": ["PTS", "REB"], "PA": ["PTS", "AST"], "RA": ["REB", "AST"], "Threes Made": ["3PT"],
              "Steals": ["STL"], "Blocks": ["BLK"]},
      "NCAAMB": {"Points": ["PTS"], "Rebounds": ["REB"], "Assists": ["AST"], "PRA": ["PTS", "REB", "AST"],
                 "PR": ["PTS", "REB"], "PA": ["PTS", "AST"], "RA": ["REB", "AST"], "Threes Made": ["3PT"]},
      "NHL": {"Shots on Goal": ["S"], "Shots": ["S"], "Saves": ["SV"], "Blocked Shots": ["BS"], "Goals": ["G"],
              "Assists": ["A"], "Points": ["G", "A"]}}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in s if c.isalnum())


def val(raw):
    raw = str(raw)
    return float(raw.split("-")[0]) if "-" in raw and not raw.startswith("-") else float(raw or 0)


def box(sport, day):
    out = {}
    sb = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{PATH[sport]}/scoreboard",
                      params={"dates": day.replace("-", ""), "limit": 400, **({"groups": 50} if sport == "NCAAMB" else {})},
                      timeout=30).json()
    for ev in sb.get("events", []):
        if not ev.get("status", {}).get("type", {}).get("completed"):
            continue
        s = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{PATH[sport]}/summary", params={"event": ev["id"]},
                         timeout=30).json()
        for team in s.get("boxscore", {}).get("players", []):
            for grp in team.get("statistics", []):
                labels = grp.get("labels") or grp.get("keys") or []
                for a in grp.get("athletes", []):
                    nm = norm(a.get("athlete", {}).get("displayName"))
                    d = out.setdefault(nm, {})
                    for lab, v in zip(labels, a.get("stats", [])):
                        try:
                            d.setdefault(lab, val(v))
                        except Exception:                       # noqa: BLE001
                            pass
    return out


random.seed(9)
ok = bad = skipped = 0
for sport in ("NCAAMB", "NHL"):
    allr = []
    for dd in (1, 2):
        dday = (date.today() - timedelta(days=dd)).isoformat()
        got = MS.get_setting(f"pg_graded:v1:{sport}:{dday}", None) or []
        if got and isinstance(got, list):
            print(f"{sport} {dday}: row keys {sorted(got[0].keys())[:30]}")
        for r in got if isinstance(got, list) else []:
            if r.get("actual") is None or r.get("line") is None:
                continue
            res = r.get("result") or r.get("hit")
            hit = None if res in (None, "push") else int(res in (1, True, "hit", "win", "W"))
            allr.append((dday, r.get("market"), r.get("player"), r.get("side") or "Over", float(r["line"]),
                         float(r["actual"]), hit if hit is not None else -1))
    rows = [r for r in allr if r[1] in MK[sport]]
    print(f"{sport}: {len(allr)} graded, markets {sorted({str(r[1]) for r in allr})}")
    sample = random.sample(rows, min(15, len(rows)))
    boxes = {}
    for day, mk, pl, side, line, actual, hit in sample:
        # the slate date is the ET day; ESPN's scoreboard date is the same ET day
        if day not in boxes:
            try:
                boxes[day] = box(sport, day)
            except Exception as e:                              # noqa: BLE001
                boxes[day] = {}
                print(f"{sport} {day}: box fetch failed {type(e).__name__}")
        st = boxes[day].get(norm(pl))
        if not st:
            skipped += 1
            print(f"SKIP  {sport} {day} {mk:<12} player not in ESPN box")
            continue
        try:
            mine = sum(st[x] for x in MK[sport][mk])
        except KeyError:
            skipped += 1
            print(f"SKIP  {sport} {day} {mk:<12} label missing {MK[sport][mk]} in {sorted(st)[:12]}")
            continue
        my_hit = None if mine == line else int((mine > line) == (str(side).lower() == "over"))
        good = abs(mine - float(actual)) < 1e-6 and (my_hit is None or hit == -1 or my_hit == int(hit))
        ok += good
        bad += (not good)
        print(f"{'OK ' if good else 'BAD'}   {sport} {day} {mk:<12} {pl:<24} {side:<5} {line:>5}  stored={actual:>5} hit={hit}  "
              f"espn={mine:>5} hit={my_hit}")
print(f"SPOT TOTAL ok={ok} bad={bad} skipped={skipped}")
