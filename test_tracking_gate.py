"""Dec 12 (owner: "yes" to NHL tracking-only): a paused league is tracked, graded, and off the Official record until it
earns its way back (tracking_gate.py)."""
from datetime import datetime, timezone

import pytest

import official as OF
import pick_ledger as PL
import tracking_gate as TG

NOW = datetime(2026, 12, 12, 17, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(monkeypatch):
    data = {}
    monkeypatch.setattr(PL, "_get", lambda key, g=None: data.get(key, {}))
    monkeypatch.setattr(PL, "_save", lambda key, v, s=None: data.__setitem__(key, v))
    monkeypatch.setattr(TG, "_today", lambda: "2026-12-12")
    TG._cache.clear()
    yield data
    TG._cache.clear()


def _pick(sport, player, kick="2026-12-13T00:00:00Z"):
    return {"sport": sport, "player": player, "market": "Points", "side": "Over", "line": 0.5, "price": -120,
            "game": "A @ B", "kickoff": kick}


def test_paused_league_goes_to_the_tracking_ledger_not_the_record(store):
    n = OF.capture("2026-12-12", core=[_pick("NHL", "Skater"), _pick("NBA", "Guard")], now=NOW)
    assert n == 2
    assert [r["player"] for r in PL.rows(OF.KIND, "NBA", "2026-12-12")] == ["Guard"]
    assert PL.rows(OF.KIND, "NHL", "2026-12-12") == []                       # off the Official record
    tracked = PL.rows(TG.TRACK_KIND, "NHL", "2026-12-12")
    assert [r["player"] for r in tracked] == ["Skater"] and tracked[0]["kind"] == TG.TRACK_KIND
    assert [r["player"] for r in OF.rows_between("2026-12-12", "2026-12-12")] == ["Guard"]   # Discord picks read this


def test_it_comes_back_only_after_enough_graded_picks_at_break_even(store):
    assert TG.is_tracking("NHL") and not TG.is_tracking("NBA")

    def seed(wins, losses, price=100):
        rs = {f"p{i}": dict(_pick("NHL", f"P{i}"), price=price, result="win" if i < wins else "loss",
                            stake=1.0) for i in range(wins + losses)}
        store[PL.KEY.format(kind=TG.TRACK_KIND, sport="NHL", day="2026-12-12")] = {"rows": rs}
        TG._cache.clear()

    seed(20, 9)                                                  # winning, but only 29 graded
    assert TG.is_tracking("NHL")
    seed(14, 16)                                                 # 30 graded, losing
    assert TG.is_tracking("NHL")
    st = TG.status("NHL")
    assert st["graded"] == 30 and not st["back"]
    seed(15, 15)                                                 # 30 graded at even money: break-even
    assert not TG.is_tracking("NHL") and TG.status("NHL")["back"]


def test_no_stake_on_today_for_a_paused_league(store):
    import lanes as LA
    rec = {"w": 10, "l": 5, "units": 3.0}
    assert LA.stake_for("core", rec, 1.0, "NHL") is None
    assert LA.stake_for("core", rec, 1.0) == LA.stake_for("core", rec, 1.0, "NBA")


def test_tracked_picks_are_graded_nightly():
    import inspect
    assert "official_track" in inspect.signature(PL.grade_day).parameters["kinds"].default
