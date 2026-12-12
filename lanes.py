"""
lanes.py -- three lanes for Today: Core (low risk), Value (price edges), Long shot (high risk). Nov 30.

Owner, Nov 30: "I need to be able to make solid non-risky picks as well as high risk ones ... sport by sport there is
[no clear] pathway". Nine kinds of pick with short, separate records read as noise to a professional; each lane here
has one entry rule, a stake guide and its own record, and says "no play" when nothing clears the bar.

  Core      -- a sportsbook-priced player pick at a short price (CORE_PRICE: -200 to -101 -- the only price band with a
               winning record on the 💰 ledger, +15% on 27 picks), whose earned chance (calibrated, shown_cal) clears
               the price's break-even by CORE_MARGIN, and whose last five games didn't ALL go the other way (the trend
               study: then the model's side won 41%). One per game, CORE_N a day. 1 unit.
  Value     -- the Best prices board, licensed books only (ev_board). Half a unit.
  Long shot -- the day's long-shot leads still worth their price after the long shots' own record (long_shots_scan).
               A tenth of a unit.
A lane's record is what its rule would have picked on the ledgers, at the price shown, one unit each.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Sequence

CORE_PRICE = (-200, -101)
CORE_MARGIN = 0.03
CORE_N = 3
PROVEN_N = 100
STAKE = {"core": "1 unit", "value": "½ unit", "longshot": "0.1 unit"}
LANE_UNITS = {"core": 1.0, "value": 0.5, "longshot": 0.1}     # Dec 2: a lane never stakes more than its header says


def _f(x) -> Optional[float]:
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def needed(price) -> Optional[float]:
    p = _f(price)
    if p is None or -100 < p < 100:
        return None
    return (-p / (-p + 100)) if p < 0 else (100 / (p + 100))


def trend_all_against(r: Dict) -> bool:
    vals = [v for v in (r.get("values") or []) if v is not None][:5]
    line, side = _f(r.get("line")), r.get("side")
    if len(vals) < 5 or line is None or side not in ("Over", "Under"):
        return False
    import player_card as PC
    return not any(PC.cleared(v, line, side) for v in vals)


def core_ok(r: Dict, check_trend: bool = True) -> bool:
    if r.get("kind", "Prop") != "Prop" or r.get("pickem_only") or r.get("money_market"):
        return False
    p, e = _f(r.get("price")), _f(r.get("earned") if r.get("earned") is not None else r.get("chance"))
    if p is None or e is None or not (CORE_PRICE[0] <= p <= CORE_PRICE[1]):
        return False
    need = needed(p)
    if need is None or e < need + CORE_MARGIN:
        return False
    if check_trend:                                             # Dec 2: a live pick passes the one lean rule too --
        import pick_gate as PG                                  # the Core lane never stakes a "no lean" read
        if not PG.lean_ok(r, r.get("sport")):
            return False
    return not (check_trend and trend_all_against(r))


def core_picks(rows: Sequence[Dict], started: Optional[Callable] = None, n: int = CORE_N) -> List[Dict]:
    """Today's Core picks: `started(row)` True drops a game under way."""
    out, games = [], set()
    ok = [r for r in rows or [] if core_ok(r)]
    ok.sort(key=lambda r: -((_f(r.get("earned") or r.get("chance")) or 0) - (needed(r.get("price")) or 1)))
    for r in ok:
        if r.get("game") in games:
            continue
        try:
            if started is not None and started(r):
                continue
        except Exception:                                       # noqa: BLE001
            pass
        out.append(r)
        games.add(r.get("game"))
        if len(out) == n:
            break
    return out


def ledger_picks(today: date, days: int = 30, rows_fn: Optional[Callable] = None) -> List[Dict]:
    """Every graded shown prop pick of the last `days` days (💰, strongest, hot), once each."""
    import pick_ledger as PL
    rows_fn = rows_fn or PL.rows
    start = max(date.fromisoformat(PL.SINCE), today - timedelta(days=days))
    seen, out = set(), []
    d = start
    while d < today:
        ds = d.isoformat()
        for kind, sps in (("money", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")), ("strong", ("ALL",)), ("hot", ("ALL",))):
            for sp in sps:
                try:
                    got = rows_fn(kind, sp, ds) or []
                except Exception:                               # noqa: BLE001
                    continue
                for r in got:
                    if r.get("result") not in ("win", "loss") or r.get("money_market"):
                        continue
                    k = (ds, r.get("sport"), str(r.get("player") or "").lower(), r.get("market"), r.get("side"))
                    if k not in seen:
                        seen.add(k)
                        out.append(dict(r, _day=ds))
        d += timedelta(days=1)
    return out


def record(rows: Iterable[Dict]) -> Dict:
    n = w = beat = lost = 0
    units = 0.0
    for r in rows:
        beat += r.get("clv_mark") == "beat"                     # Nov 30 (capper item 1): against the close too
        lost += r.get("clv_mark") == "lost"
        if r.get("result") not in ("win", "loss"):
            continue
        p = _f(r.get("price"))
        if p is None:
            continue
        n += 1
        if r["result"] == "win":
            w += 1
            units += p / 100 if p > 0 else 100 / -p
        else:
            units -= 1
    return {"n": n, "w": w, "l": n - w, "units": units, "roi": units / n if n else None, "beat": beat, "lost": lost}


def core_record(ledger: Sequence[Dict]) -> Dict:
    """What the Core rule would have picked on the ledgers (the trend check needs the games, which the ledger doesn't
    keep -- so the record is the price-and-chance rule)."""
    return record(r for r in ledger if core_ok(r, check_trend=False))


def status(rec: Dict) -> str:
    n, roi = rec.get("n") or 0, rec.get("roi")
    if n >= PROVEN_N and roi is not None and roi > 0:
        return "✅ Winning record"
    if n >= 50 and roi is not None and roi < -0.05:
        return "⛔ Losing record"
    return "🧪 Building a record"


def losing(rec: Dict) -> bool:
    return status(rec).startswith("⛔")


def stake_for(lane: str, rec: Dict, units, sport: Optional[str] = None) -> Optional[float]:
    """Dec 2 (scrub: a ⛔ losing Value lane handed out 1 u under a "½ unit" header): no stake while the lane's record
    is losing (its picks show as tracking), and never more than the lane's own unit. Dec 12: none for a league that is
    off the Official record (tracking_gate)."""
    if losing(rec) or not units:
        return None
    if sport:
        import tracking_gate as TG
        if TG.is_tracking(sport):
            return None
    return round(min(float(units), LANE_UNITS.get(lane, 1.0)), 2)


def record_text(rec: Dict) -> str:
    if not rec.get("n"):
        return "no graded picks yet"
    out = f"{rec['w']}–{rec['l']}, {rec['units']:+.1f} u ({rec['roi']:+.1%} a pick)"
    moved = (rec.get("beat") or 0) + (rec.get("lost") or 0)
    if moved:
        out += f" · beat the close {rec['beat']} of {moved}"
    return out
