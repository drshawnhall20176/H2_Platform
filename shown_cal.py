"""
shown_cal.py -- the earned chance's last check: how the picks the boards SHOW have actually done (Nov 30).

Owner, Nov 30: "what else is not calibrated correctly". The earned chance (props_money.earned) is fit on every graded
read, with a second stage on shown picks. The ledgers of what the boards actually showed (pick_ledger: 💰 props, the
strongest list, hot streaks -- first sighting, at the price shown) still ran high: 💰 props said 48.8% and hit 44.0%
(109), the strongest list said 53.1% and hit 48.5% (171), and its 55%+ picks said 57.1% and hit 44.7% (38).

This stage moves each shown chance by what picks like it have actually done -- per kind of line (sportsbook-priced or
pick'em-only) and band of the chance -- shrunk toward no change by SHRINK pseudo-picks, so a band with few results
barely moves and the correction grows only as its record does. Refit each morning (daily-review workflow:
`python shown_cal.py fit`) on the last WINDOW days of the ledgers, from each pick's chance BEFORE this stage
("earned_pre"), so it never corrects its own corrections.
"""
from __future__ import annotations

import sys
import time
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence

KEY = "shown_cal:v1"
WINDOW = 45
SHRINK = 60.0
BANDS = (0.45, 0.50, 0.55, 0.60)          # band edges: <45, 45-50, 50-55, 55-60, 60+
KINDS = ("money", "strong", "hot")
_CACHE: Dict[str, tuple] = {}


def band(p: float) -> str:
    for i, e in enumerate(BANDS):
        if p < e:
            return str(i)
    return str(len(BANDS))


def group(pickem: bool) -> str:
    return "pk" if pickem else "priced"


def fit(rows: Iterable[Dict]) -> Dict[str, Dict[str, List[float]]]:
    """{group: {band: [n, sum of chances, wins]}} from graded rows with "chance_pre" (the chance before this stage),
    "pickem" and "win" (1 / 0). Each pick once."""
    out: Dict[str, Dict[str, List[float]]] = {}
    for r in rows:
        p = r.get("chance_pre")
        if p is None or r.get("win") not in (0, 1):
            continue
        b = out.setdefault(group(bool(r.get("pickem"))), {}).setdefault(band(float(p)), [0, 0.0, 0])
        b[0] += 1
        b[1] += float(p)
        b[2] += int(r["win"])
    return out


NEAR = 0.08          # Dec 1: only chances within this of what the band's picks averaged get its correction
MAX_UP = 0.05        # Dec 1: and never raised by more than this (lowering an over-confident chance stays uncapped)


def apply(p: Optional[float], pickem: bool = False, table: Optional[Dict] = None) -> Optional[float]:
    """The chance moved by its band's record: p + (wins - sum of chances) / (n + SHRINK) -- only near the chances the
    band was fitted on, and raised by at most MAX_UP.

    Dec 1 (owner: "is that a problem that can wait until tomorrow?"): the lowest band (<45%) was fitted on shown picks
    around 40% and its flat shift was added to every chance under 45% -- a 12% long shot became 24% (Brent Burns to
    score, Dec 1), a fake edge on members' cards and the long-shot lists."""
    if p is None:
        return None
    t = (table if table is not None else load()).get(group(pickem)) or {}
    b = t.get(band(float(p)))
    if not b or not b[0]:
        return p
    n, s, w = b
    if abs(float(p) - s / n) > NEAR:
        return p
    move = min(MAX_UP, (w - s) / (n + SHRINK))
    return max(0.02, min(0.98, float(p) + move))


def load(get=None) -> Dict:
    hit = _CACHE.get("t")
    if hit and time.time() - hit[0] < 600 and get is None:
        return hit[1]
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        t = (get(KEY, None) or {}).get("groups") or {}
    except Exception:                                           # noqa: BLE001
        t = {}
    _CACHE["t"] = (time.time(), t)
    return t


def ledger_rows(today: date, days: int = WINDOW, rows_fn=None) -> List[Dict]:
    """Every graded shown prop pick of the last `days` days, once each (a pick on more than one list counts once)."""
    import pick_ledger as PL
    rows_fn = rows_fn or PL.rows
    start = max(date.fromisoformat(PL.SINCE), today - timedelta(days=days))
    seen, out = set(), []
    d = start
    while d < today:
        ds = d.isoformat()
        for kind in KINDS:
            for sp in (("ALL",) if kind in ("strong", "hot") else ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")):
                try:
                    got = rows_fn(kind, sp, ds) or []
                except Exception:                               # noqa: BLE001
                    continue
                for r in got:
                    if r.get("result") not in ("win", "loss") or r.get("money_market"):
                        continue
                    k = (ds, r.get("sport"), str(r.get("player") or "").lower(), r.get("market"), r.get("side"))
                    if k in seen:
                        continue
                    seen.add(k)
                    pre = r.get("earned_pre", r.get("earned"))
                    out.append({"chance_pre": pre, "pickem": bool(r.get("pickem_only")),
                                "win": 1 if r["result"] == "win" else 0})
        d += timedelta(days=1)
    return out


def refit(today: Optional[date] = None, save=None, rows_fn=None) -> Dict:
    from datetime import datetime, timezone
    import props_engine as PE
    today = today or date.fromisoformat(PE._et_today())
    t = fit(ledger_rows(today, rows_fn=rows_fn))
    for g, bands in sorted(t.items()):
        for b, (n, s, w) in sorted(bands.items()):
            print(f"{g} band {b}: {n} picks, said {s / n:.1%}, hit {w / n:.1%} -> moves {(w - s) / (n + SHRINK):+.1%}")
    rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "groups": t}
    if save is None:
        import model_store as MS
        save = MS.save_setting
    save(KEY, rec)
    _CACHE.clear()
    return rec


if __name__ == "__main__":
    if (sys.argv[1:] or ["fit"])[0] == "fit":
        refit()
        sys.exit(0)
    print("usage: python shown_cal.py fit")
    sys.exit(2)
