import line_history as LH


def test_sport_index_is_read_once_and_shared(monkeypatch):
    calls = []
    monkeypatch.setattr(LH, "USING_POSTGRES", True)
    monkeypatch.setattr(LH, "_pg_index", lambda sp, since=None: calls.append(sp) or [
        {"player": "A", "market": "Points", "line": 20.5}])
    LH._INDEX_MEMO.clear()
    a = LH.sport_index("NBA", since="2026-11-29")
    b = LH.sport_index("NBA", since="2026-11-29")
    assert calls == ["NBA"] and a == b and a[("A", "Points")][0]["line"] == 20.5
    a.pop(("A", "Points"))                                      # a caller changing its copy leaves the shared one alone
    assert ("A", "Points") in LH.sport_index("NBA", since="2026-11-29")
    LH.sport_index("NBA", since="2026-11-28")
    assert calls == ["NBA", "NBA"]
    LH._INDEX_MEMO.clear()
