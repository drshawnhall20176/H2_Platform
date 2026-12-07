"""Dec 7: the Pick'em Board shows a total and yesterday W-L of its entry-grade lines (neutral fake data)."""
from datetime import date

import pickem_slip as PS


def _store(days):
    data = {PS.KEY.format(app="prizepicks", date=d): {"graded": {"n": 10, "hits": 5, "cleared": c}} for d, c in days.items()}
    return lambda k, d=None: data.get(k, d)


def test_total_and_yesterday():
    get = _store({"2026-12-06": [4, 3, 0.6], "2026-12-05": [5, 2, 0.6]})
    out = PS.wl_pair("prizepicks", date(2026, 12, 7), get=get)
    assert out["total"] == {"w": 5, "l": 4}
    assert out["yday"] == {"w": 3, "l": 1}


def test_no_grades_yesterday_is_empty():
    out = PS.wl_pair("prizepicks", date(2026, 12, 7), get=_store({"2026-12-04": [2, 1, 0.6]}))
    assert out["total"] == {"w": 1, "l": 1} and out["yday"] == {"w": 0, "l": 0}
