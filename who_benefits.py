"""
who_benefits.py -- when a player sits, which teammates have gained (Nov 29, owner: "build 1-3 and 6").

The biggest player-prop edges come in the minutes after a scratch: the books are slow to move the teammates who absorb
his minutes and shots. The props model already shifts minutes and usage when a teammate is out (player_props
redistribute, the "usage bump" flag), but only inside each projection. This measures it from the team's own games this
season: every completed game, split into the ones the absent player played and the ones he didn't, and each teammate's
minutes, shots and points per game in each half. A teammate gains when he plays more and shoots more without him.

Basketball (NBA, college, WNBA), from ESPN's team schedule and each game's box score (cached). Needs MIN_WITHOUT games
without him to say anything; fewer, and the answer is "not enough games without him yet" -- the honest answer early in
a season. Box-score shape: live_props.box().
"""
from __future__ import annotations

import time
from typing import Callable, Dict, List, Optional

PATH = {"NBA": "basketball/nba", "NCAAMB": "basketball/mens-college-basketball", "WNBA": "basketball/wnba"}
SCHEDULE = "https://site.api.espn.com/apis/site/v2/sports/{path}/teams/{team}/schedule"
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/{path}/summary"
MIN_WITHOUT = 2
MIN_WITH = 3
MAX_GAMES = 25
TTL = 6 * 3600
_cache: Dict = {}


def _num(v) -> Optional[float]:
    try:
        s = str(v).split("-")[0]                                # "7-15" (FG made-attempted) -> made; FGA handled below
        return float(s)
    except (TypeError, ValueError):
        return None


def _fga(rec: Dict) -> Optional[float]:
    v = rec.get("FG")
    try:
        return float(str(v).split("-")[1])
    except (TypeError, ValueError, IndexError):
        return None


def line(rec: Dict) -> Optional[Dict]:
    """{"min", "fga", "pts"} for one player's box line, or None when he didn't play."""
    if not rec or rec.get("dnp"):
        return None
    m = _num(rec.get("MIN"))
    if not m:
        return None
    return {"min": m, "fga": _fga(rec) or 0.0, "pts": _num(rec.get("PTS")) or 0.0}


def split(boxes: List[Dict[str, Dict]], absent: str, team: Optional[str] = None) -> List[Dict]:
    """Each teammate's averages with and without `absent` (a normalized name), biggest gain first.
    [{"player", "with": {...}, "without": {...}, "n_with", "n_without", "d_min", "d_fga", "d_pts"}]"""
    import live_props as LP
    want = LP._norm(absent)
    with_, without = {}, {}
    for bx in boxes:
        me = bx.get(want)
        my_team = (me or {}).get("team") or team
        played = line(me) is not None
        for k, rec in bx.items():
            if k == want or (my_team and rec.get("team") != my_team):
                continue
            ln = line(rec)
            if ln is None:
                continue
            (with_ if played else without).setdefault(rec["name"], []).append(ln)
    out = []
    for name in set(with_) & set(without):
        a, b = with_[name], without[name]
        if len(a) < MIN_WITH or len(b) < MIN_WITHOUT:
            continue
        avg = lambda xs, f: sum(x[f] for x in xs) / len(xs)     # noqa: E731
        w = {f: avg(a, f) for f in ("min", "fga", "pts")}
        wo = {f: avg(b, f) for f in ("min", "fga", "pts")}
        out.append({"player": name, "with": w, "without": wo, "n_with": len(a), "n_without": len(b),
                    "d_min": wo["min"] - w["min"], "d_fga": wo["fga"] - w["fga"], "d_pts": wo["pts"] - w["pts"]})
    out.sort(key=lambda r: -(r["d_fga"] + 0.25 * r["d_min"]))
    return out


def _http(url: str, params=None) -> Dict:
    import intl_hoops as I
    return I._http(url, params) or {}


def team_boxes(sport: str, team: str, fetch: Callable = _http, now: Optional[float] = None) -> List[Dict]:
    """The box scores of `team`'s completed games this season (an ESPN team abbreviation or id), newest first."""
    import live_props as LP
    now = time.time() if now is None else now
    k = (sport, str(team).lower())
    hit = _cache.get(k)
    if hit and now - hit[0] < TTL:
        return hit[1]
    path = PATH[sport]
    sched = fetch(SCHEDULE.format(path=path, team=team))
    evs = [e for e in sched.get("events") or []
           if ((e.get("competitions") or [{}])[0].get("status") or {}).get("type", {}).get("completed")]
    evs = sorted(evs, key=lambda e: str(e.get("date") or ""), reverse=True)[:MAX_GAMES]
    boxes = []
    for e in evs:
        bx = LP.box(fetch(SUMMARY.format(path=path), {"event": e.get("id")}))
        if bx:
            boxes.append(bx)
    _cache[k] = (now, boxes)
    return boxes


def gainers(rows: List[Dict], n: int = 3) -> List[Dict]:
    """The top gainers as short labels for an alert or a card: {"player", "what"}."""
    out = []
    for r in rows:
        if r["d_fga"] < 1.5 and r["d_min"] < 3.0:              # a real gain: 1.5+ shots or 3+ minutes
            continue
        out.append({"player": r["player"],
                    "what": f"{r['d_min']:+.0f} min, {r['d_fga']:+.1f} shots, {r['d_pts']:+.1f} pts in "
                            f"{r['n_without']} games without"})
        if len(out) >= n:
            break
    return out


LAG_PTS = 2.0


def role_alerts(rows: List[Dict], lines: Dict[str, float], absent: str, n: int = 3) -> List[Dict]:
    """Nov 30 (owner: capper item 5, "turn 'check news first' into a play"): teammates who score more without
    `absent` -- 1.5+ more shots or 3+ more minutes, and LAG_PTS+ more points a game -- whose points line tonight still
    sits below what they average without him. {"player", "line", "without", "with", "n_without", "text"}."""
    import live_props as LP
    want = {LP._norm(k): v for k, v in (lines or {}).items()}
    out = []
    for r in rows:
        if r["d_fga"] < 1.5 and r["d_min"] < 3.0:
            continue
        ln = want.get(LP._norm(r["player"]))
        wo = r["without"]["pts"]
        if ln is None or wo - float(ln) < LAG_PTS or r["d_pts"] < LAG_PTS:
            continue
        out.append({"player": r["player"], "line": float(ln), "without": wo, "with": r["with"]["pts"],
                    "n_without": r["n_without"],
                    "text": f"🔁 {r['player']}: points line {float(ln):g} — he averages {wo:.1f} in "
                            f"{r['n_without']} games without {absent} ({r['with']['pts']:.1f} with him). The line may "
                            "not have caught up; check his card and the news, then the price."})
        if len(out) >= n:
            break
    return out


def for_absence(sport: str, name: str, team_abbr: Optional[str], fetch: Callable = _http) -> List[Dict]:
    """Top gainers when `name` sits, for an alert. [] when the sport isn't covered or there's too little history."""
    if sport not in PATH or not team_abbr:
        return []
    try:
        return gainers(split(team_boxes(sport, team_abbr, fetch), name))
    except Exception:                                           # noqa: BLE001 -- an alert still goes out without it
        return []
