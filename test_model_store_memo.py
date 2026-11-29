"""Nov 29: settings are kept 30 s per process; a save here replaces it at once."""
import model_store as MS


class _Cur:
    def __init__(self, db):
        self.db, self.row = db, None

    def execute(self, q, params):
        self.db["reads"] += 1
        self.row = (self.db["value"],) if self.db["value"] is not None else None

    def fetchone(self):
        return self.row


class _Con:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return _Cur(self.db)


def test_a_setting_is_read_once_per_ttl_and_never_shared_mutably(monkeypatch):
    import contextlib
    db = {"value": '{"a": [1]}', "reads": 0}

    @contextlib.contextmanager
    def conn(db_path=None):
        yield _Con(db), "%s"
    monkeypatch.setattr(MS, "_conn", conn)
    monkeypatch.setattr(MS, "available", lambda: True)
    monkeypatch.setattr(MS, "_pg", lambda: True)
    MS._SETTING_MEMO.clear()
    v1 = MS.get_setting("k")
    v1["a"].append(2)                                           # a caller changes its copy
    assert MS.get_setting("k") == {"a": [1]} and db["reads"] == 1
    MS._SETTING_MEMO["k"] = (0.0, MS._SETTING_MEMO["k"][1])     # expired
    MS.get_setting("k")
    assert db["reads"] == 2
    MS.save_setting("k", {"b": 1})                              # a save here clears it (test run: not written)
    assert "k" not in MS._SETTING_MEMO
