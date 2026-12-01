"""
rest_travel.py -- rest, back-to-backs and road trips (Dec 1, owner: industry item 3).

From the season's finished games (model_store results): for one team on one day, the days since its last game, whether
tonight is the second night of a back-to-back, whether it is its 3rd game in 4 nights, and how many straight road games
it has played coming in. EFFECT holds what the season's graded game picks say these spots did to the final margin
AGAINST the model's projection (measured by tools/rest_study.py; None = not measured, or too few games) -- the model
already counts rest through its ratings only indirectly, so a measured residual is what a capper would add or not.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional

SPORTS = ("NBA", "NHL", "NCAAMB")
# Dec 1 (tools/rest_study.py, this season's graded game picks, final margin minus the model's projected margin, each
# spot against games where neither team was on a back-to-back): only spots at least 2 standard errors from zero are
# kept -- (points the team in that spot finished vs the model, games). NBA: away teams on the 2nd night of a
# back-to-back -8.2 (21 games; home b2b, rest gaps and road trips within noise). NCAAMB: away teams on game 4+ of a
# road trip -3.7 (90 games). NHL: nothing measurable (every spot within 0.5 goals).
# Also found (not a rest effect): college home teams beat the model's margin by 4.7 points a game (1,026 games).
EFFECT: Dict[str, Dict[str, tuple]] = {"NBA": {"away_b2b": (-8.2, 21)}, "NHL": {}, "NCAAMB": {"road_trip": (-3.7, 90)}}


def _d(x) -> Optional[date]:
    try:
        return date.fromisoformat(str(x)[:10])
    except (TypeError, ValueError):
        return None


def team_games(results: List[Dict], team: str, before: date) -> List[Dict]:
    """The team's finished games before `before`, newest first: {"day", "home": bool}."""
    out = []
    for g in results or []:
        d = _d(g.get("date"))
        if d is None or d >= before:
            continue
        if g.get("home_team") == team:
            out.append({"day": d, "home": True})
        elif g.get("away_team") == team:
            out.append({"day": d, "home": False})
    out.sort(key=lambda g: g["day"], reverse=True)
    return out


def context(results: List[Dict], team: str, day: date, home_tonight: bool) -> Dict:
    gs = team_games(results, team, day)
    if not gs:
        return {"rest": None, "b2b": False, "three_in_four": False, "road_trip": 0}
    rest = (day - gs[0]["day"]).days - 1
    recent = [g for g in gs if (day - g["day"]).days <= 3]
    trip = 0
    if not home_tonight:
        for g in gs:
            if g["home"]:
                break
            trip += 1
    return {"rest": rest, "b2b": rest == 0, "three_in_four": len(recent) >= 2, "road_trip": trip}


def chips(ctx: Dict, sport: str, home_tonight: bool = True) -> List[str]:
    out = []
    if ctx.get("b2b"):
        out.append("⏱️ 2nd night of a back-to-back")
    elif ctx.get("rest") is not None and ctx["rest"] >= 3:
        out.append(f"🛌 {ctx['rest']} days of rest")
    elif ctx.get("rest") is not None:
        out.append(f"{ctx['rest']} day{'s' if ctx['rest'] != 1 else ''} of rest")
    if ctx.get("three_in_four") and not ctx.get("b2b"):
        out.append("3rd game in 4 nights")
    if (ctx.get("road_trip") or 0) >= 3:
        out.append(f"✈️ game {ctx['road_trip'] + 1} of a road trip")
    eff = EFFECT.get(sport, {})
    if ctx.get("b2b") and not home_tonight and eff.get("away_b2b"):
        v, n = eff["away_b2b"]
        out.append(f"📉 away teams on a back-to-back finished {v:+.1f} pts vs the model this season ({n} games)")
    if (ctx.get("road_trip") or 0) >= 3 and not home_tonight and eff.get("road_trip"):
        v, n = eff["road_trip"]
        out.append(f"📉 teams this deep into a road trip finished {v:+.1f} pts vs the model this season ({n} games)")
    return out
