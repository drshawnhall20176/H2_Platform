"""Dec 7: the Pick'em Board shows a total and yesterday W-L of its entry-grade lines (neutral fake data)."""
from datetime import date

import pickem_slip as PS


def _store(days, app="prizepicks"):
    data = {PS.KEY.format(app=app, date=d): {"graded": {"n": 10, "hits": 5, "cleared": c}} for d, c in days.items()}
    return lambda k, d=None: data.get(k, d)


def test_total_and_yesterday():
    get = _store({"2026-12-06": [4, 3, 0.6], "2026-12-05": [5, 2, 0.6]})
    out = PS.wl_pair("prizepicks", date(2026, 12, 7), get=get)
    assert out["total"] == {"w": 5, "l": 4}
    assert out["yday"] == {"w": 3, "l": 1}


def test_no_grades_yesterday_is_empty():
    out = PS.wl_pair("prizepicks", date(2026, 12, 7), get=_store({"2026-12-04": [2, 1, 0.6]}))
    assert out["total"] == {"w": 1, "l": 1} and out["yday"] == {"w": 0, "l": 0}


def _line(chance, hit, basis="books"):
    return {"chance": chance, "hit": hit, "basis": basis, "needed": None}


def test_entry_grade_uses_the_apps_bar_not_fifty_percent():
    g = [_line(0.51, True), _line(0.53, False), _line(0.57, True), _line(0.60, False), _line(0.70, True, "model")]
    assert PS.summarize(g)["cleared"][:2] == [4, 2]                 # old behaviour without a bar: 50%
    s = PS.summarize(g, bar=0.562)
    assert s["cleared"][:2] == [2, 1] and s["bar"] == 0.562


def test_app_bar_is_the_lowest_leg_break_even():
    import pickem as PK
    pw = PK.APPS["pick6"]["power"]
    assert abs(PS.app_bar("pick6") - max(min(PK.breakeven(m, k) for k, m in pw.items()), 0)) < 1e-9 or \
        PS.app_bar("pick6") >= min(PK.breakeven(m, k) for k, m in pw.items())


def test_earned_needs_volume_and_the_bar():
    days = {"2026-12-06": [200, 101, 0.58]}                         # 50.5% on 200
    out = PS.earned("pick6", date(2026, 12, 7), get=_store(days, "pick6"))
    assert not out["ok"] and out["n"] == 200
    days = {"2026-12-06": [200, 130, 0.58]}                         # 65% on 200
    assert PS.earned("pick6", date(2026, 12, 7), get=_store(days, "pick6"))["ok"]
    days = {"2026-12-06": [20, 18, 0.58]}                           # too few
    assert not PS.earned("pick6", date(2026, 12, 7), get=_store(days, "pick6"))["ok"]


def test_redo_regrades_only_summaries_without_a_bar(monkeypatch):
    saved = {}
    data = {PS.KEY.format(app="pick6", date="2026-12-06"): {"first": {"a": {"x": 1}}, "graded": {"n": 1}},
            PS.KEY.format(app="pick6", date="2026-12-05"): {"first": {"a": {"x": 1}}, "graded": {"n": 1, "bar": 0.56}}}
    monkeypatch.setattr(PS, "grade_lines", lambda lines, day, fetch=None: [_line(0.6, True)])
    out = PS.grade_day("2026-12-06", apps=["pick6"], get=lambda k, d=None: data.get(k, d),
                       put=lambda k, v: saved.update({k: v}), redo=True)
    assert "pick6" in out and saved
    saved.clear()
    out = PS.grade_day("2026-12-05", apps=["pick6"], get=lambda k, d=None: data.get(k, d),
                       put=lambda k, v: saved.update({k: v}), redo=True)
    assert out == {} and not saved
