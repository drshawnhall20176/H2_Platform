"""Nov 30: latest fits for many pairs in one query, read back by latest_fit from the memo."""
import contextlib
import calibration_corrections as CC


class _Cur:
    def __init__(self, rows, log):
        self.rows, self.log = rows, log
    def execute(self, q, params):
        self.log.append((q, params))
    def fetchall(self):
        return self.rows
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class _Con:
    def __init__(self, rows, log):
        self.rows, self.log = rows, log
    def cursor(self, cursor_factory=None):
        return _Cur(self.rows, self.log)


def test_one_query_fills_the_memo(monkeypatch):
    log = []
    rows = [{"sport": "NBA", "market": "Points", "fitted_at": "2026-11-29", "id": 9}]
    monkeypatch.setattr(CC, "USING_POSTGRES", True)
    monkeypatch.setattr(CC, "_pg_conn", contextlib.contextmanager(lambda: (yield _Con(rows, log))))
    monkeypatch.setattr(CC, "_pg_latest", lambda s, m: (_ for _ in ()).throw(AssertionError("one query only")))
    CC._MEMO.clear()
    assert CC.prefetch_latest([("NBA", "Points"), ("NBA", "Assists")]) == 2
    assert len(log) == 1 and "DISTINCT ON" in log[0][0]
    assert CC.latest_fit("NBA", "Points")["fitted_at"] == "2026-11-29"
    assert CC.latest_fit("NBA", "Assists") is None
    CC._MEMO.clear()


def test_sqlite_is_a_no_op(monkeypatch):
    monkeypatch.setattr(CC, "USING_POSTGRES", False)
    assert CC.prefetch_latest([("NBA", "Points")]) == 0
