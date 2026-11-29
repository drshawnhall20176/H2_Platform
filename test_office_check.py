import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))


def test_every_office_page_is_found():
    import office as OF
    import office_check as OC
    assert len(OC.pages()) == len(OF.PAGES)


def test_data_health_reads_the_office_check():
    from datetime import datetime, timezone
    import season_health as SH
    now = datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)
    store = {"officecheck:last": {"at": "2026-11-29T19:00:00+00:00", "pages": 16, "failed": ["18_Bet_Log"], "slow": []}}
    rows = SH.checks(now=now, get=lambda k, d=None: store.get(k, d), review=lambda *a: None, rss=lambda: None,
                     in_season=lambda s: False, fit_dates=lambda: [], pickem_app="x")
    r = next(x for x in rows if x["name"] == "Owner Office page check")
    assert r["status"] == "missing" and "18_Bet_Log" in r["note"]
