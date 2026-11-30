"""
prop_moves.py -- the day's biggest pregame PROP line moves across the books, and quotes that look off (Nov 26).

Owner, Nov 26 ("build all 7", PropSeason pass 3, Lines tab):
  * Market watch: each player prop's line from today's first capture to the latest, per book (line_history, captured by
    the snapshot job). A move counts when two or more books moved the same way; the size is the books' median move.
    Only games that haven't started -- PropSeason's list mixes in live in-game lines (a -112 spread "moving" to
    +3500), which says nothing about the pregame market.
  * Looks off: a book whose price at a line is far from the other books' at the same line. Usually a stale quote the
    book hasn't refreshed, sometimes a posting error -- either way not a real better price, so the Test list's "best
    price" leaves it out (book_check.best_at_line).
"""
from __future__ import annotations

from datetime import datetime, timezone
from statistics import median
from typing import Dict, Iterable, List, Optional, Tuple

OFF_GAP = 0.08          # a book's implied chance 8+ points from the other books' median at the same line
MIN_BOOKS = 3           # need at least this many books at a line to call one of them off


def _ts(x) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def implied(price) -> Optional[float]:
    try:
        p = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < p < 100:
        return None
    return 100 / (p + 100) if p > 0 else -p / (-p + 100)


def moves(index: Dict[Tuple[str, str], List[Dict]], now: Optional[datetime] = None, side: str = "Over",
          min_books: int = 2) -> List[Dict]:
    """[{player, market, game, open, now, delta, books, pct}] biggest first, pregame only."""
    now = now or datetime.now(timezone.utc)
    out = []
    for (player, market), rows in (index or {}).items():
        per_book: Dict[str, List[Dict]] = {}
        game = first_start = None
        for r in rows:
            if str(r.get("side") or "").lower() != side.lower() or r.get("line") is None:
                continue
            start = _ts(r.get("commence_time"))
            cap = _ts(r.get("captured_at"))
            if start is None or start <= now or (cap is not None and cap >= start):
                continue                                        # started games and in-game captures never count
            per_book.setdefault(str(r.get("book")), []).append(r)
            game = game or r.get("game")
            first_start = first_start or start
        deltas = []
        opens, lasts = [], []
        for lst in per_book.values():
            lst.sort(key=lambda r: str(r.get("captured_at")))
            a, b = float(lst[0]["line"]), float(lst[-1]["line"])
            if a != b:
                deltas.append(b - a)
                opens.append(a)
                lasts.append(b)
        if len(deltas) < min_books:
            continue
        ups = sum(d > 0 for d in deltas)
        downs = len(deltas) - ups
        if min(ups, downs) > 0 and max(ups, downs) < min_books:
            continue                                            # books split -- no market move
        same = [d for d in deltas if (d > 0) == (ups >= downs)]
        if len(same) < min_books:
            continue
        d = median(same)
        o = median(opens)
        out.append({"player": player, "market": market, "game": game, "open": o, "now": o + d, "delta": d,
                    "books": len(same), "pct": abs(d) / max(abs(o), 1.0),
                    "start": first_start.isoformat() if first_start else None})
    return sorted(out, key=lambda m: -m["pct"])


def looks_off(books: Dict[str, float], gap: float = OFF_GAP, min_books: int = MIN_BOOKS) -> Dict[str, float]:
    """{book: how far its implied chance sits from the others' median} for books that look off at one line/side."""
    imp = {b: implied(p) for b, p in (books or {}).items()}
    imp = {b: v for b, v in imp.items() if v is not None}
    if len(imp) < min_books:
        return {}
    out = {}
    for b, v in imp.items():
        others = [x for k, x in imp.items() if k != b]
        m = median(others)
        if abs(v - m) >= gap:
            out[b] = v - m
    return out


def text(m: Dict) -> str:
    arrow = "▲" if m["delta"] > 0 else "▼"
    return (f"{m['player']} · {m['market']} {m['open']:g} → {m['now']:g} {arrow} {m['delta']:+g} "
            f"({m['books']} books)")


def market_names(sport: str) -> Dict[str, str]:
    """{'player_pass_yds': 'Pass Yards', ...} -- the snapshot job stores the books' market keys."""
    try:
        import sports
        return {v: k for k, v in (sports.get(sport).market_map or {}).items()}
    except Exception:                                           # noqa: BLE001
        return {}


def for_sports(sports_: Iterable[str], day: str, index_for=None, now: Optional[datetime] = None, n: int = 8) -> List[Dict]:
    """The day's biggest moves across the given sports."""
    out = []
    for sp in sports_:
        try:
            idx = index_for(sp, day) if index_for else __import__("line_history").sport_index(sp, since=day)
        except Exception:                                       # noqa: BLE001
            continue
        names = market_names(sp)
        out += [dict(m, sport=sp, market=names.get(m["market"], m["market"])) for m in moves(idx, now)]
    return sorted(out, key=lambda m: -m["pct"])[:n]


# --------------------------------------------------------------------------- saved once an hour (Nov 30)
# Live profile: Today spent ~1 s loading every line snapshot of the day to build this strip. The hourly capture job
# computes it once (save_today) and the page reads the short list back, dropping games that have started since.
SAVED_KEY = "propmoves:{day}"
SPORTS = ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB")
SAVED_FRESH_MIN = 120


def save_today(day: str, put=None, index_for=None, now: Optional[datetime] = None) -> int:
    now = now or datetime.now(timezone.utc)
    mv = for_sports(SPORTS, day, index_for=index_for, now=now, n=40)
    if put is None:
        import model_store as MS
        put = MS.save_setting
    put(SAVED_KEY.format(day=day), {"at": now.isoformat(timespec="seconds"), "moves": mv})
    return len(mv)


def saved(day: str, sports_: Iterable[str], get=None, now: Optional[datetime] = None, n: int = 8) -> Optional[List[Dict]]:
    """The saved list for `day`, games not yet started, these sports -- or None when nothing fresh is saved."""
    now = now or datetime.now(timezone.utc)
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        rec = get(SAVED_KEY.format(day=day)) or {}
        at = _ts(rec.get("at"))
        if not at or (now - at).total_seconds() > SAVED_FRESH_MIN * 60:
            return None
        want = set(sports_)
        out = [m for m in rec.get("moves") or [] if m.get("sport") in want
               and (_ts(m.get("start")) or now) > now]
        return out[:n]
    except Exception:                                           # noqa: BLE001
        return None
