"""
price_shop.py -- Dec 5 (owner: improve our own record's cash flow; "yes" to measuring it): what each official pick would
have paid at the best sportsbook price for the SAME line when it was posted.

The official record's pick'em legs are priced around -124 (break-even ~55%); a sportsbook often had the same player,
market, side and line cheaper. For each graded pick: the hourly line snapshot (line_history) taken at or just before
the pick first appeared (pick_ledger first_seen, within LOOKBACK_MIN), the best price any book showed then for that
exact line -- or the pick's own price when no book had it or none was better. Measurement only: nothing members see.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

LOOKBACK_MIN = 90                  # snapshots are hourly: the one taken in the 90 minutes before the pick was posted
AFTER_MIN = 10                     # ...or within 10 minutes after (a snapshot and a capture in the same run)
_W = {"pts": "points", "reb": "rebounds", "ast": "assists", "yards": "yds", "receiving": "reception", "rushing": "rush",
      "passing": "pass", "blk": "blocks", "stl": "steals", "sog": "shots on goal", "3pm": "threes"}


def canon(market) -> str:
    """One spelling for a market, board or API: "Reb+Ast" and "player_rebounds_assists" -> "rebounds assists"."""
    words = re.split(r"[^a-z0-9]+", str(market or "").lower().replace("player_", ""))
    return " ".join(_W.get(w, w) for w in words if w and w != "alternate")


def _t(v) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def best_price(pick: Dict, snaps: Iterable[Dict]) -> Optional[float]:
    """The best book price for the pick's exact side and line in the snapshot taken when it was posted, or None."""
    posted = _t(pick.get("first_seen"))
    try:
        line = float(pick.get("line"))
    except (TypeError, ValueError):
        return None
    side = str(pick.get("side") or "").lower()
    same = [s for s in snaps or [] if str(s.get("side") or "").lower() == side and s.get("line") is not None
            and abs(float(s["line"]) - line) < 1e-9 and s.get("price") is not None]
    if posted is not None:
        lo, hi = posted - timedelta(minutes=LOOKBACK_MIN), posted + timedelta(minutes=AFTER_MIN)
        same = [s for s in same if (t := _t(s.get("captured_at"))) is not None and lo <= t <= hi]
        if same:                                                 # the latest snapshot in that window
            last = max(_t(s["captured_at"]) for s in same)
            same = [s for s in same if _t(s["captured_at"]) == last]
    if not same:
        return None
    return max(float(s["price"]) for s in same)


def late_price(pick: Dict, snaps: Iterable[Dict], kickoff: Optional[datetime]) -> Optional[float]:
    """The best book price for the pick's exact side and line in the last snapshot before the game."""
    try:
        line = float(pick.get("line"))
    except (TypeError, ValueError):
        return None
    side = str(pick.get("side") or "").lower()
    same = [s for s in snaps or [] if str(s.get("side") or "").lower() == side and s.get("line") is not None
            and abs(float(s["line"]) - line) < 1e-9 and s.get("price") is not None
            and (t := _t(s.get("captured_at"))) is not None and (kickoff is None or t < kickoff)]
    if not same:
        return None
    last = max(_t(s["captured_at"]) for s in same)
    return max(float(s["price"]) for s in same if _t(s["captured_at"]) == last)


MOVE = 5                           # a later price 5+ cents better for the pick = the market moved against it


def priced(rows: List[Dict], index_for=None) -> List[Dict]:
    """Each graded official row with "best_price": the better of its own price and the book's when it was posted."""
    import props_engine as PE
    if index_for is None:
        import line_history as LH

        def index_for(sport, day):
            return LH.sport_index(sport, since=day)
    by: Dict[tuple, Dict] = {}
    out = []
    for r in rows:
        k = (r.get("sport"), r.get("_day"))
        if k not in by:
            idx = {}
            try:
                for (p, m), v in (index_for(*k) or {}).items():
                    idx.setdefault((PE.norm_name(p), canon(m)), []).extend(v)
            except Exception:                                   # noqa: BLE001
                pass
            by[k] = idx
        own = r.get("price")
        snaps = by[k].get((PE.norm_name(r.get("player")), canon(r.get("market")))) or []
        bp = best_price(r, snaps)
        best = own if bp is None or (own is not None and float(own) >= bp) else bp
        try:
            import official as OF
            ko = OF.kickoff(r.get("_day"), r)
        except Exception:                                       # noqa: BLE001
            ko = None
        lp = late_price(r, snaps, ko)
        out.append(dict(r, best_price=best, book_better=bp is not None and (own is None or bp > float(own)),
                        late_price=lp, moved_against=bp is not None and lp is not None and lp >= bp + MOVE))
    return out
