"""
clv.py -- closing-line value for the model's own reads (Nov 18).

Wins and losses need hundreds of bets to tell skill from luck; whether the market moved TOWARD a read between the time
it was shown and kickoff tells within a few dozen (the books' closing price is the sharpest number there is). Each saved
prop keeps the first time it carried a bet tag (model_store "bet_" columns) and its last pre-game view; this compares
the two for the bet tag's side:
  * the line moved our way (Over: line went up; Under: line went down)        -> beat
  * same line, the no-vig chance of our side rose by 1 point or more          -> beat
  * the opposite                                                              -> lost
  * otherwise                                                                 -> same
Owner: "data in is the determinant ... make sure nothing is being excluded or missed."
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, Optional

PROB_STEP = 0.01
SAME_LINE_MAX = 0.20     # an implied-chance change this big means the line itself changed (betlog.CLOSE_MAX_MOVE)


# --------------------------------------------------------------------------- THE definition (Dec 2, owner: "a house
# divided cannot stand"). Before today four modules each had their own: the shown-pick ledger (price, 1 point), the
# model reads (no-vig chance, 1 point), the Bet Log (any move at all, over every bet) and the rates' denominators
# (of the picks that moved vs of every pick). Every page now asks these three functions.
def price_mark(price0, price1) -> Optional[str]:
    """Same line: "beat" when the closing price for our side implies 1+ point more chance than the price we got (the
    market came to us), "lost" when 1+ point less, "same" in between; None without both prices or when the change is
    too big to be the same line."""
    i0, i1 = _imp(price0), _imp(price1)
    if i0 is None or i1 is None or abs(i1 - i0) > SAME_LINE_MAX:
        return None
    d = i1 - i0
    return "beat" if d >= PROB_STEP else "lost" if d <= -PROB_STEP else "same"


def mark(kind: str, side: Optional[str], line0, price0, line1, price1) -> Optional[str]:
    """beat / lost / same for one pick from its entry to its close. A line that moved our way is a beat, against us a
    loss (prop: Over wants the line to go up after we took it, Under down; "spread": our side's number, the market now
    asking more of it is a beat); on the same line, price_mark. kind: "prop", "spread" or "ml"."""
    move = None
    if kind in ("prop", "spread") and line0 is not None and line1 is not None:
        l0, l1 = float(line0), float(line1)
        move = ((l1 - l0) if side == "Over" else (l0 - l1)) if kind == "prop" else (l0 - l1)
    if move:
        return "beat" if move > 0 else "lost"
    return price_mark(price0, price1)


def beat_rate(marks) -> Optional[float]:
    """Of the picks whose price or line moved, the share that moved our way (0-1); None when none moved."""
    marks = list(marks)
    b, l_ = marks.count("beat"), marks.count("lost")
    return b / (b + l_) if (b + l_) else None


def _imp(a) -> Optional[float]:
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def _nv(side: str, over, under) -> Optional[float]:
    o, u = _imp(over), _imp(under)
    if o is None or u is None:
        return None
    p = o / (o + u)
    return p if side == "Over" else 1 - p


def of(row: Dict, entry: str = "bet") -> Optional[Dict]:
    """{"result": beat/lost/same, "line_move" (points our way), "prob_move" (no-vig chance change of our side, same line
    only), "tag"} for one saved prop, from its `entry` snapshot ("bet" or "first") to its last pre-game view."""
    ts0, ts1 = row.get(f"{entry}_ts"), row.get("ts")
    if not ts0 or not ts1 or str(ts0) >= str(ts1) or row.get(f"{entry}_line") is None or row.get("line") is None:
        return None
    side = row.get(f"{entry}_side") or "Over"
    l0, l1 = float(row[f"{entry}_line"]), float(row["line"])
    move = (l1 - l0) if side == "Over" else (l0 - l1)
    out = {"tag": row.get(f"{entry}_use_tag"), "side": side, "line_move": move, "prob_move": None}
    k = "over_price" if side == "Over" else "under_price"
    m = mark("prop", side, l0, row.get(f"{entry}_{k}"), l1, row.get(k))      # Dec 2: the one definition
    if not move:
        p0 = _nv(side, row.get(f"{entry}_over_price"), row.get(f"{entry}_under_price"))
        p1 = _nv(side, row.get("over_price"), row.get("under_price"))
        out["prob_move"] = None if p0 is None or p1 is None else p1 - p0   # kept for display only
    out["result"] = m or "same"
    return out


def pick_clv(row: Dict) -> Optional[str]:
    """Nov 20: beat / lost / same for the side a saved read ended on (a 💰 or 🔒 pick), from the first time it was read
    to its last pre-game view -- the market's verdict on the pick, known long before enough wins and losses are."""
    if row.get("side") not in ("Over", "Under"):
        return None
    # Dec 2: from the moment the read was first shown as a bet when it was (what a member could have taken), else from
    # the first read -- the same starting point the shown-pick ledger uses
    entry = "bet" if row.get("bet_ts") and row.get("bet_line") is not None else "first"
    c = of(dict(row, **{f"{entry}_side": row["side"]}), entry)
    return c["result"] if c else None


def record(rows: Iterable[Dict], entry: str = "bet", key=lambda c, r: c["tag"]) -> Dict[str, Dict]:
    """{group: {"beat", "lost", "same", "n", "beat_rate" (of those that moved)}} -- grouped by the entry tag."""
    import props_engine as PE
    agg: Dict[str, Dict] = defaultdict(lambda: {"beat": 0, "lost": 0, "same": 0, "n": 0})
    for r in rows:
        c = of(r, entry)
        if c is None:
            continue
        c["tag"] = PE.norm_use(c["tag"]) if c.get("tag") else c.get("tag")
        a = agg[key(c, r)]
        a[c["result"]] += 1
        a["n"] += 1
    for a in agg.values():
        moved = a["beat"] + a["lost"]
        a["beat_rate"] = a["beat"] / moved if moved else None
    return dict(agg)
