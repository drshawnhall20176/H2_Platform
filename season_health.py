"""
season_health.py -- is everything the in-season sports depend on fresh right now? (Nov 29)

Site audit, Nov 29: Data Health tracked only the baseball files (out of season) and called itself all green while the
college data quota had run out, the weekly calibration refresh had failed and the members' site had run out of memory
twice. This checks what today's slates actually run on, each against how fresh it should be:

  memory              the app's own process (cache_guard.rss_mb) against the cache watchdog's limit
  morning review      each in-season sport's daily review saved this morning (after 9 AM ET)
  long-shot scan      each long-shot sport's scan within the last 4 hours, on a day with games
  rule scoreboard     saved today
  shut-off refit      saved today
  pick'em board       your pick'em app's board saved within 30 minutes (once anyone has opened it today)
  calibration         the newest market calibration fit within 8 days (the refresh is weekly)
  college data        the college football game-stats file updated within 2 days, in season

Every check returns {"name", "status": "ok"/"stale"/"missing", "last", "note"}. Never raises.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

ICON = {"ok": "🟢", "stale": "🟡", "missing": "🔴"}
LONG_SHOT_SPORTS = ("NBA", "NFL", "NHL", "NCAAF")
FOOTBALL_DAYS = {"NFL": (0, 3, 6), "NCAAF": (1, 2, 3, 4, 5)}   # weekdays (Mon=0) each plays
FIRST_SCAN_HOUR = 9                                             # ET: the hourly warm-slates job scans from ~7:41 AM
REVIEW_SPORTS = ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB")


def _parse(at) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _age(at, now: datetime) -> Optional[timedelta]:
    t = _parse(at)
    return None if t is None else now - t


def _row(name, status, last=None, note="") -> Dict:
    return {"name": name, "status": status, "last": last, "note": note}


def _fresh(name: str, at, now: datetime, within: timedelta, what: str) -> Dict:
    age = _age(at, now)
    if age is None:
        return _row(name, "missing", None, f"no {what} saved")
    mins = int(age.total_seconds() // 60)
    when = f"{mins} min ago" if mins < 120 else f"{mins // 60} h ago"
    return _row(name, "ok" if age <= within else "stale", _parse(at), f"{what} {when}")


_SLATES: Dict[str, tuple] = {}


def _played_yesterday(sport: str, today, has_games=None) -> bool:
    """Had the sport a slate yesterday? The injected has_games when given; else the saved prop snapshots' slate dates
    (cached 10 minutes); unknown counts as yes, so a real miss is never hidden."""
    from datetime import timedelta as _td
    import time as _t
    y = (today - _td(days=1)).isoformat()
    if has_games is not None:
        try:
            return bool(has_games(sport, y))
        except Exception:                                       # noqa: BLE001
            return True
    hit = _SLATES.get(sport)
    if not hit or _t.time() - hit[0] > 600:
        try:
            import model_store as MS
            hit = (_t.time(), set(MS.snapshot_dates(sport)))
        except Exception:                                       # noqa: BLE001
            return True
        _SLATES[sport] = hit
    return (y in hit[1]) if hit[1] else True


def checks(now: Optional[datetime] = None, get: Optional[Callable] = None, review: Optional[Callable] = None,
           rss: Optional[Callable] = None, in_season: Optional[Callable] = None, has_games: Optional[Callable] = None,
           fit_dates: Optional[Callable] = None, file_mtime: Optional[Callable] = None,
           pickem_app: Optional[str] = None) -> List[Dict]:
    import pytz
    now = now or datetime.now(timezone.utc)
    et = now.astimezone(pytz.timezone("US/Eastern"))
    day = et.strftime("%Y-%m-%d")
    out: List[Dict] = []
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
            try:                                                # Nov 30 (owner's live profile: ~1 s of Data Health
                _app = pickem_app                               # was these reads one at a time): one query for all
                if _app is None:
                    import my_books as _MB
                    _app = _MB.app()
                MS.prefetch_settings([f"longshots:{sp}:{day}" for sp in LONG_SHOT_SPORTS]
                                     + ["siteaudit:last", "officecheck:last", "rules:scoreboard", "shutoff:status",
                                        f"pkboard:{_app}:{day}"])
            except Exception:                                   # noqa: BLE001
                pass
        if review is None:
            import model_store as MS
            review = lambda sp, d: MS.load_daily_review(sp, d)          # noqa: E731
        if in_season is None:
            import sports as S
            in_season = S.in_season
    except Exception:                                                   # noqa: BLE001
        return [_row("Model database", "missing", None, "couldn't reach the database")]

    # memory
    try:
        import cache_guard as CG
        used = (rss or CG.rss_mb)()
        lim = CG.limit_mb()
        if used is None:
            out.append(_row("Memory", "ok", None, "not measurable here"))
        else:
            st_ = "ok" if used < lim * 0.75 else "stale" if used < lim else "missing"
            out.append(_row("Memory", st_, None, f"{used:,.0f} MB of the {lim:,.0f} MB the cache watchdog allows"))
    except Exception:                                                   # noqa: BLE001
        pass

    # morning reviews
    for sp in REVIEW_SPORTS:
        try:
            if not in_season(sp):
                continue
            rep = review(sp, day)
            # Dec 2 (owner's screenshot: "NFL morning review not saved yet today" on a Wednesday): the review grades
            # yesterday's slate, so a football sport that didn't play yesterday has nothing to review
            if not rep and sp in FOOTBALL_DAYS and not _played_yesterday(sp, et.date(), has_games):
                continue
            if rep:
                out.append(_row(f"{sp} morning review", "ok", None, "saved this morning"))
            else:
                out.append(_row(f"{sp} morning review", "stale" if et.hour >= 9 else "ok", None,
                                "not saved yet today" + ("" if et.hour >= 9 else " (it runs before 9 AM)")))
        except Exception:                                               # noqa: BLE001
            continue

    # long-shot scans
    for sp in LONG_SHOT_SPORTS:
        try:
            if not in_season(sp):
                continue
            rec = get(f"longshots:{sp}:{day}", None) or {}
            if not rec and has_games is not None and not has_games(sp, day):
                continue
            # Dec 2 scrub: NFL on a Wednesday has nothing to scan, and before the first scan a normal morning isn't red
            if not rec and sp in FOOTBALL_DAYS and et.weekday() not in FOOTBALL_DAYS[sp]:
                continue
            if not rec and et.hour < FIRST_SCAN_HOUR:
                out.append(_row(f"{sp} long-shot scan", "ok", None,
                                f"not scanned yet today (the first scan runs after {FIRST_SCAN_HOUR % 12 or 12} "
                                f"{'AM' if FIRST_SCAN_HOUR < 12 else 'PM'})"))
                continue
            r = _fresh(f"{sp} long-shot scan", rec.get("at"), now, timedelta(hours=4), "scanned")
            if r["status"] == "stale" and et.hour < FIRST_SCAN_HOUR:
                # Dec 11: GitHub started the 10:41 PM scan at 1:09 AM, so "today" had a scan by 5 AM -- 4 hours old
                # with nothing due until morning. Before the first scan an old overnight scan is normal, not late.
                r["status"] = "ok"
                r["note"] += f" · next scan after {FIRST_SCAN_HOUR % 12 or 12} {'AM' if FIRST_SCAN_HOUR < 12 else 'PM'}"
            if rec and not rec.get("games"):
                r["note"] += " · no games left to scan"
            out.append(r)
        except Exception:                                               # noqa: BLE001
            continue

    # the nightly page check (tools/site_audit.py)
    try:
        rec = get("siteaudit:last", None) or {}
        if rec:
            age = _age(rec.get("at"), now)
            failed, slow = rec.get("failed") or [], rec.get("slow") or []
            st_ = "missing" if failed else ("stale" if (age is None or age > timedelta(hours=30)) else "ok")
            note = (f"{rec.get('pages')} pages opened" + (f" · failed: {', '.join(failed[:4])}" if failed else "")
                    + (f" · over 30 s: {', '.join(slow[:4])}" if slow else ""))
            out.append(_row("Nightly page check", st_, _parse(rec.get("at")), note))
    except Exception:                                                   # noqa: BLE001
        pass

    # Nov 29: the Owner Office pages (tools/office_check.py, same nightly run)
    try:
        rec = get("officecheck:last", None) or {}
        if rec:
            age = _age(rec.get("at"), now)
            failed = rec.get("failed") or []
            st_ = "missing" if failed else ("stale" if (age is None or age > timedelta(hours=30)) else "ok")
            out.append(_row("Owner Office page check", st_, _parse(rec.get("at")),
                            f"{rec.get('pages')} pages opened" + (f" · failed: {', '.join(failed[:4])}" if failed else "")
                            + (f" · over 30 s: {', '.join((rec.get('slow') or [])[:4])}" if rec.get("slow") else "")))
    except Exception:                                                   # noqa: BLE001
        pass

    # rule scoreboard and shut-off
    for key, name in (("rules:scoreboard", "Rule scoreboard"), ("shutoff:status", "Shut-off refit")):
        try:
            rec = get(key, None) or {}
            ok = str(rec.get("day") or "") == day
            # Dec 11: the rule scoreboard refits ~6:40 AM ET; before the morning's jobs are due, yesterday's refit is
            # the current one, not a late one (it read yellow at 5:38 AM with nothing late)
            early = (not ok and et.hour < FIRST_SCAN_HOUR
                     and str(rec.get("day") or "") == (et - timedelta(days=1)).strftime("%Y-%m-%d"))
            out.append(_row(name, "ok" if (ok or early) else ("stale" if rec else "missing"), _parse(rec.get("at")),
                            "refit this morning" if ok else
                            f"yesterday's refit; today's runs this morning" if early else
                            f"last refit for {rec.get('day') or 'never'}"))
        except Exception:                                               # noqa: BLE001
            continue

    # pick'em board
    try:
        if pickem_app is None:
            import my_books as MB
            pickem_app = MB.app()
        rec = get(f"pkboard:{pickem_app}:{day}", None) or {}
        if rec:
            out.append(_fresh(f"Pick'em board ({pickem_app})", rec.get("at"), now, timedelta(minutes=30), "saved"))
    except Exception:                                                   # noqa: BLE001
        pass

    # calibration
    try:
        if fit_dates is None:
            def fit_dates():
                import calibration_corrections as CC
                import sports as S
                ds = []
                try:                                            # Nov 30: one query for every pair below
                    CC.prefetch_latest([(sp, mk) for sp in REVIEW_SPORTS
                                        for mk in list(getattr(S.get(sp), "market_map", {}) or {})[:6]])
                except Exception:                               # noqa: BLE001
                    pass
                for sp in REVIEW_SPORTS:
                    for mk in list(getattr(S.get(sp), "market_map", {}) or {})[:6]:
                        f = CC.latest_fit(sp, mk)
                        if f and f.get("fitted_at"):
                            ds.append(f["fitted_at"])
                return ds
        ds = [d for d in (_parse(x) for x in fit_dates() or []) if d]
        if ds:
            out.append(_fresh("Market calibration", max(ds).isoformat(), now, timedelta(days=8), "last fit"))
        else:
            out.append(_row("Market calibration", "missing", None, "no fit found"))
    except Exception:                                                   # noqa: BLE001
        pass

    # college football data files
    try:
        if in_season("NCAAF"):
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ncaaf_player_game_stats.csv")
            mt = (file_mtime or (lambda p: os.path.getmtime(p) if os.path.exists(p) else None))(path)
            if mt is None:
                out.append(_row("College football stats", "missing", None, "file not found"))
            else:
                at = datetime.fromtimestamp(mt, tz=timezone.utc).isoformat()
                r = _fresh("College football stats", at, now, timedelta(days=2), "updated")
                if r["status"] != "ok":
                    r["note"] += " — the college data service may be out of quota (refresh-ncaaf)"
                out.append(r)
    except Exception:                                                   # noqa: BLE001
        pass
    return out


def overall(rows: List[Dict]) -> str:
    if any(r["status"] == "missing" for r in rows):
        return "missing"
    if any(r["status"] == "stale" for r in rows):
        return "stale"
    return "ok"
