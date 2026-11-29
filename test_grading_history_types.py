"""Nov 27: Retrospective crashed saving NFL plays -- string player ids into Postgres' INTEGER column."""
import grading_history as GH


def test_values_fit_their_columns():
    assert GH._typed("player_id", "00-0036355") is None          # an NFL gsis id
    assert GH._typed("player_id", "2544") == 2544 and GH._typed("player_id", 2544.0) == 2544
    assert GH._typed("line", "24.5") == 24.5 and GH._typed("line", float("nan")) is None
    assert GH._typed("actual_value", "—") is None and GH._typed("hit", True) == 1
    assert GH._typed("player", "Josh Allen") == "Josh Allen" and GH._typed("rank", None) is None


def test_postgres_insert_gets_clean_values(monkeypatch):
    got = {}

    class Cur:
        def execute(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Con:
        def cursor(self, **k):
            return Cur()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    from contextlib import contextmanager

    @contextmanager
    def conn():
        yield Con()
    import psycopg2.extras as PX
    monkeypatch.setattr(GH, "_pg_conn", conn)
    monkeypatch.setattr(PX, "execute_values", lambda cur, q, vals, page_size=0: got.setdefault("vals", vals))
    GH._pg_replace_day("2026-11-26", "NFL", [{"graded_at": "t", "slate_date": "2026-11-26", "sport": "NFL",
                                              "market": "Receptions", "player": "X", "player_id": "00-0036355",
                                              "line": 4.5, "hit": 1}])
    row = dict(zip(GH._FIELDS, got["vals"][0]))
    assert row["player_id"] is None and row["line"] == 4.5 and row["player"] == "X"


class _Cur:
    def __init__(self, log, cols, has_index):
        self.log, self.cols, self.has_index, self._last = log, cols, has_index, None

    def execute(self, q, params=None):
        self.log.append(q)
        self._last = q

    def fetchall(self):
        return [(c,) for c in self.cols]

    def fetchone(self):
        return (1,) if self.has_index else None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Con:
    def __init__(self, cols, has_index):
        self.log = []
        self.cols, self.has_index = cols, has_index

    def cursor(self):
        return _Cur(self.log, self.cols, self.has_index)

    def commit(self):
        pass


def test_schema_runs_once_and_never_alters_an_existing_column(monkeypatch):
    """Nov 29: ALTER TABLE on every connection queued behind long reads (calibration refresh timed out)."""
    import grading_history as GH
    monkeypatch.setitem(GH._PG_READY, "done", False)
    full = ["id", "graded_at", "slate_date", "sport", "market", "rank", "of_total", "game_margin", "team_margin"]
    con = _Con(full, has_index=True)
    GH._pg_ensure_schema(con)
    assert not any("ALTER" in q or "CREATE" in q for q in con.log)
    con2 = _Con(full, has_index=True)
    GH._pg_ensure_schema(con2)                                   # second call in the process: nothing at all
    assert con2.log == []


def test_schema_adds_only_whats_missing(monkeypatch):
    import grading_history as GH
    monkeypatch.setitem(GH._PG_READY, "done", False)
    con = _Con(["id", "sport", "market", "slate_date", "rank", "of_total", "game_margin"], has_index=False)
    GH._pg_ensure_schema(con)
    alters = [q for q in con.log if "ALTER" in q]
    assert alters == ["ALTER TABLE graded_plays ADD COLUMN IF NOT EXISTS team_margin REAL"]
    assert any("CREATE INDEX" in q for q in con.log)
