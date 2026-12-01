"""
experiments.py -- the experiment log: every change to the model and its rules, dated, with what happened after
(Dec 1, owner: industry item 6).

Entries come from where the platform already records changes, plus the owner's own notes:
  * rules.RULES        -- each rule version and the slate it started on;
  * model_store        -- approved tunings, calibrations and blend weights (approved_ts);
  * shutoff            -- markets switched off by their record (since) and by decision (MANUAL, the owner's pauses);
  * orders             -- Morning orders decisions;
  * NOTES_KEY          -- anything the owner logs by hand ("raised the NBA rebounds bar").
impact() compares the shown picks' record (market_guide rows: one unit a pick at the shown price, and the close) in
the DAYS before and after an entry's date, for its sport (and market, when it names one).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence

NOTES_KEY = "experiments:notes"
DAYS = 30


def _day(ts) -> str:
    return str(ts or "")[:10]


def entries(get=None, tunings: Optional[Callable] = None) -> List[Dict]:
    """[{"day", "source", "sport", "market", "what"}] newest first."""
    out: List[Dict] = []
    try:
        import rules as RU
        for rule, versions in RU.RULES.items():
            for v in versions:
                out.append({"day": v["from"], "source": "Rule", "sport": "", "market": rule,
                            "what": f"{rule} v{v['v']}: {v['what']}"})
    except Exception:                                           # noqa: BLE001
        pass
    try:
        import model_store as MS
        tn = tunings or (lambda: (MS.list_tuning(False), MS.list_calibration(False), MS.list_blend(False)))
        tun, cal, bl = tn()
        for t in tun or []:
            out.append({"day": _day(t.get("approved_ts")), "source": "Tuning", "sport": t.get("sport") or "",
                        "market": t.get("market") or "",
                        "what": f"× {float(t.get('factor') or 1):.2f}" + (f" — {t['reason']}" if t.get("reason") else "")
                        + ("" if t.get("active") in (1, True, None) else " (since retired)")})
        for c in cal or []:
            out.append({"day": _day(c.get("approved_ts")), "source": "Calibration", "sport": c.get("sport") or "",
                        "market": "", "what": f"spread s = {float(c.get('s') or 0):.2f}"
                        + ("" if c.get("active") in (1, True, None) else " (since retired)")})
        for b in bl or []:
            out.append({"day": _day(b.get("approved_ts")), "source": "Blend", "sport": b.get("sport") or "",
                        "market": b.get("market") or "", "what": f"model weight {float(b.get('w') or 0):.2f}"
                        + ("" if b.get("active") in (1, True, None) else " (since retired)")})
    except Exception:                                           # noqa: BLE001
        pass
    try:
        import shutoff as SO
        for k, m in SO.MANUAL.items():
            sp, mk, kind = k.split("|")
            out.append({"day": m["since"], "source": "Pause", "sport": sp, "market": "" if mk == "*" else mk,
                        "what": f"{kind} paused by decision — {m['why']}"})
        st_ = SO._load(get) if get is not None else SO._load()
        for k, since in (st_.get("since") or {}).items():
            sp, mk, kind = k.split("|")
            out.append({"day": since, "source": "Switch-off", "sport": sp, "market": mk,
                        "what": f"{kind} switched off by its record"})
        for k, m in (SO.owner_paused(get) if get is not None else SO.owner_paused()).items():
            sp, mk = k.split("|", 1)
            out.append({"day": m["since"], "source": "Your pause", "sport": sp, "market": "" if mk == "*" else mk,
                        "what": m.get("why") or "paused from Morning orders"})
    except Exception:                                           # noqa: BLE001
        pass
    for n in notes(get):
        out.append({"day": n.get("day"), "source": "Your note", "sport": n.get("sport") or "",
                    "market": n.get("market") or "", "what": n.get("what") or ""})
    out = [e for e in out if e.get("day")]
    out.sort(key=lambda e: e["day"], reverse=True)
    return out


def notes(get=None) -> List[Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return list(get(NOTES_KEY, None) or [])
    except Exception:                                           # noqa: BLE001
        return []


def add_note(day: str, what: str, sport: str = "", market: str = "", get=None, save=None) -> bool:
    if not what.strip():
        return False
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    cur = list(get(NOTES_KEY, None) or [])
    cur.append({"day": day, "what": what.strip(), "sport": sport, "market": market,
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return bool(save(NOTES_KEY, cur))


def impact(entry: Dict, rows: Sequence[Dict], days: int = DAYS) -> Dict:
    """{"before": record, "after": record, "days_after"} for the entry's sport / market. rows: market_guide-style
    graded picks carrying "_day", "sport", "market"."""
    import lanes as LA
    d = date.fromisoformat(entry["day"])
    lo, hi = (d - timedelta(days=days)).isoformat(), (d + timedelta(days=days)).isoformat()
    sp, mk = entry.get("sport"), entry.get("market")

    def fits(r):
        if sp and r.get("sport") != sp:
            return False
        if mk and entry.get("source") not in ("Rule",) and r.get("market") != mk:
            return False
        return True

    pool = [r for r in rows if fits(r)]
    before = LA.record(r for r in pool if lo <= r.get("_day", "") < entry["day"])
    after = LA.record(r for r in pool if entry["day"] <= r.get("_day", "") < hi)
    return {"before": before, "after": after}
