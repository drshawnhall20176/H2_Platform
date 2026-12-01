"""Nov 30: the three lanes."""
from datetime import date

import lanes as LA


def _r(**kw):
    return dict({"kind": "Prop", "pick": "A Under 14.5 Points", "price": -130, "earned": 0.62, "game": "X @ Y",
                 "line": 14.5, "side": "Under", "values": [12, 13, 16, 11, 10]}, **kw)


def test_core_rule():
    assert LA.core_ok(_r())                                     # needs 56.5% + 3 = 59.5%
    assert not LA.core_ok(_r(earned=0.58))
    assert not LA.core_ok(_r(price=110)) and not LA.core_ok(_r(price=-250))
    assert not LA.core_ok(_r(pickem_only=True)) and not LA.core_ok(_r(kind="Line"))
    assert not LA.core_ok(_r(values=[16, 17, 15, 18, 20]))       # all five went Over
    assert LA.core_ok(_r(values=[16, 17, 15, 18, 20]), check_trend=False)


def test_core_picks_one_per_game_and_started():
    rows = [_r(pick="A", earned=0.65), _r(pick="B", earned=0.70), _r(pick="C", game="Z @ W", earned=0.61),
            _r(pick="D", game="Q @ R", earned=0.66)]
    got = [r["pick"] for r in LA.core_picks(rows, started=lambda r: r["pick"] == "D")]
    assert got == ["B", "C"]


def test_record_status_and_ledger():
    def rows_fn(kind, sp, ds):
        if ds != "2026-11-25" or kind not in ("money", "strong"):
            return []
        if kind == "money" and sp != "NBA":
            return []
        return [{"sport": "NBA", "player": "A", "market": "Points", "side": "Under", "result": "win", "price": -130,
                 "earned": 0.62},
                {"sport": "NBA", "player": "B", "market": "Points", "side": "Over", "result": "loss", "price": 150,
                 "earned": 0.5}]
    led = LA.ledger_picks(date(2026, 11, 27), rows_fn=rows_fn)
    assert len(led) == 2
    rec = LA.core_record(led)
    assert rec["n"] == 1 and rec["w"] == 1 and abs(rec["units"] - 100 / 130) < 1e-9
    assert LA.status(rec) == "🧪 Building a record"
    assert LA.status({"n": 120, "roi": 0.03}) == "✅ Winning record"
    assert LA.status({"n": 60, "roi": -0.1}) == "⛔ Losing record"
    assert LA.record_text({"n": 0}) == "no graded picks yet"


def test_record_counts_the_close_nov30():
    rec = LA.record([{"result": "win", "price": -110, "clv_mark": "beat"}, {"result": "loss", "price": -110,
                                                                             "clv_mark": "lost"},
                     {"result": "loss", "price": -110, "clv_mark": "beat"}])
    assert rec["beat"] == 2 and rec["lost"] == 1
    assert LA.record_text(rec).endswith("beat the close 2 of 3")
