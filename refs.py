"""
refs.py -- officials' tendencies: how each referee's games have run against the league (Nov 29, owner).

NBA crews move fouls, free throws and so totals; NFL crews move penalties; NHL referees move power plays. From every
completed game this season (ESPN summary: gameInfo.officials, the final score and the teams' foul / penalty counts):
for each official, his games' average total points and fouls / penalties against the league average. Tonight's crew
(posted the morning of the game) is shown on the game card with each official's lean and the crew's average lean.

A nightly job (refs.yml) keeps one compact row per game (blob store, kind "ref_game") -- only new games are read --
and saves the per-official table under KEY. Small samples are labeled: a referee with under MIN_GAMES games shows no
lean. Context, not a pick: crews explain a few points of a total at most.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

CONFIG = {
    "NBA": {"path": "basketball/nba", "stat": "fouls", "what": "fouls", "roles": ("Referee",), "start": "2026-10-20"},
    "NFL": {"path": "football/nfl", "stat": "totalPenaltiesYards", "what": "penalties", "roles": ("Referee",),
            "start": "2026-09-09"},
    "NHL": {"path": "hockey/nhl", "stat": "penalties", "what": "penalties", "roles": ("Referee",),
            "start": "2026-10-06"},
}
BASE = "https://site.api.espn.com/apis/site/v2/sports/{path}/{what}"
KIND = "ref_game"
KEY = "refs:{sport}"
MIN_GAMES = 5


def _http(url: str, params=None) -> Dict:
    import intl_hoops as I
    return I._http(url, params) or {}


def _stat_value(v) -> Optional[float]:
    """'6-45' (NFL penalties-yards) -> 6; '21' -> 21."""
    try:
        return float(str(v).split("-")[0])
    except (TypeError, ValueError):
        return None


def game_row(sport: str, summary: Dict, event_id, day: str) -> Optional[Dict]:
    """One completed game: {"id", "date", "officials", "total", "stat"}; None when it isn't usable."""
    cfg = CONFIG[sport]
    offs = [o.get("fullName") or o.get("displayName") for o in ((summary.get("gameInfo") or {}).get("officials") or [])
            if ((o.get("position") or {}).get("name") or "Referee") in cfg["roles"]]
    offs = [o for o in offs if o]
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    if not ((comp.get("status") or {}).get("type") or {}).get("completed"):
        return None
    try:
        total = sum(float(c.get("score")) for c in comp.get("competitors") or [])
    except (TypeError, ValueError):
        return None
    stat = 0.0
    seen = False
    for t in (summary.get("boxscore") or {}).get("teams") or []:
        for x in t.get("statistics") or []:
            if x.get("name") == cfg["stat"]:
                v = _stat_value(x.get("displayValue"))
                if v is not None:
                    stat += v
                    seen = True
    if not offs:
        return None
    return {"id": str(event_id), "date": day, "officials": offs, "total": total, "stat": stat if seen else None}


def table(rows: List[Dict]) -> Dict:
    """{"league": {"n", "total", "stat"}, "officials": {name: {"n", "total", "stat", "d_total", "d_stat"}}}."""
    lt = [r["total"] for r in rows]
    ls = [r["stat"] for r in rows if r.get("stat") is not None]
    league = {"n": len(rows), "total": sum(lt) / len(lt) if lt else None, "stat": sum(ls) / len(ls) if ls else None}
    per: Dict[str, Dict] = {}
    for r in rows:
        for o in r["officials"]:
            p = per.setdefault(o, {"n": 0, "t": 0.0, "s": 0.0, "ns": 0})
            p["n"] += 1
            p["t"] += r["total"]
            if r.get("stat") is not None:
                p["s"] += r["stat"]
                p["ns"] += 1
    out = {}
    for o, p in per.items():
        t = p["t"] / p["n"]
        s = p["s"] / p["ns"] if p["ns"] else None
        out[o] = {"n": p["n"], "total": round(t, 1), "stat": None if s is None else round(s, 1),
                  "d_total": None if league["total"] is None else round(t - league["total"], 1),
                  "d_stat": None if (s is None or league["stat"] is None) else round(s - league["stat"], 1)}
    return {"league": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in league.items()}, "officials": out}


def update(sport: str, today: Optional[date] = None, fetch: Callable = _http, blobs_since=None, add=None, put=None,
           max_new: int = 600) -> Dict:
    """Read the completed games not kept yet, then rebuild and save the table. Returns {"new", "games"}."""
    import model_store as MS
    cfg = CONFIG[sport]
    today = today or datetime.now(timezone.utc).date()
    blobs_since = blobs_since or (lambda s: MS.blobs_since(KIND, s))
    add = add or (lambda items: MS.add_blobs_once(KIND, items))
    put = put or MS.save_setting
    have = blobs_since(f"{sport}|")
    have = {k: v for k, v in have.items() if k.startswith(f"{sport}|")}
    have_ids = {k.split("|")[-1] for k in have}
    new = {}
    d = date.fromisoformat(cfg["start"])
    while d < today and len(new) < max_new:
        sb = fetch(BASE.format(path=cfg["path"], what="scoreboard"), {"dates": d.strftime("%Y%m%d"), "limit": 100})
        for ev in sb.get("events") or []:
            eid = str(ev.get("id"))
            done = (((ev.get("competitions") or [{}])[0].get("status") or {}).get("type") or {}).get("completed")
            if not done or eid in have_ids:
                continue
            row = game_row(sport, fetch(BASE.format(path=cfg["path"], what="summary"), {"event": eid}), eid,
                           d.isoformat())
            if row:
                new[f"{sport}|{d.isoformat()}|{eid}"] = json.dumps(row)
        d += timedelta(days=1)
    if new:
        add(new)
    rows = [json.loads(v) for v in list(have.values()) + list(new.values())]
    tab = table(rows)
    put(KEY.format(sport=sport), dict(tab, at=datetime.now(timezone.utc).isoformat(timespec="seconds"), sport=sport))
    return {"new": len(new), "games": len(rows)}


def load(sport: str, get=None) -> Optional[Dict]:
    import model_store as MS
    return (get or MS.get_setting)(KEY.format(sport=sport), None)


def crew(sport: str, away: str, home: str, day: str, fetch: Callable = _http) -> List[str]:
    """Tonight's officials for a game (ESPN posts them the morning of), or [] before they're assigned."""
    import intl_hoops as I
    cfg = CONFIG.get(sport)
    if not cfg:
        return []
    sb = fetch(BASE.format(path=cfg["path"], what="scoreboard"), {"dates": str(day).replace("-", "")[:8]})
    for ev in sb.get("events") or []:
        cs = (ev.get("competitions") or [{}])[0].get("competitors") or []
        names = {c.get("homeAway"): (c.get("team") or {}).get("displayName") for c in cs}
        if I.same_team(names.get("home"), home) and I.same_team(names.get("away"), away):
            s = fetch(BASE.format(path=cfg["path"], what="summary"), {"event": ev.get("id")})
            return [o.get("fullName") or o.get("displayName") for o in ((s.get("gameInfo") or {}).get("officials") or [])
                    if ((o.get("position") or {}).get("name") or "Referee") in cfg["roles"]]
    return []


def lean(tab: Optional[Dict], names: List[str]) -> Dict:
    """Each official's row (None under MIN_GAMES) and the crew's average lean on total and fouls / penalties."""
    offs = (tab or {}).get("officials") or {}
    rows = []
    for n in names:
        r = offs.get(n)
        rows.append({"name": n, **(r if r and r["n"] >= MIN_GAMES else {"n": (r or {}).get("n", 0)})})
    use = [r for r in rows if r.get("d_total") is not None]
    crew_t = sum(r["d_total"] for r in use) / len(use) if use else None
    use_s = [r for r in rows if r.get("d_stat") is not None]
    crew_s = sum(r["d_stat"] for r in use_s) / len(use_s) if use_s else None
    return {"rows": rows, "d_total": crew_t, "d_stat": crew_s}


def main(argv=None) -> int:
    import sys
    for sp in (argv or sys.argv[1:]) or list(CONFIG):
        try:
            print(sp, update(sp), flush=True)
        except Exception as exc:                                # noqa: BLE001
            print(sp, "failed", type(exc).__name__, exc)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
