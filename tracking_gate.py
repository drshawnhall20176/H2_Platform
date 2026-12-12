"""
tracking_gate.py -- a league taken off the Official record until it earns its way back (Dec 11, owner: "yes" to moving
NHL to tracking-only after it went 21-31, -10.9 u, -23% a pick on the Official record from Dec 2 to Dec 11).

While a league is paused:
  * its picks are still captured the moment they are shown, at the price shown, and graded every night -- but into
    their own ledger (kind TRACK_KIND), so they never count on the Official record or reach the Discord picks;
  * Today shows them with "📝 tracking" instead of a stake; the Capper Filter lists them as passes, not plays.
It comes back by itself -- on its own record, not on anyone's say-so -- once its tracked picks since the pause reach
RETURN_N graded and are at or above break-even (units >= 0 at the prices shown). The picks already on the record before
the pause stay there, untouched.
"""
from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Dict, List, Optional

TRACK_KIND = "official_track"
PAUSED: Dict[str, Dict] = {
    "NHL": {"since": "2026-12-12",
            "why": "21–31, −10.9 u (−23% a pick) on the Official record, Dec 2–11"},
}
RETURN_N = 30                       # graded tracked picks before it can come back
CACHE_S = 300
_cache: Dict[str, tuple] = {}


def _today() -> str:
    import props_engine as PE
    return PE._et_today()


def rows(sport: str, today: Optional[str] = None, get=None) -> List[Dict]:
    """Every tracked pick for a paused league since its pause."""
    import pick_ledger as PL
    p = PAUSED.get(sport)
    if not p:
        return []
    out: List[Dict] = []
    d0, d1 = date.fromisoformat(p["since"]), date.fromisoformat(today or _today())
    while d0 <= d1:
        ds = d0.isoformat()
        out += [dict(r, _day=ds, sport=r.get("sport") or sport) for r in PL.rows(TRACK_KIND, sport, ds, get)]
        d0 += timedelta(days=1)
    return out


def status(sport: str, today: Optional[str] = None, get=None) -> Optional[Dict]:
    """None for a league that isn't paused; else {"sport", "since", "why", "record", "graded", "back", "bar"}."""
    p = PAUSED.get(sport)
    if not p:
        return None
    import official as OF
    rec = OF.summarize(rows(sport, today, get))
    graded = rec["w"] + rec["l"]
    back = graded >= RETURN_N and rec["units"] >= 0
    return {"sport": sport, "since": p["since"], "why": p["why"], "record": rec, "graded": graded, "back": back,
            "bar": f"back on the record after {RETURN_N} graded tracked picks at or above break-even "
                   f"({graded} graded so far, {rec['units']:+.2f} u)"}


def is_tracking(sport: Optional[str], get=None) -> bool:
    """True while a league is paused and hasn't earned its way back. Cached a few minutes; never raises."""
    if not sport or sport not in PAUSED:
        return False
    if get is None:
        hit = _cache.get(sport)
        if hit and time.time() - hit[0] < CACHE_S:
            return hit[1]
    try:
        s = status(sport, get=get)
        val = bool(s) and not s["back"]
    except Exception:                                           # noqa: BLE001 -- unknown means still paused
        val = True
    if get is None:
        _cache[sport] = (time.time(), val)
    return val


def note(sport: Optional[str]) -> str:
    """The short tag a page shows in place of a stake."""
    return f"📝 tracking — {sport} is off the record until it earns its way back"
