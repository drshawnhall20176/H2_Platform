"""Dec 4 (members' site 1.35 -> 2.2 GB in a day): the snapshot memo tops up instead of re-reading the day."""
import line_history as LH


def _row(i, player="A Guy", market="Points", t="2026-12-04T18:00:00"):
    return {"id": i, "captured_at": t, "commence_time": "2026-12-05T00:10:00Z", "game": "X @ Y", "player": player,
            "market": market, "side": "Over", "line": 20.5, "price": -110, "book": "draftkings"}


def test_an_expired_copy_reads_only_new_rows_and_keeps_old_ones(monkeypatch):
    calls = []
    store = [_row(1), _row(2, player="B Guy")]

    def fake(sport, since=None, after_id=None):
        calls.append(after_id)
        return [LH._compact(dict(r)) for r in store if after_id is None or r["id"] > after_id]
    monkeypatch.setattr(LH, "USING_POSTGRES", True)
    monkeypatch.setattr(LH, "_pg_index", fake)
    monkeypatch.setattr(LH, "_INDEX_MEMO", {})
    first = LH.sport_index("NBA", since="2026-12-04")
    assert calls == [None] and len(first[("A Guy", "Points")]) == 1 and "id" not in first[("A Guy", "Points")][0]
    old_a = first[("A Guy", "Points")]
    store.append(_row(3, t="2026-12-04T19:00:00"))
    LH._INDEX_MEMO[("NBA", "2026-12-04")] = (0, *LH._INDEX_MEMO[("NBA", "2026-12-04")][1:])     # expire it
    second = LH.sport_index("NBA", since="2026-12-04")
    assert calls == [None, 2]                                         # only rows after id 2 were read
    assert len(second[("A Guy", "Points")]) == 2 and len(old_a) == 1    # a copy a caller held never changes
    assert second[("B Guy", "Points")] is first[("B Guy", "Points")]    # untouched keys keep their rows


def test_repeated_names_share_one_copy():
    a = LH._compact({"player": "".join(["A ", "Guy"]), "captured_at": "2026-12-04T18:00:00"})
    b = LH._compact({"player": "".join(["A ", "Gu", "y"]), "captured_at": "2026-12-04T18:00:00"})
    assert a["player"] is b["player"]
