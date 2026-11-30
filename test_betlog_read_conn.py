import time

import betlog as B


class _Cur:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a):
        pass

    def fetchall(self):
        return [(c,) for c in B._PG_COLUMNS]


class _Con:
    closed = False

    def __init__(self):
        self.autocommit, self.commits = False, 0

    def cursor(self):
        return _Cur()

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def test_a_read_runs_in_one_round_trip_and_the_connection_goes_back_normal(monkeypatch):
    """Nov 30: BEGIN + query + COMMIT was three round trips (~0.2 s) for every read on the site."""
    c = _Con()
    monkeypatch.setattr(B, "_PG_POOL", [(c, time.time())])
    monkeypatch.setattr(B, "_PG_SCHEMA_DONE", True)
    with B._pg_conn(read=True) as con:
        assert con.autocommit is True
    assert c.autocommit is False and c.commits == 0
    with B._pg_conn() as con:                                     # a write still commits as before
        assert con.autocommit is False
    assert c.commits == 1


def test_prefetch_fills_the_memo_so_reads_are_instant(monkeypatch):
    import contextlib
    import model_store as MS
    calls = []

    class Cur:
        def execute(self, q, args):
            calls.append(list(args))

        def fetchall(self):
            return [("a", '{"x": 1}')]

    class Con:
        def cursor(self):
            return Cur()
    monkeypatch.setattr(MS, "_pg", lambda: True)
    monkeypatch.setattr(MS, "available", lambda: True)
    monkeypatch.setattr(MS, "_conn", lambda db_path=None, read=False: contextlib.nullcontext((Con(), "%s")))
    monkeypatch.setattr(MS, "_SETTING_MEMO", {})
    assert MS.prefetch_settings(["a", "b"]) == 2 and len(calls) == 1
    assert MS.get_setting("a") == {"x": 1} and MS.get_setting("b", "dflt") == "dflt" and len(calls) == 1
