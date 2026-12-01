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
# Dec 1 (tools/rest_study.py, the season's graded game picks): points (goals in the NHL) a team on this spot finished
# better (+) or worse (-) than the model projected, per game; filled in from the study, None = not enough games.
EFFECT: Dict[str, Dict[str, Optional[float]]] = {"NBA": {}, "NHL": {}, "NCAAMB": {}}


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


def chips(ctx: Dict, sport: str) -> List[str]:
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
    if ctx.get("b2b") and eff.get("b2b") is not None:
        unit = "goals" if sport == "NHL" else "pts"
        out.append(f"back-to-back teams finished {eff['b2b']:+.1f} {unit} vs the model this season")
    return out
