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
    rows = _checks(store, reviews=("NBA",), rss=2100.0, fits=[(NOW - timedelta(days=14)).isoformat()],
                   mtime=(NOW - timedelta(days=4)).timestamp())
    by = {r["name"]: r for r in rows}
    assert by["Memory"]["status"] == "missing"
    assert by["NFL morning review"]["status"] == "stale"
    assert by["NFL long-shot scan"]["status"] == "missing"
    assert by["Rule scoreboard"]["status"] == "stale"
    assert by["Market calibration"]["status"] == "stale"
    assert by["College football stats"]["status"] == "stale" and "quota" in by["College football stats"]["note"]
    assert SH.overall(rows) == "missing"


def test_a_morning_before_the_first_scan_and_a_no_football_day_are_not_red():
    wed_6am = datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc)      # Wednesday 6 AM ET (Dec 2 scrub: all red)
    rows = SH.checks(now=wed_6am, get=lambda k, d=None: d, review=lambda sp, d: True, rss=lambda: 500.0,
                     in_season=lambda sp: sp in ("NBA", "NFL", "NCAAF"), has_games=lambda sp, d: True,
                     fit_dates=lambda: [], file_mtime=lambda p: None, pickem_app="pick6")
    by = {r["name"]: r for r in rows}
    assert "NFL long-shot scan" not in by and "NCAAF long-shot scan" in by
    assert by["NBA long-shot scan"]["status"] == "ok" and "not scanned yet" in by["NBA long-shot scan"]["note"]


def test_no_football_review_is_expected_the_day_after_no_football():
    wed_930 = datetime(2026, 12, 2, 14, 30, tzinfo=timezone.utc)     # Wednesday 9:30 AM ET; no NFL on Tuesday
    rows = SH.checks(now=wed_930, get=lambda k, d=None: d, review=lambda sp, d: sp != "NFL", rss=lambda: 500.0,
                     in_season=lambda sp: sp in ("NBA", "NFL", "NCAAF"), has_games=lambda sp, d: sp != "NFL",
                     fit_dates=lambda: [], file_mtime=lambda p: None, pickem_app="pick6")
    assert "NFL morning review" not in {r["name"] for r in rows}
    mon_930 = datetime(2026, 11, 30, 14, 30, tzinfo=timezone.utc)    # Monday: NFL played Sunday
    rows = SH.checks(now=mon_930, get=lambda k, d=None: d, review=lambda sp, d: sp != "NFL", rss=lambda: 500.0,
                     in_season=lambda sp: sp in ("NBA", "NFL", "NCAAF"), has_games=lambda sp, d: True,
                     fit_dates=lambda: [], file_mtime=lambda p: None, pickem_app="pick6")
    assert {r["name"]: r["status"] for r in rows}["NFL morning review"] == "stale"
