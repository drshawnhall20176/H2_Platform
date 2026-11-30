"""
ev_board.py -- every price that beats the market's own fair price (Nov 29, owner: "build 1-3 and 6").

WHY: the morning review's fits give the model near-zero weight in many markets (NBA Points 0.05) because the books
have been the better number, and 76% of the platform's picks beat the closing line -- its edge is mostly PRICE. The
tools that make bettors money (line shoppers / +EV screeners) rank each book's price against a sharp no-vig
consensus. This is that, from the props feed the boards already pull (no new Odds API spend).

For one (player, market, line) and side, at book B:
  fair   = the no-vig chance of that side from the OTHER books that post BOTH sides at this exact line
           (leave-one-out, so a book's own off price can't vouch for itself), weighted toward the sharper prices:
           the low-margin exchanges (Novig, ProphetX) x2.0, FanDuel x1.5, everyone else x1.0
  EV     = fair x decimal(B's price) - 1           (per $1)
A row needs MIN_BOOKS others behind the fair price and EV of MIN_EV or more; EV of STALE_EV or more is flagged
"check the price" (usually a line that hasn't moved yet). One row per player/market/line/side: the best book.

The model plays no part in the number -- it shows beside it ("Model agrees?") so the two kinds of edge can be told
apart. Every row is kept at its first sighting (ev_signals) and graded from the box score the next morning, so the
board earns its own record.
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional, Sequence

MIN_BOOKS = 3            # other books behind the fair price
MIN_EV = 0.02            # 2% per $1
STALE_EV = 0.15
SHARP_WEIGHT = {"novig": 2.0, "prophetx": 2.0, "pinnacle": 3.0, "fanduel": 1.5}
EXCHANGES = ("novig", "prophetx")
# Nov 30 (pro-desk audit: 28 of the board's 51 graded rows were Bovada prices, 10-18 at -22% a bet, while the licensed
# books' rows were 11-12): the offshore books' props run on their own slow-moving lines -- their "edges" are mostly a
# stale number, not a mispriced one. Off the board by default (they still count toward the fair price).
OFFSHORE = ("bovada", "betonlineag", "mybookieag", "lowvig", "betus")
DISAGREE = 0.02          # the model's chance this far or more below the fair chance: flagged on the row
KIND = "ev_signal"
VER = 2                  # Nov 29: v2 = broken exchange quotes left out; rows kept before that are not in the record


def _dec(price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 1 + (a / 100 if a > 0 else 100 / -a)


def _imp(price) -> Optional[float]:
    d = _dec(price)
    return None if d is None else 1 / d


# Nov 29 (owner: Yves Missi, Dyson Daniels, Draymond Green "something is amiss"): the exchanges' feed carries many
# broken two-way quotes -- ProphetX +106 / -25000 on Missi's points (the two sides add to 148%), Novig +100 / -335 (127%)
# -- stale or one-sided order books, not markets. A pair counts only when its two sides add to a real market's total.
OVERROUND = (0.97, 1.12)
MAX_ABS = 1500


def valid_pair(o, u) -> bool:
    a, c = _imp(o), _imp(u)
    try:
        if abs(float(o)) > MAX_ABS or abs(float(u)) > MAX_ABS:
            return False
    except (TypeError, ValueError):
        return False
    return a is not None and c is not None and OVERROUND[0] <= a + c <= OVERROUND[1]


def two_way(offer: Dict) -> Dict[str, tuple]:
    """{book: (over price, under price)} for every book posting a VALID two-way price on this offer, exchanges
    included."""
    over, under = offer.get("over") or {}, offer.get("under") or {}
    out = {b: (over[b], under[b]) for b in set(over) & set(under) if valid_pair(over[b], under[b])}
    for ex in EXCHANGES:
        e = (offer.get("pickem") or {}).get(ex) or {}
        o, u = (e.get("over") or {}).get("price"), (e.get("under") or {}).get("price")
        if o is not None and u is not None and valid_pair(o, u):
            out[ex] = (o, u)
    return out


def fair_over(books: Dict[str, tuple], skip: Optional[str] = None) -> Optional[tuple]:
    """(weighted no-vig P(over), number of books) from every book but `skip`."""
    tot = w_sum = 0.0
    n = 0
    for b, (o, u) in books.items():
        if b == skip:
            continue
        a, c = _imp(o), _imp(u)
        if a is None or c is None or a + c <= 0:
            continue
        w = SHARP_WEIGHT.get(b, 1.0)
        tot += w * a / (a + c)
        w_sum += w
        n += 1
    return (tot / w_sum, n) if w_sum else None


def find(offers: Iterable[Dict], sport: str, market_names: Optional[Dict[str, str]] = None,
         min_books: int = MIN_BOOKS, min_ev: float = MIN_EV, books: Optional[Sequence[str]] = None,
         exclude: Sequence[str] = ()) -> List[Dict]:
    """+EV rows across the offers, best EV first. `books`: only these books' prices are offered (default: any);
    `exclude`: books whose prices are never offered (they still count toward the fair price)."""
    names = market_names or {}
    out = []
    for off in offers or []:
        tw = two_way(off)
        if len(tw) < min_books:
            continue
        for side in ("over", "under"):
            # only a book whose own two-sided quote is a real market can be the price (a lone side, or a side of a
            # broken pair, is not a bettable edge)
            prices = {b: (o if side == "over" else u) for b, (o, u) in tw.items()}
            best = None
            for b, price in prices.items():
                if (books and b not in books) or b in exclude:
                    continue
                d = _dec(price)
                f = fair_over(tw, skip=b)
                if d is None or f is None or f[1] < min_books:
                    continue
                fair = f[0] if side == "over" else 1 - f[0]
                ev = fair * d - 1
                if ev >= min_ev and (best is None or ev > best["ev"]):
                    best = {"book": b, "price": float(price), "fair": fair, "ev": ev, "n_books": f[1]}
            if best:
                mk = off.get("market")
                out.append({
                    "sport": sport, "player": off.get("player"), "market_key": mk, "market": names.get(mk, mk),
                    "side": "Over" if side == "over" else "Under", "line": off.get("point"),
                    "game": f"{off.get('away_team')} @ {off.get('home_team')}" if off.get("home_team") else None,
                    "kickoff": off.get("commence_time"), "event_id": off.get("event_id"),
                    **best, "fair_price": american(best["fair"]), "stale": best["ev"] >= STALE_EV})
    out.sort(key=lambda r: -r["ev"])
    return out


def model_disagrees(model: Optional[float], fair: Optional[float], gap: float = DISAGREE) -> bool:
    """True when the model reads the bet clearly worse than the market's fair chance."""
    try:
        return model is not None and fair is not None and float(model) <= float(fair) - gap
    except (TypeError, ValueError):
        return False


def american(p: Optional[float]) -> Optional[int]:
    if p is None or not 0 < p < 1:
        return None
    return int(round(-100 * p / (1 - p))) if p >= 0.5 else int(round(100 * (1 - p) / p))


# --------------------------------------------------------------------------- its own record
def key(day: str, r: Dict) -> str:
    return f"{str(day)[:10]}|{r['sport']}|{r['player']}|{r['market_key']}|{r['side']}|{r['line']}"


def record_new(day: str, rows: Iterable[Dict], now_iso: str, save=None) -> int:
    """Keep each row at its first sighting (a later refresh never overwrites it)."""
    items = {}
    for r in rows or []:
        if r.get("stale"):
            continue                                            # a price that hasn't caught up isn't a fair test
        items[key(day, r)] = json.dumps(dict(r, day=str(day)[:10], seen_at=now_iso, result=None, v=VER), default=str)
    if not items:
        return 0
    if save is None:
        import model_store as MS
        fn = getattr(MS, "add_blobs_once", None)
        if fn is None:
            return 0
        save = lambda it: fn(KIND, it)                          # noqa: E731
    return save(items) or 0


def load(since_day: str, get=None) -> List[Dict]:
    """Every kept row from since_day on (each with its "key")."""
    if get is None:
        import model_store as MS
        f = getattr(MS, "blobs_since", None)
        if f is None:
            return []
        get = lambda s: f(KIND, s)                              # noqa: E731
    out = []
    for k, v in (get(str(since_day)[:10]) or {}).items():
        try:
            r = json.loads(v)
        except (TypeError, ValueError):
            continue
        r["key"] = k
        out.append(r)
    return out


def grade_days(days: Iterable[str], fetch=None, get=None, save=None) -> int:
    """Grade the kept rows of `days` from the final box scores (pickem_slip.grade_lines does the box-score work: a
    push or an unfinished game stays open). Returns how many were graded."""
    import pickem_slip as PKS
    days = sorted({str(d)[:10] for d in days})
    if not days:
        return 0
    rows = [r for r in load(days[0], get) if r.get("day") in days and not r.get("result")]
    out = {}
    for d in days:
        todo = [r for r in rows if r["day"] == d and r.get("game")]
        if not todo:
            continue
        as_lines = [{"sport": r["sport"], "game": r["game"], "player": r["player"], "market": r["market"],
                     "side": "More" if r["side"] == "Over" else "Less", "app_line": r["line"], "_k": r["key"]}
                    for r in todo]
        by_key = {r["key"]: r for r in todo}
        for g in PKS.grade_lines(as_lines, d, fetch):
            r = by_key[g["_k"]]
            out[r["key"]] = json.dumps({k: v for k, v in dict(r, result="win" if g["hit"] else "loss",
                                                              actual=g.get("actual")).items() if k != "key"},
                                       default=str)
    if out:
        if save is None:
            import model_store as MS
            save = lambda it: MS.save_blobs(KIND, it)           # noqa: E731
        save(out)
    return len(out)


def record(rows: Iterable[Dict]) -> Dict:
    """{"n", "w", "l", "units", "roi"} -- graded rows at one unit each, at the price first shown."""
    n = w = 0
    units = 0.0
    for r in rows:
        if r.get("result") not in ("win", "loss") or int(r.get("v") or 1) < VER:
            continue
        n += 1
        if r["result"] == "win":
            w += 1
            units += (_dec(r.get("price")) or 1) - 1
        else:
            units -= 1
    return {"n": n, "w": w, "l": n - w, "units": units, "roi": units / n if n else None}
