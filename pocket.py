"""
pocket.py -- Pocket plays (Nov 30): the owner's small-stake lotto list, in the Owner Office.

Owner, Nov 30, after Bucky Irving 160+ Rush Yards at +1360: "are there other plays like this across the leagues? I will
refer to them as pocket plays and we can put them in the owners office."

A pocket play is a long shot from the day's scan (+400 or longer, long_shots_scan) that
  * is still worth its price at the honest chance AFTER the long shots' own record (long_shots.LIVE_CAL) -- EV > 0;
  * is a tail outcome on a NORMAL night: the model and the book agree on his main line (long_shots_scan.agrees) and
    nothing is flagged ("projection far from the book's line -- check news first"): in the Nov 30 audit the rungs where
    the model disagreed most with the book lost 58%;
  * hasn't started.
Proven market = a market with a winning long-shot record (long_shots_scan.TESTED: NFL and college Rush Yards); every
other pocket play is a value read in a market that hasn't proven itself. Stake: a few dollars (0.1 unit), one per player.
Its record is the same rule replayed on the saved scans and graded from the box scores.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional

PROVEN, UNPROVEN = "✅ Proven market", "🧪 Unproven market"
STAKE = "$5 / 0.1 unit"


def is_pocket(r: Dict) -> bool:
    import long_shots_scan as LSS
    try:
        return (r.get("EV per $1") or 0) > 0 and not r.get("Flags") and LSS.agrees(r)
    except Exception:                                           # noqa: BLE001
        return False


def tier(r: Dict, sport: str) -> str:
    import long_shots_scan as LSS
    return PROVEN if r.get("Market") in LSS.TESTED.get(sport, ()) else UNPROVEN


def plays(saved_by_sport: Dict[str, Optional[Dict]], started: Optional[Callable] = None) -> List[Dict]:
    """Tonight's pocket plays across sports: proven markets first, then the best value; one per player (his best)."""
    import long_shots_scan as LSS
    out, seen = [], set()
    rows = []
    for sp, saved in (saved_by_sport or {}).items():
        for r in LSS.sorted_rows(saved):
            if is_pocket(r):
                rows.append(dict(r, sport=sp, tier=tier(r, sp)))
    rows.sort(key=lambda r: (r["tier"] != PROVEN, -(r.get("EV per $1") or 0)))
    for r in rows:
        who = (r["sport"], r.get("Player"))
        if who in seen:
            continue
        try:
            if started is not None and started(r):
                continue
        except Exception:                                       # noqa: BLE001
            pass
        seen.add(who)
        out.append(r)
    return out


def _be(price) -> float:
    """The share of plays a price must win to break even (implied chance); 0 when unknown."""
    try:
        a = float(price)
    except (TypeError, ValueError):
        return 0.0
    if -100 < a < 100:
        return 0.0
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def record(today: date, days: int = 30, sports_: Iterable[str] = None, load=None, grade=None) -> Dict[str, Dict]:
    """{tier: {"n", "w", "units"}} -- every pocket play the rule would have listed on each saved scan (one per player
    and day, his best), one unit each at the price shown, graded from the box scores."""
    import long_shots_scan as LSS
    load = load or (lambda sp, d: LSS.load(sp, d, live=False))
    grade = grade or LSS.grade_saved
    out: Dict[str, Dict] = {PROVEN: {"n": 0, "w": 0, "units": 0.0, "be": 0.0},
                            UNPROVEN: {"n": 0, "w": 0, "units": 0.0, "be": 0.0}}
    for sp in (sports_ or LSS.SPORTS):
        for i in range(1, days + 1):
            d = (today - timedelta(days=i)).isoformat()
            try:
                picks = plays({sp: load(sp, d)})
                graded = grade(picks, sp, d) if picks else []
            except Exception:                                   # noqa: BLE001
                continue
            for r in graded:
                if r.get("Hit") not in ("✅", "❌"):
                    continue
                t = out[r.get("tier") or tier(r, sp)]
                t["n"] += 1
                t["be"] += _be(r.get("Price"))                  # Dec 5: the hit rate the price needs, summed
                if r["Hit"] == "✅":
                    t["w"] += 1
                    t["units"] += float(r.get("Price") or 0) / 100
                else:
                    t["units"] -= 1
    return out
