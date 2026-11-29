"""Nov 29: Data Health checks what today's slates run on (season_health.py)."""
from datetime import datetime, timedelta, timezone

import season_health as SH

NOW = datetime(2026, 11, 29, 16, 0, tzinfo=timezone.utc)          # 11 AM ET


def _checks(store, reviews=(), rss=500.0, fits=(), mtime=None):
    return SH.checks(now=NOW, get=lambda k, d=None: store.get(k, d), review=lambda sp, d: sp in reviews,
                     rss=lambda: rss, in_season=lambda sp: sp in ("NBA", "NFL", "NCAAF"), has_games=lambda sp, d: True,
                     fit_dates=lambda: list(fits), file_mtime=lambda p: mtime, pickem_app="pick6")


def test_fresh_everything_is_green():
    at = (NOW - timedelta(minutes=30)).isoformat()
    store = {f"longshots:{sp}:2026-11-29": {"at": at, "games": 5} for sp in ("NBA", "NFL", "NCAAF")}
    store.update({"rules:scoreboard": {"day": "2026-11-29"}, "shutoff:status": {"day": "2026-11-29"},
                  "pkboard:pick6:2026-11-29": {"at": (NOW - timedelta(minutes=5)).isoformat()}})
    rows = _checks(store, reviews=("NBA", "NFL", "NCAAF"), fits=[(NOW - timedelta(days=1)).isoformat()],
                   mtime=(NOW - timedelta(hours=10)).timestamp())
    assert SH.overall(rows) == "ok", [r for r in rows if r["status"] != "ok"]


def test_what_went_wrong_on_nov_29_shows_up():
    store = {"rules:scoreboard": {"day": "2026-11-28"}, "shutoff:status": {"day": "2026-11-29"}}
    rows = _checks(store, reviews=("NBA",), rss=1500.0, fits=[(NOW - timedelta(days=14)).isoformat()],
                   mtime=(NOW - timedelta(days=4)).timestamp())
    by = {r["name"]: r for r in rows}
    assert by["Memory"]["status"] == "missing"
    assert by["NFL morning review"]["status"] == "stale"
    assert by["NFL long-shot scan"]["status"] == "missing"
    assert by["Rule scoreboard"]["status"] == "stale"
    assert by["Market calibration"]["status"] == "stale"
    assert by["College football stats"]["status"] == "stale" and "quota" in by["College football stats"]["note"]
    assert SH.overall(rows) == "missing"
