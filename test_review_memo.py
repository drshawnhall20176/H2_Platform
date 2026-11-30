"""Nov 30: tag_records / line_history keep each sport's morning-review answer 15 minutes (never an empty one)."""
import cache_guard as CG
import model_record as MR
import model_store as MS
import pick_records as PR


def _fake(monkeypatch, calls, report):
    monkeypatch.setattr(MS, "daily_review_mornings", lambda sp: (calls.append(sp), ["2026-11-30"])[1])
    monkeypatch.setattr(MS, "load_daily_review", lambda sp, m: report)


def test_tag_records_memo(monkeypatch):
    calls = []
    _fake(monkeypatch, calls, {"trend": {"use": [{"Use": "🃏 Bet", "Hits": 6, "Graded": 10}]}})
    a = PR.tag_records("NBA")
    b = PR.tag_records("NBA")
    assert a == b and a and len(calls) == 1
    a.clear()                                                   # callers get their own copy
    assert PR.tag_records("NBA")
    CG.clear_module_caches()
    PR.tag_records("NBA")
    assert len(calls) == 2


def test_tag_records_empty_not_kept(monkeypatch):
    calls = []
    _fake(monkeypatch, calls, {})
    assert PR.tag_records("NHL") == {} and PR.tag_records("NHL") == {}
    assert len(calls) == 2


def test_line_history_memo(monkeypatch):
    calls = []
    _fake(monkeypatch, calls, {"trend": {"lines": [{"Market": "Points", "Lines": 40}]}})
    assert MR.line_history("NBA") == MR.line_history("NBA") == [{"Market": "Points", "Lines": 40}]
    assert len(calls) == 1
    CG.clear_module_caches()
    MR.line_history("NBA")
    assert len(calls) == 2
