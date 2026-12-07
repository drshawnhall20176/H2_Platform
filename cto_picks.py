"""
🧠 CTO Picks (Dec 7, owner: "On the owners site only have a tab called CTO picks where you and I can track your picks and
track over time (adds a fun element and make you have skin in the game)"). Owner Office only.

A CTO pick is a Bet Log ticket or single whose ticket name or notes start with "CTO" -- logged through the Bet Log like
any other bet, so the existing grader settles it. Paper picks (is_real_bet off) count toward the CTO's record too;
the money columns show what was actually staked.
"""
from typing import Dict, List, Optional, Sequence, Tuple

import betlog as BL

TAG = "CTO"
SINCE = "2026-12-06"          # the page counts from here


def is_cto(b: Dict) -> bool:
    t = str(b.get("ticket") or "").strip()
    n = str(b.get("notes") or "").strip()
    return t.upper().startswith(TAG) or n.upper().startswith(TAG)


def _day(b: Dict) -> str:
    return str(b.get("slate_date") or b.get("ts_placed") or "")[:10]


def _res(b: Dict) -> str:
    return BL._result(b)


def split(bets: List[Dict]) -> Dict[str, List[Dict]]:
    """{"cto": the CTO's money rows, "owner": the owner's other money rows since SINCE} -- headers and singles only
    (a parlay's legs carry no money)."""
    rows = [b for b in BL.money_bets(bets) if _day(b) >= SINCE]
    return {"cto": [b for b in rows if is_cto(b)], "owner": [b for b in rows if not is_cto(b)]}


def tally(rows: List[Dict], day: Optional[str] = None) -> Dict:
    """{w, l, p, open, staked, pnl, roi, n} -- one row per ticket or single. A Flex entry that paid back part of its
    stake still counts as a loss in W-L; its money is what it paid."""
    xs = [b for b in rows if day is None or _day(b) == day]
    w = sum(_res(b) == "win" for b in xs)
    l = sum(_res(b) == "loss" for b in xs)
    p = sum(_res(b) in ("push", "void") for b in xs)
    settled = [b for b in xs if _res(b)]
    pnl = sum(BL.bet_pnl(b) or 0.0 for b in settled)
    staked = sum(float(b.get("stake") or 0.0) for b in settled)
    return {"w": w, "l": l, "p": p, "open": len(xs) - len(settled), "n": len(xs), "staked": staked,
            "pnl": round(pnl, 2), "roi": (pnl / staked) if staked else None, "units": None}


def legs_of(bets: List[Dict], ticket: str) -> List[Dict]:
    return [b for b in BL.group_tickets(bets).get(ticket, []) if not BL.is_parlay_header(b)]


def leg_record(bets: List[Dict], rows: List[Dict]) -> Dict:
    """Every leg of the CTO's tickets, plus his singles, as picks: {w, l, p, open}. How often the reads were right,
    whatever the tickets paid."""
    picks: List[Dict] = []
    for b in rows:
        if BL.is_parlay_header(b):
            picks += legs_of(bets, BL._ticket(b))
        else:
            picks.append(b)
    return {"w": sum(_res(b) == "win" for b in picks), "l": sum(_res(b) == "loss" for b in picks),
            "p": sum(_res(b) in ("push", "void") for b in picks), "open": sum(not _res(b) for b in picks),
            "n": len(picks)}


# =========================================================================== Dec 7: the CTO's own record
# Owner (Dec 7): "I would widen the singles to a max of 6 ... pickems are always 6 to fit the pick 6 and prizepicks
# models. Also I would like to know when you submit your picks ... and the win loss tracking should be the same as the
# other elements." The CTO's picks are a pick ledger like the official card's (pick_ledger.py): captured before the
# game at the price posted, graded from the box score each morning, never edited. Singles: kind "cto"; pick'em legs:
# kind "ctopk" (one row per leg, graded by the app board's grader). One unit a single. No owner money here -- what
# the owner bets on a CTO pick stays in his Bet Log.
import json
import sys
from datetime import date, datetime, timedelta, timezone

KIND_SINGLE = "cto"
KIND_PICKEM = "ctopk"
LEDGER_SINCE = "2026-12-07"
LEDGER_SPORTS = ("NFL", "NBA", "NCAAMB", "NHL", "NCAAF", "WNBA")
MAX_SINGLES = 6
ENTRY_LEGS = 6
APPS = ("prizepicks", "pick6")
SUBMIT_KEY = "cto:submitted:{day}"


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _resolve_game(day: str, sport: str, game: str, rows=None) -> Optional[Dict]:
    """The game record (game_id, kickoff) for 'Away @ Home' on `day`."""
    import pick_ledger as PL
    import todays_best as TB
    rows = rows if rows is not None else TB.winner_rows(day, leagues=[sport])
    want = str(game or "").lower().replace(" ", "")
    for r in rows or []:
        g = str(r.get("game") or "").lower().replace(" ", "")
        if g and (g == want or (want and (want in g or g in want))):
            rec = r.get("_rec") or {}
            return {"game_id": rec.get("game_id"), "kickoff": rec.get("kickoff"), "game": r.get("game")}
    return None


def validate(sub: Dict, now: Optional[datetime] = None, resolve=None) -> Tuple[Dict[Tuple[str, str], List[Dict]], List[str]]:
    """{(kind, sport): ledger rows} and problems, from a submission:
    {"day": "YYYY-MM-DD", "singles": [prop: {sport, player, pid?, market, side, line, price, book, game, kickoff} |
     game line: {sport, game, market: Spread|Total|Moneyline, side: home|away|over|under, line, price, book, kickoff}],
     "entries": [{"app": "prizepicks"|"pick6", "legs": [6 x {sport, player, market, side, line, game, kickoff}]}]}.
    Nothing that has started is taken; more than MAX_SINGLES singles, or an entry that isn't ENTRY_LEGS legs, is refused."""
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    day = str(sub.get("day") or "")[:10]
    errs: List[str] = []
    out: Dict[Tuple[str, str], List[Dict]] = {}
    try:
        date.fromisoformat(day)
    except ValueError:
        return {}, ["day must be YYYY-MM-DD"]
    singles, entries = list(sub.get("singles") or []), list(sub.get("entries") or [])
    if len(singles) > MAX_SINGLES:
        errs.append(f"{len(singles)} singles -- the cap is {MAX_SINGLES} a slate")
    for i, s in enumerate(singles):
        sp = s.get("sport")
        if sp not in LEDGER_SPORTS:
            errs.append(f"single {i + 1}: sport {sp!r} isn't tracked")
            continue
        if _num(s.get("price")) is None:
            errs.append(f"single {i + 1}: needs the American price")
            continue
        row = {"sport": sp, "price": int(_num(s["price"])), "book": s.get("book") or "", "game": s.get("game"),
               "kickoff": s.get("kickoff"), "time": s.get("time"), "kind": KIND_SINGLE}
        if s.get("market") in ("Spread", "Total", "Moneyline") and not s.get("player"):
            g = (resolve or _resolve_game)(day, sp, s.get("game"))
            if not g or g.get("game_id") is None:
                errs.append(f"single {i + 1}: no game record for {s.get('game')!r}")
                continue
            side = str(s.get("side") or "").lower()
            if side not in ("home", "away", "over", "under"):
                errs.append(f"single {i + 1}: a game line's side is home / away / over / under")
                continue
            row.update(game_id=g["game_id"], kickoff=row["kickoff"] or g.get("kickoff"), game=g.get("game") or row["game"],
                       money_market=s["market"], money_side=side, money_line=_num(s.get("line")), league=sp,
                       pick=f"{s.get('game')} {s['market']} {side} {s.get('line') or ''}".strip())
        else:
            if s.get("side") not in ("Over", "Under") or _num(s.get("line")) is None or not s.get("player"):
                errs.append(f"single {i + 1}: a prop needs player, market, side Over/Under and line")
                continue
            row.update(player=s["player"], pid=s.get("pid"), market=s.get("market"), side=s["side"],
                       line=_num(s["line"]), pick=f"{s['player']} {s['side']} {s['line']} {s.get('market')}")
        if PL.started(day, row, now):
            errs.append(f"single {i + 1}: {row.get('pick')} has already started")
            continue
        out.setdefault((KIND_SINGLE, sp), []).append(row)
    for j, e in enumerate(entries):
        app, legs = str(e.get("app") or "").lower(), list(e.get("legs") or [])
        if app not in APPS:
            errs.append(f"entry {j + 1}: app must be one of {APPS}")
            continue
        if len(legs) != ENTRY_LEGS:
            errs.append(f"entry {j + 1}: {len(legs)} legs -- pick'em entries are {ENTRY_LEGS}")
            continue
        eid = f"{app}-{day}-{j + 1}"
        for k, L in enumerate(legs):
            sp = L.get("sport")
            row = {"sport": sp, "player": L.get("player"), "market": L.get("market"), "side": L.get("side"),
                   "line": _num(L.get("line")), "game": L.get("game"), "kickoff": L.get("kickoff"), "app": app,
                   "entry": eid, "kind": KIND_PICKEM,
                   "pick": f"{L.get('player')} {L.get('side')} {L.get('line')} {L.get('market')}"}
            if sp not in LEDGER_SPORTS or row["side"] not in ("Over", "Under") or row["line"] is None:
                errs.append(f"entry {j + 1} leg {k + 1}: needs a tracked sport, side Over/Under and line")
                continue
            if PL.started(day, row, now):
                errs.append(f"entry {j + 1} leg {k + 1}: {row['pick']} has already started")
                continue
            out.setdefault((KIND_PICKEM, sp), []).append(row)
    return out, errs


def submit(sub: Dict, now: Optional[datetime] = None, add=None, save=None, get=None, resolve=None) -> Dict:
    """Validates and records a submission; nothing is recorded when anything is wrong. {"ok", "errors", "singles",
    "legs", "at"}."""
    import model_store as MS
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    rows, errs = validate(sub, now, resolve)
    if errs:
        return {"ok": False, "errors": errs}
    day = str(sub["day"])[:10]
    n_s = n_l = 0
    for (kind, sp), rs in rows.items():
        n = (add or PL.add)(kind, sp, day, rs, now)
        if kind == KIND_SINGLE:
            n_s += n
        else:
            n_l += n
    key = SUBMIT_KEY.format(day=day)
    log = list(((get or MS.get_setting)(key)) or [])
    log.append({"at": now.isoformat(timespec="seconds"), "singles": n_s, "legs": n_l,
                "entries": len(sub.get("entries") or [])})
    (save or MS.save_setting)(key, log)
    return {"ok": True, "errors": [], "singles": n_s, "legs": n_l, "at": now.isoformat(timespec="seconds")}


def submissions(day: str, get=None) -> List[Dict]:
    import model_store as MS
    try:
        return list(((get or MS.get_setting)(SUBMIT_KEY.format(day=day))) or [])
    except Exception:                                           # noqa: BLE001
        return []


def ledger_rows(day: str, kind: str = KIND_SINGLE, get=None) -> List[Dict]:
    import pick_ledger as PL
    out: List[Dict] = []
    for sp in LEDGER_SPORTS:
        out += PL.rows(kind, sp, day, get)
    return out


def ledger_tally(rows: Sequence[Dict]) -> Dict:
    """{w, l, p, units, be, n, open} -- one unit a pick at its price (pick'em legs at the 6-pick break-even, -122)."""
    w = l = p = op = 0
    units = be = 0.0
    for r in rows:
        res = r.get("result")
        if res not in ("win", "loss"):
            p += res in ("push", "void")
            op += not res
            continue
        price = r.get("price") if r.get("price") is not None else (-122 if r.get("app") else -110)
        d = BL.american_to_decimal(price)
        w += res == "win"
        l += res == "loss"
        units += (d - 1) if res == "win" else -1.0
        be += 1 / d
    return {"w": w, "l": l, "p": p, "units": round(units, 2), "be": be, "n": w + l, "open": op}


def ledger_record(start: str, end: str, kind: str = KIND_SINGLE, get=None) -> Dict:
    rows: List[Dict] = []
    d0, d1 = date.fromisoformat(max(start, LEDGER_SINCE)), date.fromisoformat(end)
    while d0 <= d1:
        rows += ledger_rows(d0.isoformat(), kind, get)
        d0 += timedelta(days=1)
    return ledger_tally(rows)


def entry_results(day: str, get=None) -> List[Dict]:
    """Each pick'em entry: {"entry", "app", "hits", "misses", "open", "pushes"}."""
    by: Dict[str, Dict] = {}
    for r in ledger_rows(day, KIND_PICKEM, get):
        e = by.setdefault(r.get("entry") or "?", {"entry": r.get("entry"), "app": r.get("app"), "hits": 0,
                                                  "misses": 0, "open": 0, "pushes": 0})
        res = r.get("result")
        e["hits" if res == "win" else "misses" if res == "loss" else "pushes" if res in ("push", "void") else
          "open"] += 1
    return list(by.values())


def main(argv=None) -> int:
    """python cto_picks.py submit '<json>'  (prints counts only)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) >= 2 and argv[0] == "submit":
        try:
            sub = json.loads(argv[1])
        except ValueError as exc:
            print(f"CTO submit: not JSON ({exc})")
            return 2
        got = submit(sub)
        if not got["ok"]:
            print("CTO submit refused:\n- " + "\n- ".join(got["errors"]))
            return 1
        print(f"CTO submit: {got['singles']} single(s), {got['legs']} pick'em leg(s) recorded at {got['at']}")
        return 0
    print("usage: python cto_picks.py submit '<json>'")
    return 2


if __name__ == "__main__":
    sys.exit(main())
