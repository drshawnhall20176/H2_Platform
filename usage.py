"""
usage.py -- which pages people open, per day and per site (Dec 1, owner: industry item 8, the business dashboard).

Counted in memory and written at most every FLUSH_S seconds (one read-add-write of KEY per process), so a page view
costs nothing. Counts only: no names, no IP addresses -- a random id per browser session tells sessions apart for the
day and is never stored.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Dict, List, Optional

KEY = "usage:{day}"
FLUSH_S = 300
_LOCK = threading.Lock()
_PENDING: Dict[str, Dict] = {}          # day -> {"pages": {aud|slug: n}, "sessions": {aud: n}}
_SEEN: Dict[str, set] = {}              # day -> session ids already counted
_LAST = [time.time()]


def _day() -> str:
    import pytz
    return datetime.now(pytz.timezone("US/Eastern")).date().isoformat()


def is_robot(user_agent: str) -> bool:
    """Dec 8: a headless browser is one of the platform's own jobs (keep-warm, site audit, QC), never a member."""
    ua = (user_agent or "").lower()
    return "headless" in ua or "playwright" in ua


def hit(audience: str, slug: Optional[str], session_id: str, now: Optional[float] = None, save=None, get=None,
        day: Optional[str] = None) -> None:
    import os
    if os.environ.get("H2_QC"):                                 # Dec 8: the QC robots' page views are not members'
        return
    day = day or _day()
    aud = str(audience or "owner")
    with _LOCK:
        p = _PENDING.setdefault(day, {"pages": {}, "sessions": {}})
        k = f"{aud}|{slug or 'today'}"
        p["pages"][k] = p["pages"].get(k, 0) + 1
        seen = _SEEN.setdefault(day, set())
        if session_id not in seen:
            seen.add(session_id)
            p["sessions"][aud] = p["sessions"].get(aud, 0) + 1
        for d in [d for d in _SEEN if d < day]:
            _SEEN.pop(d, None)
        due = (now or time.time()) - _LAST[0] >= FLUSH_S
    if due:
        flush(save=save, get=get, now=now)


def flush(save=None, get=None, now: Optional[float] = None) -> int:
    """Adds the pending counts to the saved ones. Returns how many days were written."""
    with _LOCK:
        pending = {d: v for d, v in _PENDING.items()}
        _PENDING.clear()
        _LAST[0] = now or time.time()
    if not pending:
        return 0
    try:
        if get is None or save is None:
            import model_store as MS
            get, save = get or MS.get_setting, save or MS.save_setting
    except Exception:                                           # noqa: BLE001
        return 0
    n = 0
    for d, add in pending.items():
        try:
            cur = dict(get(KEY.format(day=d), None) or {})
            for part in ("pages", "sessions"):
                m = dict(cur.get(part) or {})
                for k, v in add[part].items():
                    m[k] = int(m.get(k) or 0) + v
                cur[part] = m
            n += bool(save(KEY.format(day=d), cur))
        except Exception:                                       # noqa: BLE001
            continue
    return n


def days(day_list: List[str], get=None) -> Dict[str, Dict]:
    try:
        if get is None:
            import model_store as MS
            got = MS.get_settings([KEY.format(day=d) for d in day_list])
            return {d: got.get(KEY.format(day=d)) or {} for d in day_list}
        return {d: get(KEY.format(day=d), None) or {} for d in day_list}
    except Exception:                                           # noqa: BLE001
        return {}
