"""Nov 29: heavy graded summaries computed once a day and shared (day_store.py)."""
from datetime import datetime, timezone

import day_store as DS


def test_computed_once_then_read_back_while_fresh():
    store, calls = {}, []
    load = lambda k, d=None: store.get(k, d)                    # noqa: E731
    save = lambda k, v: store.__setitem__(k, v)                 # noqa: E731

    def fn():
        calls.append(1)
        return {"rows": [(1, 2)]}
    now = datetime(2026, 11, 29, 16, 0, tzinfo=timezone.utc)    # 11 AM ET: after the morning grading
    assert DS.get("x", "2026-11-29", fn, now=now, load=load, save=save) == {"rows": [[1, 2]]}
    assert DS.get("x", "2026-11-29", fn, now=now, load=load, save=save) == {"rows": [[1, 2]]}
    assert len(calls) == 1
    DS.get("x", "2026-11-29", fn, now=now, load=load, save=save, force=True)
    assert len(calls) == 2


def test_a_value_saved_before_the_morning_grading_is_refreshed_later():
    store = {"daystore:x:2026-11-29": {"at": "2026-11-29T08:00:00+00:00", "v": "old"}}     # 3 AM ET
    now = datetime(2026, 11, 29, 16, 0, tzinfo=timezone.utc)
    got = DS.get("x", "2026-11-29", lambda: "new", now=now, load=lambda k, d=None: store.get(k, d),
                 save=lambda k, v: store.__setitem__(k, v))
    assert got == "new" and store["daystore:x:2026-11-29"]["v"] == "new"


def test_a_broken_store_still_answers():
    def bad(*a, **k):
        raise RuntimeError("db down")
    assert DS.get("x", "2026-11-29", lambda: 5, load=bad, save=bad) == 5


def test_keep_false_returns_without_saving():
    import day_store as DS
    saved = {}
    v = DS.get("x", "2026-11-29", lambda: {"rows": []}, load=lambda k, d: None,
               save=lambda k, val: saved.__setitem__(k, val), keep=lambda v: bool(v["rows"]))
    assert v == {"rows": []} and saved == {}
    DS.get("x", "2026-11-29", lambda: {"rows": [1]}, load=lambda k, d: None,
           save=lambda k, val: saved.__setitem__(k, val), keep=lambda v: bool(v["rows"]))
    assert saved
