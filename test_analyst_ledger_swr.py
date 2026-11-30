"""Nov 30: an expired ledger copy (< 30 min) is served at once and refreshed in the background; a write still wins."""
import time

import analyst_ledger as AL


def test_stale_served_and_refreshed(monkeypatch):
    calls = []
    monkeypatch.setattr(AL, "_fetch_calls", lambda *a: (calls.append(1), [{"n": len(calls)}])[1])
    AL._CALLS_MEMO.clear()
    assert AL.fetch_calls() == [{"n": 1}]
    key = next(iter(AL._CALLS_MEMO))
    t, g, rows = AL._CALLS_MEMO[key]
    AL._CALLS_MEMO[key] = (t - AL.CALLS_TTL - 1, g, rows)        # expired, still within the stale window
    assert AL.fetch_calls() == [{"n": 1}]                         # served at once
    for _ in range(100):
        if len(calls) == 2 and not AL._REFRESHING:
            break
        time.sleep(0.01)
    assert len(calls) == 2
    assert AL.fetch_calls() == [{"n": 2}]                         # the refreshed copy


def test_too_old_reads_now(monkeypatch):
    calls = []
    monkeypatch.setattr(AL, "_fetch_calls", lambda *a: (calls.append(1), [{"n": len(calls)}])[1])
    AL._CALLS_MEMO.clear()
    AL.fetch_calls()
    key = next(iter(AL._CALLS_MEMO))
    t, g, rows = AL._CALLS_MEMO[key]
    AL._CALLS_MEMO[key] = (t - AL.CALLS_STALE - 1, g, rows)
    assert AL.fetch_calls() == [{"n": 2}]


def test_write_wins(monkeypatch):
    calls = []
    monkeypatch.setattr(AL, "_fetch_calls", lambda *a: (calls.append(1), [{"n": len(calls)}])[1])
    AL._CALLS_MEMO.clear()
    AL.fetch_calls()
    AL._wrote()
    assert AL.fetch_calls() == [{"n": 2}]


def test_calls_version_changes_with_copy(monkeypatch):
    monkeypatch.setattr(AL, "_fetch_calls", lambda *a: [{"n": 1}])
    AL._CALLS_MEMO.clear()
    assert AL.calls_version()[1] is None
    AL.fetch_calls()
    v1 = AL.calls_version()
    assert v1[1] is not None
    AL._wrote()
    assert AL.calls_version() != v1
