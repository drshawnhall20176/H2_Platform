"""
pick_gate.py -- one rule for "is this a pick we show as a lean?" across every page (Dec 2 extreme scrub).

The scrub found the same read shown as a pick on one page and not on another, picks shown at a side below 50%, picks
against their own projection, "Line pick" on 0.2-point edges and on markets the owner paused, Pick6 "Entry" buttons
under break-even, and the Analyst's cold markets kept off one card only. Every page now asks this module.

  * lean_ok(r, sport)        -- a player read worth showing as a lean: earned chance clear of 50%, not against its own
                                projection by a real margin, the books' no-vig price not leaning the other way, not a
                                cold market, and its market not paused.
  * line_pick_ok(w)          -- a game's "Line pick": the model 1+ point (hockey: 0.25 goal) off the line, market not
                                paused by the owner.
  * entry_ok(chance, need)   -- a pick'em leg worth an "Entry" button: at or above the app's break-even.
  * cold(sport, market, side)-- the Analyst's cold markets (graded calls running clearly below their stated chance).
"""
from __future__ import annotations

import time
from typing import Dict, Optional, Tuple

NO_LEAN = 0.005                 # earned within half a point of 50%: no lean either way
PICKEM_FLOOR = 0.60             # Dec 2: the chance a pick'em leg needs before any page offers it as an edge. The
                                # payout break-even alone (~54-58%) wasn't enough: Pick6 / PrizePicks lines as first
                                # suggested, books-checked, 3-4 days -- said 54-57% hit 48.5%, said 57-60% hit 54.7%,
                                # said 60-65% hit 64.6% (n 147), 65%+ hit 65.0% (n 117). Revisit with more days.
LINE_MIN_PTS = 1.0              # a game "Line pick" needs the model this far off the line ...
LINE_MIN_GOALS = 0.25           # ... in hockey, in goals
_COLD_TTL = 3600
# Dec 2 (owner: "fix everything now" -- the edge study's decision 2): sportsbook player props in these sports lost 6-22%
# at every price since Nov 21 (NFL -11% agreeing with the books, NCAAF -6%, college basketball -16%), so they are
# paper only: shown with their reason, never a lean or a staked pick. Pick'em lines are judged by the pick'em bar.
PAPER_PROP_SPORTS = ("NFL", "NCAAF", "NCAAMB")
_cold_cache: Dict[str, Tuple[float, Dict]] = {}


def _f(x) -> Optional[float]:
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def earned_of(r: Dict) -> Optional[float]:
    for k in ("earned", "_earned", "chance"):
        v = _f(r.get(k))
        if v is not None:
            return v
    return None


def against_projection(r: Dict) -> bool:
    """The pick's side disagrees with its own projection by a real margin (1+ unit, or 15% of the line)."""
    side = r.get("side") or r.get("Side")
    proj, line = _f(r.get("projection") if r.get("projection") is not None else r.get("Projection")), \
        _f(r.get("line") if r.get("line") is not None else r.get("Line"))
    if side not in ("Over", "Under") or proj is None or line is None:
        return False
    margin = max(1.0, 0.15 * abs(line))
    return (side == "Over" and proj <= line - margin) or (side == "Under" and proj >= line + margin)


def market_side(r: Dict) -> Optional[float]:
    """The books' no-vig chance of the pick's side, when the row carries one (never for pick'em-only lines).
    Dec 2 (Week 1, item 1): on graded reads since Nov 21, reads whose side the books also favored returned +0.7% in
    the NBA against -3.6% when the books leaned the other way; NHL -3.2% vs -13.0%; NCAAF -6.3% vs -15.5%."""
    if r.get("pickem_only") or r.get("Pickem"):
        return None
    return _f(r.get("p_market") if r.get("p_market") is not None else r.get("MarketProb"))


# Dec 6 (owner OK, research/edge_hunt.py over 4,357 graded game leans): these lean types lose clearly -- NBA totals 41%
# of 217 (-47u), college football spreads 45% of 263 (-36u), college basketball totals 51% of 1,389 (-28u) at -110.
# Paused like an owner pause: still shown as the model's read, never as a pick. Revisit when a forward record says so.
EVIDENCE_PAUSED = {"NBA|Total", "NCAAF|Spread", "NCAAMB|Total",
                   "NHL|Spread"}    # Dec 6: puck-line leans hit 60% of 169 but their prices need 65% (-13u, both halves)
# ... and the model's spread lean on the HOME team (43-47% in NCAAMB, NCAAF and the NBA: home court overrated --
# the Fordham anomaly at scale). Road and underdog leans are the paper test (rule_scoreboard lean_road_mid / lean_dog).
HOME_SPREAD_PAPER = ("NCAAMB", "NCAAF", "NBA")


def home_spread_lean(w: Dict) -> bool:
    """The game's lean is the HOME team's spread in a league where home leans have been losing."""
    lg = w.get("league") or w.get("sport")
    best, game = str(w.get("best") or ""), str(w.get("game") or "")
    if lg not in HOME_SPREAD_PAPER or " @ " not in game or best.split(" ")[0] in ("Over", "Under"):
        return False
    home = game.split(" @ ", 1)[1].strip()
    return bool(home) and best.startswith(home)


def paused(sport: Optional[str], market: Optional[str]) -> bool:
    """The owner paused this sport x market (Morning orders), or the record did (EVIDENCE_PAUSED)."""
    if not sport or not market:
        return False
    if f"{sport}|{market}" in EVIDENCE_PAUSED:
        return True
    try:
        import shutoff as SO
        return f"{sport}|{market}" in (SO.owner_paused() or {})
    except Exception:                                           # noqa: BLE001
        return False


def cold_markets(sport: str, fetch=None) -> Dict[Tuple[str, str], Dict]:
    """(market, side) -> {"n", "hit", "said"}: the Analyst's cold markets for the sport, cached an hour."""
    hit = _cold_cache.get(sport)
    if fetch is None and hit and time.time() - hit[0] < _COLD_TTL:
        return hit[1]
    try:
        import analyst as A
        if fetch is None:
            import analyst_ledger as AL
            fetch = AL.fetch_calls
        rows = [r for r in (fetch(sport=sport) or []) if r.get("hit") is not None]
        out = A.cold_markets(rows)
    except Exception:                                           # noqa: BLE001
        out = {}
    if fetch is None:
        _cold_cache[sport] = (time.time(), out)
    return out


def cold(sport: Optional[str], market: Optional[str], side: Optional[str], table: Optional[Dict] = None) -> bool:
    if not sport or not market or not side:
        return False
    t = cold_markets(sport) if table is None else table
    return (market, side) in t


def why_not(r: Dict, sport: Optional[str] = None, cold_table: Optional[Dict] = None) -> Optional[str]:
    """None when the read is a lean worth showing; else the plain reason it isn't."""
    sp = sport or r.get("sport")
    e = earned_of(r)
    if e is not None and e < 0.5 + NO_LEAN:
        return "a coin flip, or the other side is likelier"
    if against_projection(r):
        return "against its own projection"
    mk_side = market_side(r)
    if mk_side is not None and mk_side < 0.5 - NO_LEAN:
        return "the books lean the other way"
    mk, sd = r.get("market") or r.get("Market"), r.get("side") or r.get("Side")
    if cold(sp, mk, sd, cold_table):
        return "a cold market — its calls have been running well below their stated chance"
    if paused(sp, mk):
        return "a market you paused"
    if sp in PAPER_PROP_SPORTS and not (r.get("pickem_only") or r.get("Pickem")):
        return "paper only — this sport's sportsbook props have lost at every price"
    return None


def lean_ok(r: Dict, sport: Optional[str] = None, cold_table: Optional[Dict] = None) -> bool:
    return why_not(r, sport, cold_table) is None


def line_gap_pts(w: Dict) -> Optional[float]:
    """How far the model is from the line of the game's line pick, in points (goals in hockey)."""
    best = str(w.get("best") or "")
    if not best:
        return None
    market = "Total" if best.split(" ")[0] in ("Over", "Under") else "Spread"
    z = (w.get("_gaps") or {}).get(market)
    if z is None:
        return None
    try:
        import pick_records as PR
        msd, tsd = PR._sd(w.get("league") or w.get("sport"))
    except Exception:                                           # noqa: BLE001
        return None
    return float(z) * (msd if market == "Spread" else tsd)


def line_pick_ok(w: Dict) -> bool:
    """Show "📏 Line pick" only when the model is a real distance off the line and the owner hasn't paused it."""
    best = str(w.get("best") or "")
    if not best:
        return False
    market = "Total" if best.split(" ")[0] in ("Over", "Under") else (w.get("bet_market") or "Spread")
    if paused(w.get("league") or w.get("sport"), market):
        return False
    if market == "Spread" and home_spread_lean(w):              # Dec 6: home leans are paper only
        return False
    gap = line_gap_pts(w)
    if gap is None:
        return True                                             # no gap on record: leave the page's own rules
    hockey = (w.get("league") or w.get("sport")) == "NHL"
    return gap >= (LINE_MIN_GOALS if hockey else LINE_MIN_PTS)


def pickem_bar(floor=None, needed=None) -> float:
    """The one bar a pick'em leg must clear on every page: the entry's break-even, its own price's, and PICKEM_FLOOR."""
    return max(_f(floor) or 0.0, _f(needed) or 0.0, PICKEM_FLOOR)


def entry_ok(chance, need=None) -> bool:
    """A pick'em leg is worth an Entry button only at or above its break-even."""
    c = _f(chance)
    if c is None:
        return False
    return c >= pickem_bar(None, need)
