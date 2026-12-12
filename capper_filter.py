"""capper_filter.py -- Dec 10 (owner: "Capper Filter", run at 4:00 PM and 6:15 PM daily, the table refreshed each time).

The professional capper's funnel, built ONCE so every user of it gets the same list: the 4:00 / 6:15 PM job, the
CTO Picks page, and the CTO's own daily picks (which submit from this list, so the CTO record is exactly what the
filter showed). For each league's player props that haven't started:

  1. price first   -- the sharp books' (exchanges, Pinnacle, FanDuel) no-vig chance vs the best retail price;
                      the sharp chance must beat that price's break-even by EDGE_MIN
  2. model agrees  -- the model's saved read leans the same side, and (same line) its chance is at or above the
                      price's break-even (Dec 11, owner: "tighten" -- the old 2-point slack let a pick through with
                      the model leaning the other way); at another line its projection must sit on that side
  3. news check    -- nobody listed out / doubtful / questionable (college has no injury report: said so)
  4. exposure      -- one play per game, at most PER_LEAGUE per league, biggest edge first

Each run is saved (`capper_filter:{day}`, newest last) and its plays go in the pick ledger as kind "capper", graded
each morning with the other ledgers (first sighting wins, so a play the 6:15 run adds is graded from 6:15).
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple

KIND = "capper"
KEY = "capper_filter:{day}"
SPORTS = ("NBA", "NHL", "NCAAMB", "NFL")
EDGE_MIN = 0.02
MODEL_SLACK = 0.0            # Dec 11 (owner): no slack -- the model must clear the break-even itself
PER_LEAGUE = 6
START_BUFFER_MIN = 20          # leave out games starting within this many minutes
BAD_STATUS = ("out", "doubt", "question")


def break_even(price: float) -> float:
    p = float(price)
    return (-p / (-p + 100.0)) if p < 0 else 100.0 / (p + 100.0)


def _side_chance(read: Dict, side: str) -> Optional[float]:
    ch = read.get("chance")
    if ch is None:
        return None
    return float(ch) if str(read.get("side") or "").lower() == str(side).lower() else 1.0 - float(ch)


def screen(sharp_rows: Iterable[Dict], reads: Dict[Tuple[str, str], Dict], norm: Callable[[str], str],
           injury: Callable[[str], Optional[str]], has_report: bool = True,
           per_league: int = PER_LEAGUE) -> Dict:
    """The funnel over one league's sharp-vs-retail rows. -> {"stats": {...}, "picks": [...], "passes": [...]}.
    Pure: everything it needs is passed in (tested in test_capper_filter.py)."""
    rows = list(sharp_rows)
    stats = {"sharp_priced": len(rows), "price_edge": 0, "model_agrees": 0, "news_ok": 0}
    cands: List[Dict] = []
    for r in rows:
        price = r.get("best_price")
        if price is None or r.get("sharp") is None:
            continue
        be = break_even(price)
        edge = float(r["sharp"]) - be
        if edge < EDGE_MIN:
            continue
        stats["price_edge"] += 1
        rd = reads.get((norm(r["player"]), r["market"]))
        if not rd or rd.get("line") is None:
            continue
        side = str(r["side"])
        if abs(float(rd["line"]) - float(r["line"])) < 1e-9:
            mch = _side_chance(rd, side)
            if mch is None or mch < be - MODEL_SLACK:
                continue
        else:
            proj = rd.get("projection")
            if proj is None:
                continue
            on_side = float(proj) > float(r["line"]) if side.lower() == "over" else float(proj) < float(r["line"])
            if not on_side:
                continue
            mch = None
        stats["model_agrees"] += 1
        status = injury(r["player"]) if has_report else None
        if status and any(b in str(status).lower() for b in BAD_STATUS):
            continue
        stats["news_ok"] += 1
        cands.append({"player": r["player"], "market": r["market"], "side": side, "line": float(r["line"]),
                      "price": int(round(float(price))), "book": r.get("best_book") or "", "game": r.get("game"),
                      "kickoff": r.get("kickoff"), "sharp": round(float(r["sharp"]), 4), "break_even": round(be, 4),
                      "model": None if mch is None else round(mch, 4), "projection": rd.get("projection"),
                      "model_line": rd.get("line"), "edge": round(edge, 4), "team": rd.get("team"),
                      "news": (status or "clear") if has_report else "no injury report (college)",
                      "tag": rd.get("use_tag")})
    cands.sort(key=lambda c: -c["edge"])
    games, picks, passes = set(), [], []
    for c in cands:
        if c["game"] in games or len(picks) >= per_league:
            passes.append(dict(c, why="same game" if c["game"] in games else f"past the {per_league}-play cap"))
        else:
            picks.append(c)
        games.add(c["game"])
    return {"stats": stats, "picks": picks, "passes": passes}


def run(day: Optional[str] = None, now: Optional[datetime] = None, label: Optional[str] = None,
        save: bool = True) -> Dict:
    """Runs the funnel for every league with props today, saves the run and records its plays in the ledger."""
    import best_bets_data as BBD
    import ev_board as EV
    import injury_check as IC
    import model_store as MS
    import model_view as MV
    import sports
    now = now or datetime.now(timezone.utc)
    et = now - timedelta(hours=5)
    day = day or et.strftime("%Y-%m-%d")
    api = os.environ.get("ODDS_API_KEY")
    out = {"at": now.isoformat(timespec="seconds"), "label": label or et.strftime("%-I:%M %p ET"), "leagues": {}}
    for sk in SPORTS:
        try:
            offers = BBD.fetch_generic_offers(sk, day, api) or []
        except Exception as e:                                  # noqa: BLE001
            out["leagues"][sk] = {"error": type(e).__name__}
            continue
        cut = now + timedelta(minutes=START_BUFFER_MIN)
        live = [o for o in offers if not o.get("commence_time")
                or datetime.fromisoformat(str(o["commence_time"]).replace("Z", "+00:00")) > cut]
        names = {v: k for k, v in (sports.get(sk).market_map or {}).items()}
        rows = EV.sharp_vs_retail(live, sk, names, gap=0.0, min_retail=2)
        res = screen(rows, MV.latest_reads(sk, day), MV.norm_name, lambda p, _s=sk: IC.status(_s, p),
                     has_report=IC.covered(sk))
        res["stats"] = dict({"props": len(live)}, **res["stats"])
        import tracking_gate as TG                              # Dec 12 (owner): a league off the Official record
        if TG.is_tracking(sk) and res.get("picks"):            # posts no plays -- they show as passes
            res["passes"] = [dict(p, why="tracking only — off the record until it earns its way back")
                             for p in res["picks"]] + res["passes"]
            res["picks"] = []
            res["stats"]["plays"] = 0
        res["passes"] = res["passes"][:5]
        out["leagues"][sk] = res
    if save:
        key = KEY.format(day=day)
        log = list(MS.get_setting(key, None) or [])
        log.append(out)
        MS.save_setting(key, log[-6:])
        record(day, out, now)
    return out


def record(day: str, result: Dict, now: Optional[datetime] = None) -> int:
    """The run's plays into the pick ledger (kind "capper"), first sighting wins. -> how many were new."""
    import pick_ledger as PL
    n = 0
    for sk, res in (result.get("leagues") or {}).items():
        rows = [{"sport": sk, "kind": KIND, "player": p["player"], "market": p["market"], "side": p["side"],
                 "line": p["line"], "price": p["price"], "book": p["book"], "game": p["game"], "kickoff": p["kickoff"],
                 "edge": p["edge"], "chance": p["sharp"],
                 "pick": f"{p['player']} {p['side']} {p['line']} {p['market']}"} for p in res.get("picks") or []]
        if rows:
            n += PL.add(KIND, sk, day, rows, now)
    return n


def runs(day: str, get=None) -> List[Dict]:
    import model_store as MS
    try:
        return list(((get or MS.get_setting)(KEY.format(day=day), None)) or [])
    except Exception:                                           # noqa: BLE001
        return []


def summary(result: Dict) -> str:
    """Counts only (the Actions log is public)."""
    parts = []
    for sk, res in (result.get("leagues") or {}).items():
        if "error" in res:
            parts.append(f"{sk}: feed error {res['error']}")
            continue
        s = res["stats"]
        parts.append(f"{sk}: {s['props']} props -> {s['sharp_priced']} sharp-priced -> {s['price_edge']} price edge -> "
                     f"{s['model_agrees']} model agrees -> {s['news_ok']} news ok -> {len(res['picks'])} plays")
    return "\n".join(parts)


LATE_MIN = 60                  # a scheduled run that starts this late skips itself


def minutes_late(cron: str, now: Optional[datetime] = None) -> Optional[float]:
    """How late a scheduled run started against its cron slot ("M H * * ..." in UTC); None when it can't tell.
    Dec 11: GitHub started the Dec 10 6:15 PM run at 7:02 AM the next morning -- a stray run under the wrong day."""
    try:
        minute, hour = (int(x) for x in str(cron).split()[:2])
    except (TypeError, ValueError):
        return None
    now = now or datetime.now(timezone.utc)
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot > now:
        slot -= timedelta(days=1)
    return (now - slot).total_seconds() / 60


def _output(name: str, value: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write(f"{name}={value}\n")


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    lab = sys.argv[1] if len(sys.argv) > 1 else None
    late = minutes_late(os.environ.get("SCHEDULE") or "") if os.environ.get("SCHEDULE") else None
    if late is not None and late > LATE_MIN:
        print(f"scheduled run started {late:.0f} min after its slot ({os.environ.get('SCHEDULE')}): skipped")
        _output("ran", "false")
        sys.exit(0)
    print(summary(run(label=lab)))
    _output("ran", "true")
