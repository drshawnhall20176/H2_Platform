"""
scout.py -- the always-on spider for entry points (Dec 2, owner: "there should be a bot or spider always working in
the background to find entry points").

Every 20 minutes while games are on the board it prices tonight's player props at the venues that disagree most --
the main sportsbooks, the exchanges (Novig, ProphetX: peer-to-peer, no house margin) and the pick'em apps -- and logs
every ENTRY POINT it finds, first sighting only, as paper:

  * "vs_exchange"  -- a sportsbook price 3+ points of implied chance better than the exchanges' no-vig price
  * "stale_book"   -- a sportsbook price 3+ points better than the no-vig consensus of 3+ OTHER sportsbooks
  * "pickem_line"  -- a pick'em app line a full point (0.5 in low counts) easier than the sportsbooks' consensus line

Each entry keeps the time, minutes to the start, venue, price, anchor and edge. The nightly grade settles them from
the saved box-score actuals, and report() ranks the hunting grounds -- by kind, venue, sport, market, edge size and
time to the start -- so the platform learns where the soft corners really are before anything is sold. Nothing here
is a pick or a stake; a hunting ground graduates to the Official record only after it proves itself.
"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

KEY = "SCOUT:{sport}:{day}"
REPORT_KEY = "SCOUT:report"
SPORTS = ("NBA", "NHL", "NCAAMB")
EXCHANGES = ("novig", "prophetx")
SPORTSBOOKS = ("draftkings", "fanduel", "betmgm", "williamhill_us", "espnbet", "fanatics")
PICKEM = ("prizepicks", "underdog")
BOOKS = EXCHANGES + SPORTSBOOKS + PICKEM                        # 10 = one region of credits per market
EDGE = 0.03
WINDOW_H = 12
LOW_COUNT = 4.0


def imp(a) -> Optional[float]:
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def nv(over, under) -> Optional[float]:
    o, u = imp(over), imp(under)
    if o is None or u is None or o + u <= 0:
        return None
    return o / (o + u)


def parse(event: Dict) -> Dict[Tuple[str, str], Dict[float, Dict[str, Dict[str, float]]]]:
    """{(player, market): {line: {book: {"Over": price, "Under": price}}}} from one event's odds JSON -- every venue as
    given, exchanges and pick'em apps included."""
    out: Dict = {}
    for bm in event.get("bookmakers") or []:
        book = str(bm.get("key") or "").lower()
        for mk in bm.get("markets") or []:
            for oc in mk.get("outcomes") or []:
                side, player, point = oc.get("name"), oc.get("description"), oc.get("point")
                if side not in ("Over", "Under") or not player or point is None:
                    continue
                d = out.setdefault((player, mk.get("key")), {}).setdefault(float(point), {}).setdefault(book, {})
                if oc.get("price") is not None:
                    d[side] = oc["price"]
                else:
                    d.setdefault(side, None)
    return out


def consensus(lines: Dict[str, Dict[str, float]], books: Sequence[str], exclude: str = "") -> Tuple[Optional[float], int]:
    ps = [nv(v.get("Over"), v.get("Under")) for b, v in lines.items() if b in books and b != exclude]
    ps = [p for p in ps if p is not None]
    return (sum(ps) / len(ps), len(ps)) if ps else (None, 0)


def find(player: str, market: str, by_line: Dict[float, Dict[str, Dict[str, float]]]) -> List[Dict]:
    """Every entry point in one (player, market)."""
    out = []
    for line, lines in by_line.items():
        ex, n_ex = consensus(lines, EXCHANGES)
        for b in SPORTSBOOKS:
            for side in ("Over", "Under"):
                price = (lines.get(b) or {}).get(side)
                ip = imp(price)
                if ip is None:
                    continue
                if ex is not None:
                    fair = ex if side == "Over" else 1 - ex
                    if fair - ip >= EDGE:
                        out.append({"kind": "vs_exchange", "venue": b, "side": side, "line": line, "price": price,
                                    "anchor": round(fair, 4), "edge": round(fair - ip, 4)})
                c, n = consensus(lines, SPORTSBOOKS, exclude=b)
                if c is not None and n >= 3:
                    fair = c if side == "Over" else 1 - c
                    if fair - ip >= EDGE:
                        out.append({"kind": "stale_book", "venue": b, "side": side, "line": line, "price": price,
                                    "anchor": round(fair, 4), "edge": round(fair - ip, 4)})
    # pick'em: an app line easier than the sportsbooks' main line
    main = max(by_line, key=lambda ln: consensus(by_line[ln], SPORTSBOOKS)[1], default=None)
    if main is not None and consensus(by_line[main], SPORTSBOOKS)[1] >= 3:
        need = 0.5 if main < LOW_COUNT else 1.0
        for line, lines in by_line.items():
            for app in PICKEM:
                if app not in lines:
                    continue
                for side in ("Over", "Under"):
                    if side not in lines[app]:
                        continue
                    easier = (main - line) if side == "Over" else (line - main)
                    if easier >= need:
                        out.append({"kind": "pickem_line", "venue": app, "side": side, "line": line,
                                    "price": None, "anchor": main, "edge": round(easier, 2)})
    for o in out:
        o.update(player=player, market=market)
    return out


def _key(o: Dict) -> str:
    return f"{o['kind']}|{o['venue']}|{o['player']}|{o['market']}|{o['side']}|{o['line']}"


def scan(sport: str, api_key: str, now: Optional[datetime] = None, fetch_events=None, fetch_odds=None,
         get=None, save=None) -> Dict:
    """Prices tonight's games once and logs the entry points not seen before today. {"events", "found", "new"}."""
    import odds_api as O
    import sports
    import model_store as MS
    import pytz
    now = now or datetime.now(timezone.utc)
    sp = sports.get(sport)
    fetch_events = fetch_events or (lambda: O.fetch_events_all(api_key, sport=sp.odds_sport_key))
    fetch_odds = fetch_odds or (lambda eid: O.fetch_event_props(eid, api_key, list(sp.markets), sport=sp.odds_sport_key,
                                                                bookmakers=list(BOOKS))[0])
    get, save = get or MS.get_setting, save or MS.save_setting
    day = now.astimezone(pytz.timezone("US/Eastern")).date().isoformat()
    key = KEY.format(sport=sport, day=day)
    have = dict((get(key, None) or {}).get("rows") or {})
    found = new = n_ev = 0
    for e in fetch_events() or []:
        try:
            start = datetime.fromisoformat(str(e.get("commence_time")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if not (now < start <= now + timedelta(hours=WINDOW_H)):
            continue
        n_ev += 1
        try:
            js = fetch_odds(e["id"])
        except Exception:                                       # noqa: BLE001
            continue
        game = f"{e.get('away_team')} @ {e.get('home_team')}"
        for (player, market), by_line in parse(js or {}).items():
            for o in find(player, market, by_line):
                found += 1
                k = _key(o)
                if k in have:
                    continue
                have[k] = dict(o, sport=sport, game=game, kickoff=e.get("commence_time"),
                               seen=now.isoformat(timespec="seconds"),
                               mins_to_start=int((start - now).total_seconds() // 60))
                new += 1
    if new:
        save(key, {"rows": have, "updated": now.isoformat(timespec="seconds")})
    return {"events": n_ev, "found": found, "new": new}


# --------------------------------------------------------------------------- grading and the report
def _actuals(sport: str, day: str, get=None) -> Dict[Tuple[str, str], float]:
    """(normalized player, Odds API market key) -> the stat, from the morning review's graded reads."""
    import model_store as MS
    import props_engine as PE
    get = get or MS.get_setting
    rows = get(f"pg_graded:v1:{sport}:{day}", None) or []
    keymap = {}
    try:
        import player_props as PP
        keymap.update({k: v for k, v in PP.ODDS_MARKETS.items()})
    except Exception:                                           # noqa: BLE001
        pass
    try:
        import hockey_props as HP
        keymap.update({k: v.get("odds") for k, v in HP.MARKETS.items() if v.get("odds")})
    except Exception:                                           # noqa: BLE001
        pass
    out = {}
    for r in rows if isinstance(rows, list) else []:
        if r.get("actual") is None:
            continue
        mk = keymap.get(r.get("market"), r.get("market"))
        out[(PE.norm_name(r.get("player") or ""), mk)] = float(r["actual"])
    return out


def grade(sport: str, day: str, get=None, save=None) -> Dict[str, int]:
    import model_store as MS
    import props_engine as PE
    get, save = get or MS.get_setting, save or MS.save_setting
    key = KEY.format(sport=sport, day=day)
    cur = get(key, None) or {}
    rows = dict(cur.get("rows") or {})
    if not rows:
        return {"graded": 0, "rows": 0}
    act = _actuals(sport, day, get)
    g = 0
    for r in rows.values():
        if r.get("result"):
            continue
        a = act.get((PE.norm_name(r.get("player") or ""), r.get("market")))
        if a is None:
            continue
        if a == float(r["line"]):
            r["result"] = "push"
        else:
            r["result"] = "win" if (a > float(r["line"])) == (r["side"] == "Over") else "loss"
        g += 1
    save(key, dict(cur, rows=rows, graded_at=datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return {"graded": g, "rows": len(rows)}


def _units(r: Dict) -> Optional[float]:
    """Profit at the logged price; a pick'em line is scored at even money (its edge is the line, not a price)."""
    res = r.get("result")
    if res == "push":
        return 0.0
    if res not in ("win", "loss"):
        return None
    if r.get("price") is None:
        return 1.0 if res == "win" else -1.0
    a = float(r["price"])
    return (a / 100 if a > 0 else 100 / -a) if res == "win" else -1.0


def report(today: date, days: int = 14, get=None) -> List[Dict]:
    """Hunting grounds ranked: [{"ground", "n", "w", "l", "hit", "roi"}], best ROI first among those with 20+ graded."""
    import model_store as MS
    get = get or MS.get_setting
    rows = []
    for i in range(1, days + 1):
        d = (today - timedelta(days=i)).isoformat()
        for sp in SPORTS:
            rows += list(((get(KEY.format(sport=sp, day=d), None) or {}).get("rows") or {}).values())
    graded = [r for r in rows if r.get("result") in ("win", "loss")]
    groups: Dict[str, List[Dict]] = {}

    def add(name, r):
        groups.setdefault(name, []).append(r)
    for r in graded:
        eb = "3-5 pts" if (r.get("edge") or 0) < 0.05 else "5-8 pts" if r["edge"] < 0.08 else "8+ pts"
        tb = "<1 h" if (r.get("mins_to_start") or 0) < 60 else "1-4 h" if r["mins_to_start"] < 240 else "4 h+"
        add(f"{r['kind']}", r)
        add(f"{r['kind']} · {r['venue']}", r)
        add(f"{r['kind']} · {r['sport']}", r)
        if r["kind"] != "pickem_line":
            add(f"{r['kind']} · edge {eb}", r)
        add(f"{r['kind']} · {tb} before start", r)
    out = []
    for name, rs in groups.items():
        w = sum(r["result"] == "win" for r in rs)
        u = [x for x in (_units(r) for r in rs) if x is not None]
        out.append({"ground": name, "n": len(rs), "w": w, "l": len(rs) - w, "hit": w / len(rs),
                    "roi": sum(u) / len(u) if u else None})
    out.sort(key=lambda g: (g["n"] < 20, -(g["roi"] if g["roi"] is not None else -9)))
    return out


def main(argv=None) -> int:
    import os
    import pytz
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "grade":
        today = datetime.now(pytz.timezone("US/Eastern")).date()
        for i in (1, 2):
            d = (today - timedelta(days=i)).isoformat()
            for sp in SPORTS:
                print(f"scout grade {sp} {d}: {grade(sp, d)}")
        rep = report(today)
        import model_store as MS
        MS.save_setting(REPORT_KEY, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "grounds": rep})
        for g in rep[:12]:
            print(f"  {g['ground']:40s} n {g['n']:4d}  hit {g['hit']:.1%}  roi "
                  + ("—" if g["roi"] is None else f"{g['roi']:+.1%}"))
        return 0
    key = os.environ.get("ODDS_API_KEY", "")
    if not key:
        print("scout: ODDS_API_KEY isn't set")
        return 0
    for sp in [a for a in args if a in SPORTS] or SPORTS:
        try:
            print(f"scout {sp}: {scan(sp, key)}", flush=True)
        except Exception as e:                                  # noqa: BLE001
            print(f"scout {sp}: failed {type(e).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
