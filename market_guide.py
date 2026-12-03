"""
market_guide.py -- play / watch / pass, sport by sport and market by market (Dec 1, owner: industry item 4).

One answer per market from what the boards actually showed (pick_ledger: 💰 props, the strongest list, hot streaks,
the game-line picks and the close-gap spreads; first sighting, at the price shown, one unit each) over the last WINDOW
days, and whether those picks beat the closing price:
  ✅ Play  -- PLAY_N+ graded picks, a winning return, and the close beaten PLAY_CLV+ of the times it moved
  ⛔ Pass  -- PASS_N+ graded picks and a return of PASS_ROI or worse (or SEVERE_N+ at SEVERE_ROI or worse), or the
              market is switched off (shutoff.py)
  👀 Watch -- everything else: too few picks, or a record that hasn't settled
The long-shot markets have their own tiers (Pocket plays, long_shots_scan.TESTED).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

WINDOW = 45
PLAY_N, PLAY_CLV = 50, 0.55
PASS_N, PASS_ROI = 30, -0.10
SEVERE_N, SEVERE_ROI = 20, -0.25      # Dec 2 (scrub: NBA Rebounds 7-22, -50.8% stayed on at 29 picks): 20+ at -25% pauses
PLAY, WATCH, PASS = "✅ Play", "👀 Watch", "⛔ Pass"
LINE_KINDS = (("games", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")), ("cand", ("NCAAMB", "NCAAF")))


def _rows(today: date, days: int, rows_fn: Optional[Callable]) -> List[Dict]:
    import lanes as LA
    import pick_ledger as PL
    out = LA.ledger_picks(today, days=days, rows_fn=rows_fn)
    fn = rows_fn or PL.rows
    d = max(date.fromisoformat(PL.SINCE), today - timedelta(days=days))
    seen = set()
    while d < today:
        ds = d.isoformat()
        for kind, sps in LINE_KINDS:
            for sp in sps:
                try:
                    got = fn(kind, sp, ds) or []
                except Exception:                               # noqa: BLE001
                    continue
                for r in got:
                    if r.get("result") not in ("win", "loss"):
                        continue
                    k = (ds, sp, str(r.get("pick") or ""))
                    if k in seen:
                        continue
                    seen.add(k)
                    out.append(dict(r, sport=r.get("sport") or sp, market=r.get("money_market") or r.get("market")
                                    or "Game line", _day=ds))
        d += timedelta(days=1)
    return out


def status(rec: Dict, off: bool = False) -> str:
    n, roi = rec.get("n") or 0, rec.get("roi")
    moved = (rec.get("beat") or 0) + (rec.get("lost") or 0)
    clv = (rec.get("beat") or 0) / moved if moved else None
    if off or (n >= PASS_N and roi is not None and roi <= PASS_ROI) or \
            (n >= SEVERE_N and roi is not None and roi <= SEVERE_ROI):
        return PASS
    if n >= PLAY_N and roi is not None and roi > 0 and clv is not None and clv >= PLAY_CLV:
        return PLAY
    return WATCH


def guide(today: date, days: int = WINDOW, rows_fn: Optional[Callable] = None,
          is_off: Optional[Callable] = None) -> List[Dict]:
    """[{"sport", "market", "status", "n", "w", "l", "units", "roi", "beat", "moved"}] -- Play first, then Watch, then
    Pass; the most picks first within each."""
    import lanes as LA
    groups: Dict[tuple, List[Dict]] = {}
    for r in _rows(today, days, rows_fn):
        if r.get("sport") and r.get("market"):
            groups.setdefault((r["sport"], r["market"]), []).append(r)
    out = []
    for (sp, mk), rs in groups.items():
        rec = LA.record(rs)
        if not rec["n"]:
            continue
        off = False
        try:
            off = bool(is_off and is_off(sp, mk))
        except Exception:                                       # noqa: BLE001
            off = False
        out.append({"sport": sp, "market": mk, "status": status(rec, off), **rec,
                    "moved": (rec.get("beat") or 0) + (rec.get("lost") or 0)})
    order = {PLAY: 0, WATCH: 1, PASS: 2}
    out.sort(key=lambda r: (order[r["status"]], -r["n"]))
    return out
