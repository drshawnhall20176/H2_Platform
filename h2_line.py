"""
h2_line.py -- H2's own number, timestamped, and whether the market moved to it (Dec 1, owner: industry item 2).

The sharpest groups are judged by one thing: their number is out before the market's, and the market moves to it. For
every prop the model reads, the first time a board build sees it (todays_best.save_props) this keeps:
    H2's number = the model's projection,  the book's line then,  the time.
After the games, `python h2_line.py grade` reads the last pre-game line (the saved pre-game snapshots, the same close
the shown-picks ledger uses) and marks each:
    ➡️ toward -- the line moved in the direction of H2's number;  ⬅️ away -- it moved the other way;  ⏸ held.
"Beat the move" = toward / (toward + away); "gap closed" = how much of the gap between the book's line and H2's
number the market closed, on the lines that moved. 50% beat-the-move is a coin; sustained 55%+ is an originator.
"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence

KIND = "h2line"
SPORTS = ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")
MIN_GAP = 0.5          # H2's number at least this far from the line: otherwise H2 has no view on direction


def sheet_rows(reads: Iterable[Dict]) -> List[Dict]:
    out = []
    for r in reads or []:
        try:
            proj, line = float(r.get("projection")), float(r.get("line"))
        except (TypeError, ValueError):
            continue
        if abs(proj - line) < MIN_GAP or not r.get("player") or not r.get("market"):
            continue
        out.append(dict(r, side="Over" if proj > line else "Under", projection=round(proj, 2)))
    return out


def record_sheet(sport: str, day: str, reads: Iterable[Dict], now: Optional[datetime] = None, get=None,
                 save=None) -> int:
    """Keeps the first sighting of each prop H2 has a view on, before its game starts. Returns how many were new."""
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    rows = [r for r in sheet_rows(reads) if not PL.started(day, r, now)]
    return PL.add(KIND, sport, day, rows, now, get, save)


def mark(proj, line0, line1) -> Dict:
    """{"h2_move": toward / away / held, "h2_share": share of the gap closed (moved lines)} -- None without a close."""
    try:
        p, l0, l1 = float(proj), float(line0), float(line1)
    except (TypeError, ValueError):
        return {"h2_move": None, "h2_share": None}
    gap, move = p - l0, l1 - l0
    if abs(move) < 1e-9 or abs(gap) < 1e-9:
        return {"h2_move": "held", "h2_share": None}
    return {"h2_move": "toward" if (move > 0) == (gap > 0) else "away", "h2_share": round(move / gap, 3)}


def grade_day(day: str, sports_: Sequence[str] = SPORTS, get=None, save=None, closes=None) -> Dict[str, str]:
    """Marks each kept prop against its close. `closes(sport, day)` -> {(norm name, market): snapshot} (tests)."""
    import pick_ledger as PL
    import props_engine as PE
    out = {}
    cache: Dict = {}
    for sp in sports_:
        key = PL.KEY.format(kind=KIND, sport=sp, day=day)
        cur = PL._get(key, get)
        rs = cur.get("rows") or {}
        if not rs or all(r.get("close_checked") for r in rs.values()):
            continue
        snaps = closes(sp, day) if closes else PL._snap_closes(sp, day, cache)
        for r in rs.values():
            if r.get("close_checked"):
                continue
            s = snaps.get((PE.norm_name(r.get("player") or ""), r.get("market")))
            if s and s.get("line") is not None:
                r.update(mark(r.get("projection"), r.get("line"), s.get("line")), close_line=s.get("line"))
            r["close_checked"] = True
        PL._save(key, dict(cur, rows=rs, graded_at=datetime.now(timezone.utc).isoformat(timespec="seconds")), save)
        t = sum(r.get("h2_move") == "toward" for r in rs.values())
        a = sum(r.get("h2_move") == "away" for r in rs.values())
        out[key] = f"{t} toward, {a} away"
    return out


def rows_between(start: date, end: date, sports_: Sequence[str] = SPORTS, get=None) -> List[Dict]:
    import pick_ledger as PL
    out = []
    d = max(start, date.fromisoformat("2026-12-01"))
    while d <= end:
        for sp in sports_:
            for r in PL.rows(KIND, sp, d.isoformat(), get):
                out.append(dict(r, sport=r.get("sport") or sp, _day=d.isoformat()))
        d += timedelta(days=1)
    return out


def score(rows: Iterable[Dict]) -> Dict:
    """{"n", "toward", "away", "held", "beat" (toward share of moved), "closed" (avg share of the gap closed)}."""
    t = a = h = 0
    shares = []
    for r in rows:
        m = r.get("h2_move")
        t += m == "toward"
        a += m == "away"
        h += m == "held"
        if r.get("h2_share") is not None:
            shares.append(max(-1.0, min(1.5, float(r["h2_share"]))))
    moved = t + a
    return {"n": t + a + h, "toward": t, "away": a, "held": h, "beat": t / moved if moved else None,
            "closed": sum(shares) / len(shares) if shares else None}


def by_market(rows: Iterable[Dict]) -> List[Dict]:
    groups: Dict[tuple, List[Dict]] = {}
    for r in rows:
        groups.setdefault((r.get("sport"), r.get("market")), []).append(r)
    out = [dict(score(v), sport=k[0], market=k[1]) for k, v in groups.items()]
    out = [o for o in out if o["n"]]
    out.sort(key=lambda o: -(o["toward"] + o["away"]))
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    import props_engine as PE
    argv = list(sys.argv[1:] if argv is None else argv)
    if (argv[0] if argv else "grade") == "grade":
        today = date.fromisoformat(PE._et_today())
        days = [argv[1]] if len(argv) > 1 else [(today - timedelta(days=k)).isoformat() for k in (1, 2)]
        for d in days:
            for k, v in grade_day(d).items():
                print(f"{k}: {v}")
        return 0
    print("usage: python h2_line.py grade [YYYY-MM-DD]")
    return 2


if __name__ == "__main__":
    sys.exit(main())
