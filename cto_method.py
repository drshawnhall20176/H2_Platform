"""cto_method.py -- Dec 11 (owner: "option 3 for sure ... the CTO is a competition of AI vs me"; "build it now and
refresh the picks").

The CTO's own method, fixed so its record is honest, and different from the Capper Filter on purpose:

  Capper Filter (capper_filter.py) -- MARKET-LED: the sharp books' no-vig chance must beat the best retail price; the
                                      model only has to agree.
  CTO (this)                       -- MODEL-LED: the platform's model chance must beat the best retail price's
                                      break-even by MODEL_EDGE_MIN; the sharp books only have to not strongly
                                      disagree (their chance no more than SHARP_SLACK under the break-even).

Both read the same rows (props with a sharp price and at least two retail books, today's model reads, the injury
report), so the difference in their records is the difference in the method, nothing else. Same news check, one play
per game, games starting at least START_BUFFER_MIN out; the CTO takes the MAX_PICKS biggest model edges of the day
across every league.

MODEL_EDGE_MIN is higher than the filter's EDGE_MIN on purpose: the Dec 7 calibration check found the model's stated
chance running above actual hit rates, so a model edge needs more room than a market edge.

    python cto_method.py            # dry run: print today's CTO picks (model data only)
    python cto_method.py submit     # record them in the CTO ledger (cto_picks.submit), the same validated path
    python cto_method.py submit --replace-today   # first clear today's CTO singles not yet started (owner-approved
                                                  # refresh, Dec 11)
Each run is saved under `cto_method:{day}` (newest last). The Actions log prints the picks (model and market data
only, never the owner's bets).
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple

KEY = "cto_method:{day}"
SPORTS = ("NBA", "NHL", "NCAAMB", "NFL")
MODEL_EDGE_MIN = 0.04
SHARP_SLACK = 0.02
MAX_PICKS = 6
START_BUFFER_MIN = 30


def screen(sharp_rows: Iterable[Dict], reads: Dict[Tuple[str, str], Dict], norm: Callable[[str], str],
           injury: Callable[[str], Optional[str]], has_report: bool = True) -> Dict:
    """The CTO's model-led screen over one league's rows -> {"stats": {...}, "cands": [...]}, biggest model edge
    first. Pure (tested in test_cto_method.py)."""
    import capper_filter as CF
    rows = list(sharp_rows)
    stats = {"priced": len(rows), "model_read": 0, "model_edge": 0, "sharp_ok": 0, "news_ok": 0}
    cands: List[Dict] = []
    for r in rows:
        price = r.get("best_price")
        if price is None:
            continue
        rd = reads.get((norm(r["player"]), r["market"]))
        if not rd or rd.get("line") is None or abs(float(rd["line"]) - float(r["line"])) > 1e-9:
            continue                                            # the model's chance is for its own line only
        side = str(r["side"])
        mch = CF._side_chance(rd, side)
        if mch is None:
            continue
        stats["model_read"] += 1
        be = CF.break_even(price)
        edge = mch - be
        if edge < MODEL_EDGE_MIN:
            continue
        stats["model_edge"] += 1
        sharp = r.get("sharp")
        if sharp is not None and float(sharp) < be - SHARP_SLACK:
            continue
        stats["sharp_ok"] += 1
        status = injury(r["player"]) if has_report else None
        if status and any(b in str(status).lower() for b in CF.BAD_STATUS):
            continue
        stats["news_ok"] += 1
        cands.append({"player": r["player"], "market": r["market"], "side": side, "line": float(r["line"]),
                      "price": int(round(float(price))), "book": r.get("best_book") or "", "game": r.get("game"),
                      "kickoff": r.get("kickoff"), "model": round(mch, 4), "break_even": round(be, 4),
                      "sharp": None if sharp is None else round(float(sharp), 4), "edge": round(edge, 4),
                      "projection": rd.get("projection"), "team": rd.get("team"),
                      "news": (status or "clear") if has_report else "no injury report (college)"})
    cands.sort(key=lambda c: -c["edge"])
    return {"stats": stats, "cands": cands}


def choose(leagues: Dict[str, Dict], max_picks: int = MAX_PICKS) -> List[Dict]:
    """The day's picks: biggest model edge first across every league, one per game, at most max_picks."""
    pool = [dict(c, sport=sk) for sk, res in leagues.items() for c in (res.get("cands") or [])]
    pool.sort(key=lambda c: -c["edge"])
    games, out = set(), []
    for c in pool:
        if c["game"] in games:
            continue
        games.add(c["game"])
        out.append(c)
        if len(out) >= max_picks:
            break
    return out


def run(day: Optional[str] = None, now: Optional[datetime] = None, save: bool = True) -> Dict:
    """Screens every league with props today; saves the run. -> {"at", "day", "leagues", "picks"}."""
    import best_bets_data as BBD
    import ev_board as EV
    import injury_check as IC
    import model_store as MS
    import model_view as MV
    import sports
    now = now or datetime.now(timezone.utc)
    day = day or (now - timedelta(hours=5)).strftime("%Y-%m-%d")
    api = os.environ.get("ODDS_API_KEY")
    out = {"at": now.isoformat(timespec="seconds"), "day": day, "leagues": {}}
    cut = now + timedelta(minutes=START_BUFFER_MIN)
    for sk in SPORTS:
        try:
            offers = BBD.fetch_generic_offers(sk, day, api) or []
        except Exception as e:                                  # noqa: BLE001
            out["leagues"][sk] = {"error": type(e).__name__, "cands": []}
            continue
        live = [o for o in offers if not o.get("commence_time")
                or datetime.fromisoformat(str(o["commence_time"]).replace("Z", "+00:00")) > cut]
        names = {v: k for k, v in (sports.get(sk).market_map or {}).items()}
        rows = EV.sharp_vs_retail(live, sk, names, gap=0.0, min_retail=2)
        res = screen(rows, MV.latest_reads(sk, day), MV.norm_name, lambda p, _s=sk: IC.status(_s, p),
                     has_report=IC.covered(sk))
        res["stats"] = dict({"props": len(live)}, **res["stats"])
        out["leagues"][sk] = res
    out["picks"] = choose(out["leagues"])
    if save:
        key = KEY.format(day=day)
        log = list(MS.get_setting(key, None) or [])
        slim = dict(out, leagues={k: dict(v, cands=(v.get("cands") or [])[:8]) for k, v in out["leagues"].items()})
        log.append(slim)
        MS.save_setting(key, log[-6:])
    return out


def submission(day: str, picks: List[Dict]) -> Dict:
    return {"day": day, "entries": [],
            "singles": [{k: p.get(k) for k in ("sport", "player", "market", "side", "line", "price", "book", "game",
                                                "kickoff")} for p in picks]}


def clear_unstarted(day: str, now: Optional[datetime] = None) -> int:
    """Removes today's CTO singles whose games haven't started (the owner-approved refresh). Started ones stay: a
    pick that's already in play is on the record."""
    import cto_picks as CP
    import model_store as MS
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    n = 0
    for sp in CP.LEDGER_SPORTS:
        key = PL.KEY.format(kind=CP.KIND_SINGLE, sport=sp, day=day)
        cur = MS.get_setting(key, None) or {}
        rows = dict(cur.get("rows") or {})
        keep = {k: v for k, v in rows.items() if PL.started(day, v, now)}
        if len(keep) != len(rows):
            n += len(rows) - len(keep)
            PL._save(key, dict(cur, rows=keep))
    return n


def _line(p: Dict) -> str:
    sharp = "—" if p.get("sharp") is None else f"{p['sharp']:.1%}"
    return (f"{p['sport']} · {p['player']} {p['side']} {p['line']:g} {p['market']} {p['price']:+d} ({p['book']}) · "
            f"{p.get('game')} · model {p['model']:.1%} vs break-even {p['break_even']:.1%} (edge {p['edge']:+.1%}) · "
            f"sharp {sharp}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    submit = bool(argv) and argv[0] == "submit"
    res = run(save=submit)
    for sk, lg in res["leagues"].items():
        print(f"{sk}: {lg.get('stats') or lg.get('error')}")
    print(f"CTO picks ({len(res['picks'])}):")
    for p in res["picks"]:
        print("  " + _line(p))
    if not submit:
        return 0
    if "--replace-today" in argv:
        print(f"cleared {clear_unstarted(res['day'])} unstarted CTO singles for {res['day']}")
    if not res["picks"]:
        print("nothing cleared the CTO's screen: nothing submitted")
        return 0
    import cto_picks as CP
    out = CP.submit(submission(res["day"], res["picks"]))
    print(f"submitted: ok={out['ok']} singles={out.get('singles')} errors={out.get('errors')}")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main())
