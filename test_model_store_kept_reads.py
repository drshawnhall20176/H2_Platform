"""Nov 30: tunings / blends / morning reviews are kept briefly; a change through model_store empties the copy."""
import model_store as MS


def test_kept_and_cleared(monkeypatch):
    calls = []
    monkeypatch.setattr(MS, "_list_tuning_read", lambda active_only=True, db_path=None: (calls.append(1), [{"f": 1}])[1])
    MS._READ_MEMO.clear()
    a = MS.list_tuning()
    a[0]["f"] = 9                                               # callers get their own copy
    assert MS.list_tuning() == [{"f": 1}] and len(calls) == 1
    MS._read_changed()
    MS.list_tuning()
    assert len(calls) == 2


def test_writers_clear(monkeypatch):
    MS._READ_MEMO[("x",)] = (0, 1)
    monkeypatch.setattr(MS, "_test_run", lambda db: True)
    MS.approve_tuning("NBA", "pts", 1.0, "r")
    assert not MS._READ_MEMO
    MS._READ_MEMO[("x",)] = (0, 1)
    MS.save_daily_review("NBA", "2026-11-30", {})
    assert not MS._READ_MEMO


def test_explicit_db_path_never_kept(monkeypatch):
    calls = []
    monkeypatch.setattr(MS, "_list_blend_read", lambda active_only=True, db_path=None: (calls.append(1), [1])[1])
    MS.list_blend(db_path="x.db")
    MS.list_blend(db_path="x.db")
    assert len(calls) == 2
