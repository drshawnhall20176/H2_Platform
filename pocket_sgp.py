"""
pocket_sgp.py -- the long-shot finder (Dec 1): side bets scoured from every player's alt ladder -- singles and
same-game parlays -- for the Owner Office.

Owner, Dec 1, after a $2 five-leg same-game parlay (Panthers-Bucs: Bucky Irving 2+ TDs, Bryce Young 270+ pass yards,
Chuba Hubbard 70+ rush, Baker Mayfield 20+ rush, Irving 160+ rush -- +37500, lost by 16 rushing yards on one leg):
"what I would like is for some kind of bot ... that would scour my longshots and then make suggestions on the owner
site that would identify selections like this ... much of these I found by navigating through the long shot
suggestions in the player cards ... the result of the bot should be both parlays as well as singles."

Source: the full alt ladders the long-shot scan prices every few hours (long_shots_scan.LADDER_KEY -- every rung of
every player in every game, the honest tail-corrected chance and the long shots' own record, the same numbers the
player cards show), not only the +400 list.

  SINGLES -- a rung worth more than its price at the honest chance (EV > 0), priced +SINGLE_MIN_PRICE or longer, an
             honest chance of SINGLE_MIN_CHANCE+, no flag, the model and the book agreeing on the player's normal
             night; one per player, tested markets first, then the most probable.
  SAME-GAME PARLAYS -- one per game, built like his ticket:
             * 1-2 ANCHORS: value long shots (EV > 0, +ANCHOR_MIN_PRICE or longer), tested markets first;
             * SUPPORT legs: the likeliest rungs in the same game (honest chance SUPPORT_MIN_CHANCE+, priced fair or
               better) -- the parts of the same game script most likely to hold;
             * no two legs that split one pie (same team, same yardage/rebound market: two backs' rush yards);
               the same player only when one leg is a touchdown market (yards and scores move together);
             * MIN_LEGS..MAX_LEGS legs.
             Priced as if the legs were independent (the books' own SGP price will be SHORTER than the legs
             multiplied). The page says the price his book has to pay for it to be worth it.

Every board's picks are kept the first time they're seen (later scans add new ones, never replace), and graded from the
box scores -- singles, parlays, and parlays that missed by ONE leg. Model picks only; nobody's bets.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Sequence

KEY = "pocketsgp:{sport}:{date}"
SPORTS = ("NFL", "NCAAF", "NBA", "NHL")
SINGLE_MIN_PRICE = 200
SINGLES_N = 8
SINGLE_MIN_CHANCE = 0.08          # Dec 1 dry run: ranking by value alone picked +2200-+2700 tails (5-7%) -- the model's
ANCHOR_MIN_CHANCE = 0.06          #   least reliable zone; the most probable value long shots first, as the site does
ANCHOR_MIN_PRICE = 250
MAX_ANCHORS = 2
SUPPORT_MIN_CHANCE = 0.55
SUPPORT_MIN_EV = -0.03
MIN_LEGS, MAX_LEGS = 3, 5
PARLAYS_N = 4
TD_MARKETS = ("Anytime TD", "Rush TDs", "Receiving TDs", "Touchdowns", "Goals")
# markets where two teammates share one pie: two legs from the same team in one of these lean against each other
SHARED = {"Rush Yards", "Receiving Yards", "Receptions", "Rush + Rec Yards", "Rebounds", "Assists", "Shots on Goal"}
SHARE_RATIO = 0.5                # teammates' main lines this close = they split the same work
STAKE_SINGLE = "$5 / 0.1 u"
STAKE_PARLAY = "$2"


def _f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def _lt():
    import longshot_ticket as LT
    return LT


def _ok(r: Dict) -> bool:
    """No flag (questionable, thin sample, far from the book) and the model and the book agree on his normal night."""
    if r.get("Flags"):
        return False
    try:
        import long_shots_scan as LSS
        return LSS.agrees(r)
    except Exception:                                           # noqa: BLE001
        return False


def _value(r: Dict, min_price: float, min_chance: float = 0.0) -> bool:
    return ((_f(r.get("Price")) or -9999) >= min_price and (_f(r.get("EV per $1")) or -1) > 0
            and (_f(r.get("Honest chance")) or 0) > max(min_chance, 0.0) and _ok(r))


def singles(rows: Iterable[Dict], n: int = SINGLES_N) -> List[Dict]:
    ok = [r for r in rows or [] if _value(r, SINGLE_MIN_PRICE, SINGLE_MIN_CHANCE)]
    ok.sort(key=lambda r: (not r.get("tested"), -(_f(r.get("Honest chance")) or 0), -(_f(r.get("EV per $1")) or 0)))
    out, seen = [], set()
    for r in ok:
        if r.get("Player") in seen:
            continue
        seen.add(r.get("Player"))
        out.append(dict(r, role="single"))
        if len(out) >= n:
            break
    return out


def _clash(leg: Dict, legs: Sequence[Dict]) -> bool:
    for x in legs:
        if x.get("Player") == leg.get("Player"):
            if x.get("Market") == leg.get("Market"):
                return True
            if not (x.get("Market") in TD_MARKETS or leg.get("Market") in TD_MARKETS):
                return True                                     # same player twice only as yards + a TD leg
        elif (x.get("Team") and x.get("Team") == leg.get("Team") and x.get("Market") == leg.get("Market")
              and leg.get("Market") in SHARED and _both_big(x, leg)):
            return True
    return False


def _both_big(a: Dict, b: Dict) -> bool:
    """Two teammates who both carry a real share of one market (two backs' rush yards) -- not a quarterback's
    scrambles beside the lead back's carries (his ticket: Mayfield 20+ with Irving 160+)."""
    la, lb = _f(a.get("Main line")), _f(b.get("Main line"))
    if not la or not lb:
        return True
    return min(la, lb) / max(la, lb) >= SHARE_RATIO


def parlay(game_rows: Sequence[Dict]) -> Optional[Dict]:
    """One same-game ticket from one game's ladder rows, or None."""
    anchors = [r for r in game_rows if _value(r, ANCHOR_MIN_PRICE, ANCHOR_MIN_CHANCE)]
    anchors.sort(key=lambda r: (not r.get("tested"), -(_f(r.get("Honest chance")) or 0)))
    legs: List[Dict] = []
    for r in anchors:
        if len(legs) >= MAX_ANCHORS:
            break
        if _clash(r, legs):                                     # his yards anchor + his TD anchor is allowed
            continue
        legs.append(dict(r, role="anchor"))
    if not legs:
        return None
    support = [r for r in game_rows if (_f(r.get("Honest chance")) or 0) >= SUPPORT_MIN_CHANCE
               and (_f(r.get("EV per $1")) if _f(r.get("EV per $1")) is not None else -1) >= SUPPORT_MIN_EV
               and _f(r.get("Price")) is not None and _ok(r)]
    support.sort(key=lambda r: (-(_f(r.get("Honest chance")) or 0), -(_f(r.get("EV per $1")) or 0)))
    for r in support:
        if len(legs) >= MAX_LEGS:
            break
        if _clash(r, legs):
            continue
        legs.append(dict(r, role="support"))
    if len(legs) < MIN_LEGS:
        return None
    s = _lt().summary(legs)
    fair = _lt().american(1 / s["model_p"]) if s["model_p"] else None
    anchors_txt = " and ".join(str(x.get("pick")) for x in legs if x["role"] == "anchor")
    return {"game": legs[0].get("game"), "time": legs[0].get("time"), "sport": legs[0].get("sport"),
            "legs": legs, **s, "fair_american": fair,
            "id": "|".join([str(legs[0].get("game"))] + sorted(str(x.get("pick")) for x in legs)),
            "story": f"Built on {anchors_txt}. The other legs are the likeliest pieces of the same game "
                     "script — each one holding makes the next a little more likely."}


def parlays(rows: Iterable[Dict], n: int = PARLAYS_N) -> List[Dict]:
    by: Dict[str, List[Dict]] = {}
    for r in rows or []:
        if r.get("game"):
            by.setdefault(r["game"], []).append(r)
    out = [t for t in (parlay(g) for g in by.values()) if t]
    out.sort(key=lambda t: (-(t["ev"] or 0), -(t["model_p"] or 0)))
    return out[:n]


def board(rows: Iterable[Dict]) -> Dict:
    rows = list(rows or [])
    return {"singles": singles(rows), "parlays": parlays(rows)}


# --------------------------------------------------------------------------- storage (first sighting) and grading
def _ms():
    import model_store as MS
    return MS


def load(sport: str, day: str, get: Optional[Callable] = None) -> Dict:
    try:
        return dict((get or _ms().get_setting)(KEY.format(sport=sport, date=str(day)[:10]), None) or {})
    except Exception:                                           # noqa: BLE001
        return {}


def merge(saved: Dict, new: Dict, at: str) -> Dict:
    """Keep every pick the first time it's seen: new singles (by pick) and one parlay per game (the first)."""
    out = {"singles": list(saved.get("singles") or []), "parlays": list(saved.get("parlays") or []),
           "at": saved.get("at") or at, "updated": at}
    have_s = {s.get("pick") for s in out["singles"]}
    for s in new.get("singles") or []:
        if s.get("pick") not in have_s:
            out["singles"].append(dict(s, seen=at))
            have_s.add(s.get("pick"))
    have_g = {p.get("game") for p in out["parlays"]}
    for p in new.get("parlays") or []:
        if p.get("game") not in have_g:
            out["parlays"].append(dict(p, seen=at))
            have_g.add(p.get("game"))
    return out


def save_ladder_and_board(sport: str, day: str, ladder: Sequence[Dict], at: str, get=None, put=None) -> Dict:
    """Called by the long-shot scan: saves the day's ladders (games already started keep their old rows) and adds the
    new board's first sightings to the saved board."""
    import long_shots_scan as LSS
    MS = _ms()
    get, put = get or MS.get_setting, put or MS.save_setting
    fresh = (LSS.recheck({"rows": list(ladder or [])}, sport) or {}).get("rows") or []
    key = LSS.LADDER_KEY.format(sport=sport, date=day)
    old = dict(get(key, None) or {})
    seen = {r.get("game") for r in fresh}
    rows = fresh + [r for r in old.get("rows") or [] if r.get("game") not in seen]
    put(key, {"at": at, "rows": rows})
    b = board(fresh)                                            # only games not started: what could still be bet
    put(KEY.format(sport=sport, date=day), merge(load(sport, day, get), b, at))
    return {"rungs": len(fresh), "singles": len(b["singles"]), "parlays": len(b["parlays"])}


def ladder(sport: str, day: str, get=None) -> List[Dict]:
    try:
        import long_shots_scan as LSS
        return list(((get or _ms().get_setting)(LSS.LADDER_KEY.format(sport=sport, date=day), None) or {})
                    .get("rows") or [])
    except Exception:                                           # noqa: BLE001
        return []


def grade(sport: str, day: str, get=None, put=None, grader: Optional[Callable] = None) -> Dict:
    """Grade a saved board from the box scores (long_shots_scan.grade_saved); saves once every pick has a result."""
    b = load(sport, day, get)
    if not b or b.get("graded"):
        return b
    try:
        import long_shots_scan as LSS
        g = grader or (lambda rows: LSS.grade_saved(rows, sport, day))
        sing = g(b.get("singles") or []) if b.get("singles") else []
        pars = []
        for p in b.get("parlays") or []:
            legs = g(p.get("legs") or [])
            pars.append(dict(p, legs=legs, result=_lt().result_of(legs),
                             missed=sum(1 for x in legs if x.get("Hit") == "❌")))
        done = all(s.get("Hit") in ("✅", "❌") for s in sing) and all(
            all(x.get("Hit") in ("✅", "❌") for x in p["legs"]) for p in pars)
        b = dict(b, singles=sing, parlays=pars, graded=done)
        if any(s.get("Hit") for s in sing) or any(p.get("result") for p in pars):
            (put or _ms().save_setting)(KEY.format(sport=sport, date=str(day)[:10]), b)
    except Exception:                                           # noqa: BLE001
        pass
    return b


def grade_recent(today: date, days: int = 3, sports: Sequence[str] = SPORTS) -> Dict[str, str]:
    out = {}
    for i in range(1, days + 1):
        d = (today - timedelta(days=i)).isoformat()
        for sp in sports:
            b = grade(sp, d)
            if b and (b.get("singles") or b.get("parlays")):
                r = record([b])
                out[f"{sp} {d}"] = (f"singles {r['s_w']}-{r['s_n'] - r['s_w']}, parlays {r['p_won']}-"
                                    f"{r['p_n'] - r['p_won']} ({r['p_near']} one leg short)")
    return out


def record(boards: Iterable[Dict]) -> Dict:
    """One unit a pick at its price: singles and parlays; near = parlays that missed by exactly one leg."""
    dec = _lt().dec
    out = {"s_n": 0, "s_w": 0, "s_units": 0.0, "p_n": 0, "p_won": 0, "p_units": 0.0, "p_near": 0, "legs": 0,
           "legs_hit": 0, "legs_expected": 0.0, "s_be": 0.0, "p_be": 0.0}    # Dec 5: break-even sums
    for b in boards or []:
        for s in b.get("singles") or []:
            if s.get("Hit") not in ("✅", "❌"):
                continue
            out["s_n"] += 1
            _d = dec(s.get("Price"))
            out["s_be"] += (1 / _d) if _d else 0.0
            if s["Hit"] == "✅":
                out["s_w"] += 1
                out["s_units"] += (dec(s.get("Price")) or 1) - 1
            else:
                out["s_units"] -= 1
        for p in b.get("parlays") or []:
            for x in p.get("legs") or []:
                if x.get("Hit") in ("✅", "❌"):
                    out["legs"] += 1
                    out["legs_hit"] += x["Hit"] == "✅"
                    out["legs_expected"] += float(x.get("Honest chance") or 0)
            if p.get("result") not in ("win", "loss"):
                continue
            out["p_n"] += 1
            out["p_be"] += (1 / p["dec"]) if p.get("dec") else 0.0
            if p["result"] == "win":
                out["p_won"] += 1
                out["p_units"] += (p.get("dec") or 1) - 1
            else:
                out["p_units"] -= 1
                out["p_near"] += p.get("missed") == 1
    return out


def history(today: date, days: int = 30, sports: Sequence[str] = SPORTS, get=None) -> List[Dict]:
    keys = [KEY.format(sport=sp, date=(today - timedelta(days=i)).isoformat())
            for i in range(1, days + 1) for sp in sports]
    try:
        got = _ms().get_settings(keys) if get is None else {k: get(k, None) for k in keys}
    except Exception:                                           # noqa: BLE001
        return []
    return [dict(v, _key=k) for k, v in (got or {}).items() if v]


def log_item(r: Dict, book: str = "draftkings") -> Optional[Dict]:
    """A ladder row as a todays_best.log_selection item."""
    if not r.get("player") or r.get("line") is None or _f(r.get("Price")) is None:
        return None
    return {"sport": r.get("sport"), "game": r.get("game"), "player": r.get("player"), "pid": r.get("pid"),
            "market": r.get("market"), "side": r.get("side") or "Over", "line": r.get("line"),
            "price": float(r["Price"]), "chance": r.get("Honest chance"), "book": book,
            "notes_extra": "long-shot-finder"}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`python pocket_sgp.py grade` -- grade the last three days' boards."""
    import pytz
    from datetime import datetime
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["grade"]:
        print(grade_recent(datetime.now(pytz.timezone("US/Eastern")).date()))
        return 0
    print("usage: python pocket_sgp.py grade")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
