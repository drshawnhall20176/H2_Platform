"""
day_store.py -- heavy graded summaries computed once and shared by every visitor and both sites (Nov 29).

Site audit, Nov 29: Model Record took 112 s to open. Its sections re-grade 30 days of picks on every visit (report
card 39 s, the rule records 16 s, the 💰 scoreboard 16 s, the pick-pace groups 20 s, timed from a GitHub runner), and
Streamlit's own cache lives in one process -- each site, and every restart, paid the full cost again. These numbers
only change when the morning review grades a new slate, so each is saved in the model database the first time it's
computed and read back by everyone after.

A saved value is reused while it's FRESH: saved after FRESH_AFTER_ET (the morning grading is done by then) today, or
less than MAX_AGE_H hours old. The morning review warms them (warm()) so the first visitor doesn't wait either.
"""
from __future__ import annotations

import copy
import json
import time as _time
from datetime import datetime, timezone
from typing import Callable, Optional

KEY = "daystore:{name}:{day}"
FRESH_AFTER_ET = 9          # hour (ET) by which the morning grading is done
# Nov 30 (live: Model Record took ~7 s on every visit to the members' site): the sections are big saved settings, too big
# for model_store's own memo, so each visit downloaded and parsed them again. The parsed value is kept per process for
# MEMO_TTL seconds while it stays fresh; callers get their own copy.
MEMO_TTL = 600
_MEMO: dict = {}
MAX_AGE_H = 3


def _fresh(at: Optional[str], now: datetime) -> bool:
    import pytz
    try:
        t = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    et = pytz.timezone("US/Eastern")
    if t.astimezone(et).date() == now.astimezone(et).date() and t.astimezone(et).hour >= FRESH_AFTER_ET:
        return True
    return (now - t).total_seconds() < MAX_AGE_H * 3600


def _remember(k: str, at, v) -> None:
    if len(_MEMO) >= 24:
        _MEMO.pop(next(iter(_MEMO)))
    _MEMO[k] = (at, v, _time.time())


def get(name: str, day: str, fn: Callable, now: Optional[datetime] = None, load: Callable = None,
        save: Callable = None, force: bool = False, keep: Optional[Callable] = None):
    """fn() once per day for everyone: the saved value when fresh, else computed now and saved. JSON round-trip, so
    tuples come back as lists. Never fails because of the store -- it falls back to computing. `keep(v)` False = return
    v without saving it (an empty answer is never shared)."""
    now = now or datetime.now(timezone.utc)
    k = KEY.format(name=name, day=day)
    default_io = load is None and save is None
    if default_io and not force:                                # Nov 30: the parsed copy, while it is fresh
        hit = _MEMO.get(k)
        if hit and _fresh(hit[0], now) and _time.time() - hit[2] < MEMO_TTL:
            return copy.deepcopy(hit[1])
    try:
        if load is None or save is None:
            import model_store as MS
            load, save = load or MS.get_setting, save or MS.save_setting
        if not force:
            rec = load(k, None)
            if isinstance(rec, dict) and "v" in rec and _fresh(rec.get("at"), now):
                if default_io:
                    _remember(k, rec.get("at"), rec["v"])
                return copy.deepcopy(rec["v"]) if default_io else rec["v"]
    except Exception:                                           # noqa: BLE001
        load = None
    v = fn()
    out = json.loads(json.dumps(v, default=str))
    try:
        if save is not None and (keep is None or keep(v)):
            save(k, {"at": now.isoformat(timespec="seconds"), "v": out})
            if default_io:
                _remember(k, now.isoformat(timespec="seconds"), out)
    except Exception:                                           # noqa: BLE001
        pass
    return copy.deepcopy(out) if default_io else out


# --------------------------------------------------------------------------- Model Record's sections
def report_card(keys, day: str, **kw):
    import report_card as RC
    return get("report_card", day, lambda: RC.card(list(keys), today=day), **kw)


def rule_records(end: str, day: str, **kw):
    import pick_ledger as PL
    return get("rule_records", day, lambda: PL.rule_records(end), **kw)


def money_scoreboard(day: str, **kw):
    import money_scoreboard as MSB
    return get("money_scoreboard", day, MSB.scoreboard, **kw)


def ledger_picks(kind: str, sports_, start: str, end: str, day: str, **kw):
    import picks_performance as PP
    return get(f"ledger_picks:{kind}:{'-'.join(sports_)}:{start}", day,
               lambda: PP.ledger_picks(kind, sports_, start, end), **kw)


def warm(day: Optional[str] = None) -> dict:
    """Compute and save every section for today (the morning review calls this after grading)."""
    import props_engine as PE
    import picks_performance as PP
    import sports
    from datetime import date, timedelta
    day = day or PE._et_today()
    end = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    live = [s.key for s in sports.enabled_sports() if sports.in_season(s.key)]
    done = {}
    for name, f in (("report_card", lambda: report_card(tuple(k for k in live if sports.get(k).has_projections), day,
                                                        force=True)),
                    ("rule_records", lambda: rule_records(end, day, force=True)),
                    ("money_scoreboard", lambda: money_scoreboard(day, force=True))):
        try:
            f()
            done[name] = "ok"
        except Exception as e:                                  # noqa: BLE001
            done[name] = f"{type(e).__name__}"
    for g in PP.GROUPS:
        try:
            ledger_picks(g["kind"], g["sports"], g["from"], end, day, force=True)
            done[g["key"]] = "ok"
        except Exception as e:                                  # noqa: BLE001
            done[g["key"]] = f"{type(e).__name__}"
    return done
