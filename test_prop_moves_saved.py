from datetime import datetime, timedelta, timezone

import prop_moves as PMV

NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)


def _rows(book, a, b, start):
    t0, t1 = (NOW - timedelta(hours=3)).isoformat(), (NOW - timedelta(hours=1)).isoformat()
    return [{"side": "Over", "line": a, "book": book, "captured_at": t0, "commence_time": start, "game": "A @ B"},
            {"side": "Over", "line": b, "book": book, "captured_at": t1, "commence_time": start, "game": "A @ B"}]


def test_moves_need_the_start_time_and_carry_it():
    later = (NOW + timedelta(hours=2)).isoformat()
    idx = {("Jalen Brunson", "player_points"): _rows("dk", 24.5, 26.5, later) + _rows("fd", 24.5, 26.5, later)}
    m = PMV.moves(idx, NOW)
    assert m and m[0]["start"] and m[0]["delta"] == 2.0


def test_saved_list_drops_started_games_and_stale_saves():
    store = {}
    later, soon = (NOW + timedelta(hours=2)).isoformat(), (NOW + timedelta(minutes=30)).isoformat()
    idx = {("A", "player_points"): _rows("dk", 10.5, 12.5, later) + _rows("fd", 10.5, 12.5, later),
           ("B", "player_points"): _rows("dk", 10.5, 12.5, soon) + _rows("fd", 10.5, 12.5, soon)}
    assert PMV.save_today("2026-11-30", put=store.__setitem__, index_for=lambda sp, d: idx if sp == "NBA" else {},
                          now=NOW) == 2
    got = PMV.saved("2026-11-30", ["NBA"], get=store.get, now=NOW + timedelta(minutes=45))
    assert [m["player"] for m in got] == ["A"]                              # B's game started
    assert PMV.saved("2026-11-30", ["NBA"], get=store.get, now=NOW + timedelta(hours=3)) is None   # too old
