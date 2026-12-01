"""
bet_timing.py -- when to bet (Nov 30, owner: capper item 3).

Every pick the boards show is kept at its first sighting and marked against the close (pick_ledger: clv_mark beat /
lost / same). Grouped by sport and market, that says whether the market tends to move TOWARD the platform's side
after it first shows a pick (bet early, before the price goes) or AWAY from it (the first price is usually the worst:
wait). A tag needs MIN_N moved picks and a clear lean (EARLY / WAIT share of the moved ones).
"""
from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Callable, Dict, Optional, Tuple

MIN_N = 20
EARLY, WAIT = 0.60, 0.40
KINDS = (("money", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")), ("games", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")),
         ("cand", ("NCAAMB", "NCAAF")), ("strong", ("ALL",)), ("hot", ("ALL",)))
_MEMO: Dict[str, tuple] = {}
TTL = 3 * 3600


def _market(r: Dict) -> Optional[str]:
    return r.get("money_market") or r.get("market")


def table(today: date, days: int = 30, rows_fn: Optional[Callable] = None) -> Dict[Tuple[str, str], Tuple[int, int]]:
    """{(sport, market): (beat, lost)} over the last `days` days of shown picks, each pick once."""
    key = f"{today}|{days}"
    hit = _MEMO.get(key)
    if rows_fn is None and hit and time.time() - hit[0] < TTL:
        return hit[1]
    import pick_ledger as PL
    fn = rows_fn or PL.rows
    out: Dict[Tuple[str, str], list] = {}
    seen = set()
    d = max(date.fromisoformat(PL.SINCE), today - timedelta(days=days))
    while d < today:
        ds = d.isoformat()
        for kind, sps in KINDS:
            for sp in sps:
                try:
                    got = fn(kind, sp, ds) or []
                except Exception:                               # noqa: BLE001
                    continue
                for r in got:
                    m, s = r.get("clv_mark"), r.get("sport") or sp
                    if m not in ("beat", "lost") or not _market(r):
                        continue
                    k = (ds, s, str(r.get("player") or r.get("pick") or "").lower(), _market(r), r.get("side"))
                    if k in seen:
                        continue
                    seen.add(k)
                    b = out.setdefault((s, _market(r)), [0, 0])
                    b[0 if m == "beat" else 1] += 1
        d += timedelta(days=1)
    res = {k: (v[0], v[1]) for k, v in out.items()}
    if rows_fn is None:
        _MEMO[key] = (time.time(), res)
    return res


def tag(beat: int, lost: int) -> Optional[str]:
    n = beat + lost
    if n < MIN_N:
        return None
    r = beat / n
    if r >= EARLY:
        return f"🕐 Bet early — lines like this moved our way after we posted {beat} of {n} times ({r:.0%})"
    if r <= WAIT:
        return f"⏳ No rush — lines like this moved against our first price {lost} of {n} times; a later price is " \
               "often as good or better"
    return None


KEY = "bet_timing:v1"


def refit(today: Optional[date] = None, save=None) -> Dict:
    """Each morning (daily-review workflow: `python bet_timing.py fit`): the table, saved for the pages to read."""
    import props_engine as PE
    t = table(today or date.fromisoformat(PE._et_today()), rows_fn=None)
    for (sp, mk), (b, l) in sorted(t.items(), key=lambda kv: -(sum(kv[1]))):
        print(f"{sp} {mk}: beat {b} / lost {l}" + (f"  -> {tag(b, l)[:12]}" if tag(b, l) else ""))
    if save is None:
        import model_store as MS
        save = MS.save_setting
    save(KEY, {"rows": [[sp, mk, b, l] for (sp, mk), (b, l) in t.items()]})
    _MEMO.pop("saved", None)
    return t


def load(get=None) -> Dict[Tuple[str, str], Tuple[int, int]]:
    hit = _MEMO.get("saved")
    if get is None and hit and time.time() - hit[0] < 3600:
        return hit[1]
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        t = {(sp, mk): (int(b), int(l)) for sp, mk, b, l in ((get(KEY, None) or {}).get("rows") or [])}
    except Exception:                                           # noqa: BLE001
        t = {}
    if get is not None:
        _MEMO["saved"] = (time.time(), t)
    return t


def tag_for(sport: str, market: Optional[str], tbl=None) -> Optional[str]:
    """The tag for a sport and market, from the saved table (one settings read an hour)."""
    if not market:
        return None
    try:
        b = (tbl if tbl is not None else load()).get((sport, market))
        return tag(*b) if b else None
    except Exception:                                           # noqa: BLE001
        return None


if __name__ == "__main__":
    import sys
    if (sys.argv[1:] or ["fit"])[0] == "fit":
        refit()
        sys.exit(0)
    sys.exit(2)
