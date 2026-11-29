"""
longshot_ticket.py -- the day's long-shot TICKET: a few legs from the long-shot scan, one per game (Nov 28).

Owner, Nov 28 (after a 4-leg NBA assists ticket built by hand from the scan for a Discord post): "is that a rule or
something that can generate a view that is separate from the normal long shots?" The recipe, made mechanical:
  1. start from the day's long-shot scan (long_shots_scan: alternate rungs +400 or longer, worth their price at the
     model's honest -- tail-corrected -- chance);
  2. tested markets only (long_shots_scan.TESTED: the ones that made money in testing);
  3. no flagged rows (questionable tonight, thin sample) and the model and the book agreeing on the player's normal
     night (long_shots_scan.agrees);
  4. the honest chance at least MIN_GAP above the book's;
  5. one leg per game (so the legs don't lean on each other), the most likely rung in each;
  6. the most likely legs, up to LEGS (fewer when fewer games qualify; under MIN_LEGS, no ticket).
It reports the ticket's chance at the model's numbers and at the price's, a "bigger payout" swap (the next rung up on
the leg where it adds the most value), who is out tonight in each leg's game (the story the scan doesn't tell), and a
post ready for Discord.

The first ticket of the day is saved (KEY) and graded from the box scores when the games end -- a paper record, so
the posts can say how these tickets have done. Model picks only; nobody's bets.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Sequence

LEGS = 4
MIN_LEGS = 3
MIN_GAP = 0.05
KEY = "lsticket:{sport}:{date}"
SPORTS = ("NBA", "NFL", "NCAAF")              # the sports with a tested long-shot market


def _ls():
    import long_shots_scan as LSS
    return LSS


def dec(price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 1 + (a / 100 if a > 0 else 100 / -a)


def american(d: Optional[float]) -> Optional[int]:
    if not d or d <= 1:
        return None
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def eligible(r: Dict, min_gap: float = MIN_GAP) -> bool:
    LSS = _ls()
    h, b = r.get("Honest chance"), r.get("Book says")
    if not r.get("tested") or r.get("Flags") or h is None or b is None or dec(r.get("Price")) is None:
        return False
    if h - b < min_gap or not LSS.agrees(r):
        return False
    return True


def _rung(r: Dict) -> Optional[float]:
    return _ls()._rung(r)


def summary(legs: Sequence[Dict]) -> Dict:
    p, d, bp = 1.0, 1.0, 1.0
    for r in legs:
        p *= float(r["Honest chance"])
        d *= dec(r["Price"])
        bp *= float(r["Book says"])
    return {"model_p": p, "dec": d, "american": american(d), "book_p": 1 / d if d else None, "book_each_p": bp,
            "ev": p * d - 1}


def build(rows: Iterable[Dict], legs: int = LEGS, min_legs: int = MIN_LEGS, min_gap: float = MIN_GAP) -> Optional[Dict]:
    """The ticket from one sport's scan rows, or None when fewer than min_legs games qualify."""
    rows = [r for r in rows or [] if r.get("game")]
    best: Dict[str, Dict] = {}
    for r in rows:
        if not eligible(r, min_gap):
            continue
        g = r["game"]
        cur = best.get(g)
        if cur is None or (r["Honest chance"], r.get("EV per $1") or 0) > (cur["Honest chance"], cur.get("EV per $1") or 0):
            best[g] = r
    chosen = sorted(best.values(), key=lambda r: -r["Honest chance"])[:legs]
    if len(chosen) < min_legs:
        return None
    chosen.sort(key=lambda r: (str(r.get("time") or ""), r.get("game") or ""))
    out = {"legs": [dict(r) for r in chosen], **summary(chosen)}
    out["bigger"] = bigger(out["legs"], rows)
    return out


def bigger(legs: Sequence[Dict], rows: Iterable[Dict]) -> Optional[Dict]:
    """The one-leg swap to the next rung up (same player and market, still worth its price) that adds the most value
    to the ticket: {"index", "from", "to", **summary}. None when no leg has a higher value rung."""
    rows = list(rows or [])
    base = summary(legs)
    best = None
    for i, leg in enumerate(legs):
        n = _rung(leg)
        ups = [r for r in rows if r.get("Player") == leg.get("Player") and r.get("Market") == leg.get("Market")
               and (_rung(r) or 0) > (n or 0) and (r.get("EV per $1") or 0) > 0 and not r.get("Flags")
               and r.get("Honest chance") and dec(r.get("Price"))]
        if not ups:
            continue
        nxt = min(ups, key=lambda r: _rung(r))
        swapped = list(legs[:i]) + [nxt] + list(legs[i + 1:])
        s = summary(swapped)
        gain = s["ev"] - base["ev"]
        if best is None or gain > best["gain"]:
            best = {"index": i, "from": leg.get("pick"), "to": dict(nxt), "gain": gain, **s}
    return best


# --------------------------------------------------------------------------- tonight's absences (the story)
def absences(sport: str, legs: Sequence[Dict], entries: Optional[List[Dict]] = None) -> Dict[str, List[str]]:
    """{game: ["Anthony Black (ORL)", ...]} -- regulars ruled OUT tonight on either team in each leg's game. The scan
    already prices the minutes and usage they leave (next man up); this says why a leg looks the way it does."""
    out: Dict[str, List[str]] = {}
    try:
        import injury_check as IC
        ents = IC.entries(sport) if entries is None else entries
        for leg in legs:
            g = leg.get("game") or ""
            if " @ " not in g or g in out:
                continue
            names = []
            for team in g.split(" @ ", 1):
                for e in IC.for_team(sport, team, ents):
                    if e.get("status") == "out":
                        names.append(f"{e['name']} ({e.get('abbr') or team})")
            out[g] = names[:4]
    except Exception:                                           # noqa: BLE001
        pass
    return out


# --------------------------------------------------------------------------- words
def _pct(p: Optional[float]) -> str:
    return "—" if p is None else f"{p:.0%}"


def one_in(p: Optional[float]) -> str:
    if not p:
        return "—"
    n = 1 / p
    return f"1 in {n:,.0f}" if n >= 10 else f"1 in {n:.1f}"


def discord_post(t: Dict, sport: str, outs: Optional[Dict[str, List[str]]] = None) -> str:
    lines = [f"🎯 H2 long-shot ticket — {sport}, {len(t['legs'])} legs ({t['american']:+,d})", ""]
    for leg in t["legs"]:
        why = ""
        o = (outs or {}).get(leg.get("game") or "")
        if o:
            why = f" — {', '.join(o[:2])} out tonight"
        lines.append(f"{leg.get('pick')} ({float(leg['Price']):+.0f}){why}")
    lines += ["", f"Every leg is off the H2 Long Shots scan in a market that's held up in testing, one per game.",
              f"Model: about {one_in(t['model_p'])} for all {len(t['legs'])} · the price: about {one_in(t['book_p'])}.",
              "", "A lotto ticket — small stakes. Each leg is a value play on its own too."]
    return "\n".join(lines)


# --------------------------------------------------------------------------- the paper record
def _ms():
    import model_store as MS
    return MS


def saved(sport: str, day: str, get: Optional[Callable] = None) -> Optional[Dict]:
    try:
        return (get or _ms().get_setting)(KEY.format(sport=sport, date=str(day)[:10]))
    except Exception:                                           # noqa: BLE001
        return None


def save_first(sport: str, day: str, ticket: Optional[Dict], at: str, get=None, put=None) -> bool:
    """Save the day's FIRST ticket (later scans never replace it -- the record is what a member could have bet)."""
    if not ticket or saved(sport, day, get):
        return False
    try:
        return bool((put or _ms().save_setting)(KEY.format(sport=sport, date=str(day)[:10]),
                                                dict(ticket, at=at, sport=sport, day=str(day)[:10], result=None)))
    except Exception:                                           # noqa: BLE001
        return False


def result_of(legs: Sequence[Dict]) -> Optional[str]:
    """'win' when every leg hit, 'loss' at the first miss, None while any leg is still open."""
    hits = [r.get("Hit") for r in legs]
    if any(h == "❌" for h in hits):
        return "loss"
    if hits and all(h == "✅" for h in hits):
        return "win"
    return None


def grade(sport: str, day: str, get=None, put=None, grader: Optional[Callable] = None) -> Optional[Dict]:
    """Grade a saved ticket from the box scores (long_shots_scan.grade_saved) and save the result. Never raises."""
    t = saved(sport, day, get)
    if not t or t.get("result"):
        return t
    try:
        legs = (grader or (lambda rows: _ls().grade_saved(rows, sport, day)))(t.get("legs") or [])
        res = result_of(legs)
        t = dict(t, legs=legs, result=res)
        if res:
            (put or _ms().save_setting)(KEY.format(sport=sport, date=str(day)[:10]), t)
    except Exception:                                           # noqa: BLE001
        pass
    return t


def grade_recent(today: date, days: int = 3, sports: Sequence[str] = SPORTS) -> Dict[str, Optional[str]]:
    out = {}
    for i in range(1, days + 1):
        d = (today - timedelta(days=i)).isoformat()
        for sp in sports:
            t = grade(sp, d)
            if t:
                out[f"{sp} {d}"] = t.get("result")
    return out


def record(tickets: Iterable[Dict]) -> Dict:
    """{"n", "won", "units", "legs", "legs_hit", "legs_expected", "open", "singles_units"} -- one unit a ticket at its
    price; singles_units = the same legs bet one unit each."""
    out = {"n": 0, "won": 0, "units": 0.0, "legs": 0, "legs_hit": 0, "legs_expected": 0.0, "open": 0,
           "singles_units": 0.0}
    for t in tickets:
        if not t:
            continue
        for leg in t.get("legs") or []:
            if leg.get("Hit") in ("✅", "❌"):
                out["legs"] += 1
                out["legs_hit"] += leg["Hit"] == "✅"
                out["legs_expected"] += float(leg.get("Honest chance") or 0)
                # Nov 28: the backtest's honest headline -- the legs as singles (NBA: +69% a bet on 43; the tickets
                # 0 of 12, as their 1-in-100s-to-1,000s odds say)
                out["singles_units"] += ((dec(leg.get("Price")) or 1) - 1) if leg["Hit"] == "✅" else -1
        r = t.get("result")
        if not r:
            out["open"] += 1
            continue
        out["n"] += 1
        if r == "win":
            out["won"] += 1
            out["units"] += (t.get("dec") or 1) - 1
        else:
            out["units"] -= 1
    return out


def history(sport: str, today: date, days: int = 60, get=None) -> List[Dict]:
    """The saved tickets of the last `days` days, newest first. Nov 29: one database query (get_settings), not 61."""
    ds = [(today - timedelta(days=i)).isoformat() for i in range(0, days + 1)]
    if get is None:
        try:
            got = _ms().get_settings([KEY.format(sport=sport, date=d) for d in ds])
            return [got[k] for k in (KEY.format(sport=sport, date=d) for d in ds) if got.get(k)]
        except Exception:                                       # noqa: BLE001
            pass
    out = []
    for d in ds:
        t = saved(sport, d, get)
        if t:
            out.append(t)
    return out
