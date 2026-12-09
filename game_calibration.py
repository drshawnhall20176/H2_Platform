"""
game_calibration.py -- the game models' margin size and total level, corrected from their own results (Dec 1).

Why: the self-calibration only ever corrected the WIN CHANCE (tennis_calibration's k). Nothing corrected how BIG the
model's margins are or how HIGH its totals run -- and those drive every spread and total read. The Data Health check
(data_checks.check_bias) caught it: on Dec 1 NCAAMB actual margins ran 1.39x the model's (too timid; 643 games), NBA
totals ran 5.4 high and NBA margins 0.56x (too extreme). A timid model keeps leaning to the underdog against a
right-sized market: the NCAAMB spread picks lost 6.9% a pick and beat the close only 49% of the time.

The fix, refit every morning (daily review: `python game_calibration.py fit`), per league, from the graded games of the
last DAYS days (the model's RAW numbers -- never the corrected ones, so the fit doesn't chase itself):
  * SCALE -- the slope of actual margins on the model's margins, shrunk toward 1.0 by its sample size (n / (n + K)),
    held to SCALE_RANGE. Applied around the league's average model margin (the home edge stays put).
  * TOTAL SHIFT -- the average (model total - actual total), shrunk the same way, held to TOTAL_MAX_SHARE of the
    league's average total. Subtracted from the model's total.
A league with fewer than MIN_N graded games gets nothing (1.0 / 0.0). Every capture applies the latest fit
(intl_picks.hoops_build); the saved game keeps its raw margin and total next to the corrected ones. The bias check
reads the corrected numbers, so it shows whether the correction worked.

Owner rule (Nov 27): every feedback loop is automatic -- no approval step. Every fit is kept (KEY) with its sample.
"""
from __future__ import annotations

import sys
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

KEY = "gamecal:{league}"
LEAGUES = ("NCAAMB", "NBA", "NHL", "NFL", "NCAAF", "EUROLEAGUE", "NBL", "WNBA")
DAYS = 45
MIN_N = 100
K = 150                       # shrink: n games count n / (n + K) -- 150 games is half weight
# Dec 4 (owner: "not every user is going to know to discount the picks"): a total's average miss is far steadier than a
# margin's slope (NBA: 218 games, +-1.2 points), but it was shrunk with the margin's K -- a 2.8-point high bias was cut
# to 1.7 and NBA totals still ran 2.6 high after the fix (the market: 0.9). Totals get their own, lighter shrink.
K_TOT = 30
# Dec 9 (owner: the models should adjust in near real time): totals drift within a season faster than 45 days follows --
# NCAAMB totals ran 3.4 high over the last two weeks while the 45-day fit took off only 0.75. Walk-forward test
# (research/gamecal_window.py, last ~5 weeks): a 21-day totals window cut the corrected bias NBA +1.1 -> +0.5, NCAAMB
# +3.1 -> +2.6, NHL unchanged, with the same or lower miss. Margins keep 45 days (their slope needs the sample).
DAYS_TOT = 21
SCALE_RANGE = (0.6, 1.5)
TOTAL_MAX_SHARE = 0.06        # a total shift never more than 6% of the league's average total
CACHE_S = 600
_cache: Dict[str, Tuple[float, Dict]] = {}


def _pairs(recs: Iterable[Dict], since: str) -> Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]:
    """([(raw model margin, actual margin)], [(raw model total, actual total)]) for graded games since `since`."""
    m, t = [], []
    for r in recs or []:
        if str(r.get("kickoff") or "")[:10] < since or r.get("final_home") is None or r.get("final_away") is None:
            continue
        mm = r.get("model_margin_raw", r.get("model_margin"))
        if mm is None:
            continue
        act = float(r["final_home"]) - float(r["final_away"])
        m.append((float(mm), act))
        mt = r.get("model_total_raw", r.get("model_total"))
        if mt is not None:
            t.append((float(mt), float(r["final_home"]) + float(r["final_away"])))
    return m, t


def fit(recs: Iterable[Dict], today: str, days: int = DAYS) -> Dict:
    """{"scale", "raw_scale", "center", "total_shift", "raw_shift", "n", "n_tot", "since"} -- 1.0 / 0.0 when there's
    too little."""
    since = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
    m, t = _pairs(recs, since)
    since_tot = (date.fromisoformat(today) - timedelta(days=min(days, DAYS_TOT))).isoformat()
    _, t = _pairs(recs, since_tot)
    out = {"scale": 1.0, "raw_scale": None, "center": 0.0, "total_shift": 0.0, "raw_shift": None, "n": len(m),
           "n_tot": len(t), "since": since, "since_tot": since_tot, "fitted": today}
    if len(m) >= MIN_N:
        mx = sum(a for a, _ in m) / len(m)
        my = sum(b for _, b in m) / len(m)
        sxx = sum((a - mx) ** 2 for a, _ in m)
        if sxx > 0:
            raw = sum((a - mx) * (b - my) for a, b in m) / sxx
            w = len(m) / (len(m) + K)
            lo, hi = SCALE_RANGE
            out.update(raw_scale=round(raw, 3), center=round(mx, 3),
                       scale=round(max(lo, min(hi, 1.0 + (raw - 1.0) * w)), 3))
    if len(t) >= MIN_N:
        bias = sum(a - b for a, b in t) / len(t)
        avg = sum(b for _, b in t) / len(t)
        w = len(t) / (len(t) + K_TOT)
        cap = abs(avg) * TOTAL_MAX_SHARE
        out.update(raw_shift=round(bias, 2), total_shift=round(max(-cap, min(cap, bias * w)), 2))
    return out


def load(league: str, get: Optional[Callable] = None) -> Dict:
    hit = _cache.get(league)
    if get is None and hit and time.time() - hit[0] < CACHE_S:
        return hit[1]
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        v = dict(get(KEY.format(league=league), None) or {})
    except Exception:                                           # noqa: BLE001
        v = {}
    if get is None:                                             # injected readers (tests) never fill the cache
        _cache[league] = (time.time(), v)
    return v


def apply(league: str, margin: float, total: Optional[float], cal: Optional[Dict] = None) -> Tuple[float, Optional[float]]:
    """(corrected margin, corrected total)."""
    c = load(league) if cal is None else cal
    s = float(c.get("scale") or 1.0)
    ctr = float(c.get("center") or 0.0)
    m = ctr + (float(margin) - ctr) * s
    tt = None if total is None else float(total) - float(c.get("total_shift") or 0.0)
    return m, tt


def refit(today: str, leagues: Sequence[str] = LEAGUES, load_picks: Optional[Callable] = None, save=None) -> Dict[str, Dict]:
    if load_picks is None or save is None:
        import model_store as MS
        load_picks = load_picks or MS.load_game_picks
        save = save or MS.save_setting
    since = (date.fromisoformat(today) - timedelta(days=DAYS)).isoformat()
    out = {}
    for lg in leagues:
        try:
            recs = load_picks(lg, since=since)
        except TypeError:
            recs = load_picks(lg)
        except Exception:                                       # noqa: BLE001
            continue
        f = fit(recs, today)
        f["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        save(KEY.format(league=lg), f)
        _cache.pop(lg, None)
        out[lg] = f
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    import props_engine as PE
    argv = list(sys.argv[1:] if argv is None else argv)
    if (argv[0] if argv else "fit") == "fit":
        for lg, f in refit(PE._et_today()).items():
            print(f"{lg}: n={f['n']} scale {f['scale']} (raw {f['raw_scale']}), total shift {f['total_shift']} "
                  f"(raw {f['raw_shift']}, n={f['n_tot']})")
        return 0
    print("usage: python game_calibration.py fit")
    return 2


if __name__ == "__main__":
    sys.exit(main())
