"""
hockey_soft_spots.py -- Weak defenses for the NHL (Dec 2: owner, "want weak defenses fixed now").

The other sports rank every defense from a league-wide table; hockey's page sample was only the two teams' last 10
games, so there was nothing to rank. This builds the league table once a day in the warm-slates job (about 120 box
scores, too heavy for a page) and saves a compact copy the page reads:

  * every team's last 10 finished games (the last 3 weeks of scoreboards),
  * what each defense allowed per game to opposing FORWARDS and DEFENSEMEN -- points, goals, assists, shots on goal,
  * who lines up for tonight's teams: top forwards and defensemen by ice time over those games, current roster only.

The saved shape matches soft_spots.spots_any (summary {team: {slot: {"games", "stats"}}}), so ranking, the 10% bar
and the "top sixth" cut are the same rule every sport uses.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

STATS = {"pts": "points", "g": "goals", "a": "assists", "sog": "shots on goal"}
SLOTS = {"F": "forwards", "D": "defensemen"}
PER_TEAM = 10
DAYS_BACK = 21
KEY = "softspots:NHL:{day}"
FRESH_HOURS = 6
DEPTH_N = {"F": 4, "D": 2}


def slot_of(pos) -> Optional[str]:
    p = str(pos or "").upper()
    if p == "D":
        return "D"
    if p in ("C", "LW", "RW", "F", "W"):
        return "F"
    return None


def recent_games(finished: List[Dict], per_team: int = PER_TEAM) -> Dict[int, List[str]]:
    """{team: [game ids, newest first]} -- each team's last `per_team` finished games. finished: [{gid, date, home,
    away}]."""
    out: Dict[int, List[str]] = {}
    for g in sorted(finished, key=lambda g: g["date"], reverse=True):
        for t in (g["home"], g["away"]):
            lst = out.setdefault(t, [])
            if len(lst) < per_team:
                lst.append(g["gid"])
    return out


def summarize(games: Dict[str, Dict], by_team: Dict[int, List[str]]) -> Dict[str, Dict]:
    """{defense team (str): {slot: {"games": n, "stats": {stat: allowed per game}}}} from parsed box scores."""
    out: Dict[str, Dict] = {}
    for team, gids in by_team.items():
        tot = {s: {k: 0.0 for k in STATS} for s in SLOTS}
        n = 0
        for gid in gids:
            rec = games.get(gid)
            if not rec or not rec.get("players"):
                continue
            opp = [p for p in rec["players"].values() if p.get("role") == "skater" and p.get("team_id") != team]
            if not opp:
                continue
            n += 1
            for p in opp:
                s = slot_of(p.get("pos"))
                if s:
                    for k in STATS:
                        tot[s][k] += float(p.get(k) or 0.0)
        if n:
            out[str(team)] = {s: {"games": n, "stats": {k: round(v / n, 3) for k, v in tot[s].items()}} for s in SLOTS}
    return out


def depth(games: Dict[str, Dict], gids: List[str], team: int, roster: Optional[Dict[int, str]] = None) -> Dict:
    """{slot: [{"name", "avg_min"}]} -- the team's top skaters by ice time over its games (current roster only when
    the roster is known)."""
    toi: Dict[int, List[float]] = {}
    pos: Dict[int, str] = {}
    names: Dict[int, str] = {}
    for gid in gids:
        for pid, p in ((games.get(gid) or {}).get("players") or {}).items():
            if p.get("role") != "skater" or p.get("team_id") != team:
                continue
            toi.setdefault(pid, []).append(float(p.get("toi") or 0.0))
            pos[pid] = p.get("pos")
            if p.get("name"):
                names[pid] = p["name"]
    out: Dict[str, List[Dict]] = {}
    for s, k in DEPTH_N.items():
        rows = []
        for pid, ts in toi.items():
            if slot_of(pos.get(pid)) != s or len(ts) < 2:
                continue
            if roster is not None and int(pid) not in roster:
                continue
            nm = (roster or {}).get(int(pid)) or names.get(pid)
            if nm:
                rows.append({"name": nm, "avg_min": round(sum(ts) / len(ts), 1)})
        out[s] = sorted(rows, key=lambda r: -r["avg_min"])[:k]
    return out


def _et_time(iso) -> str:
    """The listed puck drop, like every other page (todays_best._et_time)."""
    try:
        import todays_best as TB
        return TB._et_time(iso)
    except Exception:                                           # noqa: BLE001
        return ""


def finished_games(day: str, get_json: Callable, site: str, days_back: int = DAYS_BACK):
    """[{gid, date, home, away}] and {team id: name} from the last `days_back` days of scoreboards."""
    d0 = datetime.strptime(day, "%Y-%m-%d")
    out, names, seen = [], {}, set()
    for i in range(1, days_back + 1):
        d = (d0 - timedelta(days=i)).strftime("%Y%m%d")
        data = get_json(f"{site}/scoreboard", {"dates": d}) or {}
        for ev in data.get("events") or []:
            comp = (ev.get("competitions") or [{}])[0]
            if not (((comp.get("status") or {}).get("type") or {}).get("completed")):
                continue
            cs = comp.get("competitors") or []
            h = next((c for c in cs if c.get("homeAway") == "home"), None)
            a = next((c for c in cs if c.get("homeAway") == "away"), None)
            if not h or not a or ev.get("id") in seen:
                continue
            seen.add(ev.get("id"))
            try:
                hid, aid = int(h["team"]["id"]), int(a["team"]["id"])
            except (KeyError, TypeError, ValueError):
                continue
            names[hid], names[aid] = h["team"].get("displayName"), a["team"].get("displayName")
            out.append({"gid": str(ev["id"]), "date": str(ev.get("date") or d), "home": hid, "away": aid})
    return out, names


def build(day: str, eng=None) -> Dict:
    """The saved bundle for `day`: {"at", "games", "summary", "depth", "names"}."""
    if eng is None:
        import nhl_engine as eng                                # noqa: N813
    fin, names = finished_games(day, eng._get_json, eng.SITE_API)
    by_team = recent_games(fin)
    want = sorted({g for lst in by_team.values() for g in lst})
    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(eng.get_game, want))
    games = {g: r for g, r in zip(want, recs) if r}
    tonight = eng.get_schedule(day) or []
    dep: Dict[str, Dict] = {}
    for g in tonight:
        for tid in (g["home_id"], g["away_id"]):
            names.setdefault(tid, g.get("home_name") if tid == g["home_id"] else g.get("away_name"))
            try:
                roster = {int(p["id"]): p.get("name") for p in eng.get_team_roster(tid) or [] if p.get("id")}
            except Exception:                                   # noqa: BLE001
                roster = None
            dep[str(tid)] = depth(games, by_team.get(tid) or [], tid, roster or None)
    return {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "boxes": len(games),
            "games": [{"home_id": str(g["home_id"]), "away_id": str(g["away_id"]), "home": g.get("home_name"),
                       "away": g.get("away_name"), "label": _et_time(g.get("game_date"))} for g in tonight],
            "summary": summarize(games, by_team), "depth": dep, "names": {str(k): v for k, v in names.items()}}


def saved(day: str, get=None) -> Optional[Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return get(KEY.format(day=day), None)
    except Exception:                                           # noqa: BLE001
        return None


def due(rec: Optional[Dict], now: Optional[datetime] = None) -> bool:
    if not rec or not rec.get("at"):
        return True
    try:
        at = datetime.fromisoformat(str(rec["at"]).replace("Z", "+00:00"))
    except ValueError:
        return True
    return (now or datetime.now(timezone.utc)) - at > timedelta(hours=FRESH_HOURS)


def main(argv=None) -> int:
    import pytz
    import model_store as MS
    args = list(sys.argv[1:] if argv is None else argv)
    days = [a for a in args if not a.startswith("--")]
    day = days[0] if days else datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    if not due(saved(day)) and "--force" not in args:
        print(f"NHL weak defenses for {day}: saved under {FRESH_HOURS} h ago, skipping")
        return 0
    rec = build(day)
    ok = MS.save_setting(KEY.format(day=day), rec)
    print(f"NHL weak defenses for {day}: {rec['boxes']} box scores, {len(rec['summary'])} defenses, "
          f"{len(rec['games'])} games tonight, saved={ok}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
