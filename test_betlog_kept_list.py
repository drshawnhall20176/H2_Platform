"""Nov 30: the Postgres bet list is read once per BETS_TTL and every write empties the kept copy."""
import betlog as B


def test_kept_and_cleared_by_writes(monkeypatch):
    calls = []
    monkeypatch.setattr(B, "USING_POSTGRES", True)
    monkeypatch.setattr(B, "_pg_list_retry", lambda: (calls.append(1), [{"id": 1, "sport": "NBA", "result": None}])[1])
    monkeypatch.setattr(B, "_pg_update", lambda i, f: None)
    monkeypatch.setattr(B, "_pg_delete", lambda i: None)
    monkeypatch.setattr(B, "_pg_add_bet", lambda f: 2)
    B._BETS_MEMO.clear()
    a = B.list_bets(sport="NBA")
    B.list_bets()
    assert len(calls) == 1
    a[0]["result"] = "W"                                        # callers get their own copies
    assert B.list_bets()[0]["result"] is None
    B.update_bet(1, result="W")
    B.list_bets()
    assert len(calls) == 2
    B.delete_bet(1)
    B.list_bets()
    assert len(calls) == 3
    B.add_bet(description="x")
    B.list_bets()
    assert len(calls) == 4
