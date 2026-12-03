"""Nov 30: the shown-pick calibration stage."""
from datetime import date

import shown_cal as SC


def test_fit_and_apply_shrink():
    rows = [{"chance_pre": 0.57, "pickem": False, "win": w} for w in [1] * 17 + [0] * 21]   # said 57%, hit 44.7%
    t = SC.fit(rows)
    b = t["priced"][SC.band(0.57)]
    assert b[0] == 38 and abs(b[1] - 38 * 0.57) < 1e-9 and b[2] == 17
    got = SC.apply(0.57, False, table=t)
    assert abs(got - (0.57 + (17 - 38 * 0.57) / (38 + SC.SHRINK))) < 1e-9 and 0.50 < got < 0.57
    assert SC.apply(0.57, True, table=t) == 0.57               # pick'em has no record here: unchanged
    assert SC.apply(0.47, False, table=t) == 0.47 and SC.apply(None) is None


def test_ledger_rows_dedupe_and_pre():
    def rows_fn(kind, sp, ds):
        if ds != "2026-11-25":
            return []
        r = {"sport": "NBA", "player": "A", "market": "Points", "side": "Over", "result": "win", "earned": 0.55,
             "earned_pre": 0.58}
        if kind == "money" and sp == "NBA":
            return [r, {"sport": "NBA", "player": "B", "market": "Points", "side": "Under", "result": "push",
                        "earned": 0.6}]
        if kind == "strong":
            return [r, {"money_market": "Spread", "result": "win", "earned": 0.6}]
        return []
    got = SC.ledger_rows(date(2026, 11, 27), rows_fn=rows_fn)
    assert got == [{"chance_pre": 0.58, "pickem": False, "win": 1}]


def test_play_earned_uses_stage(monkeypatch):
    import props_money as PMS
    monkeypatch.setattr(PMS, "_play_earned", lambda sp, p, w=None: 0.60)
    monkeypatch.setattr(SC, "load", lambda get=None: {"priced": {SC.band(0.60): [100, 60.0, 50]}})
    assert abs(PMS.play_earned("NBA", {}) - (0.60 - 10 / 160)) < 1e-9
    assert PMS.play_earned("NBA", {}, shown=False) == 0.60


def test_low_chances_are_not_inflated():
    """Dec 1: Brent Burns to score, 12% raw, showed 24% -- the <45% band's flat shift doubled it."""
    t = {"priced": {SC.band(0.40): [100, 40.0, 52]}}             # shown picks near 40% hit 52%: +0.075 after shrink
    assert SC.apply(0.121, False, table=t) == 0.121              # far from what the band was fitted on: unchanged
    near = SC.apply(0.42, False, table=t)
    assert abs(near - (0.42 + SC.MAX_UP)) < 1e-9                  # near it: raised, capped at MAX_UP
    down = {"priced": {SC.band(0.57): [100, 57.0, 40]}}
    assert SC.apply(0.57, False, table=down) < 0.57 - SC.MAX_UP  # lowering stays uncapped
