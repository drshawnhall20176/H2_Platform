import json

import refs as RF
import trends as TR


def _summary(offs, scores, fouls, done=True):
    return {"gameInfo": {"officials": [{"fullName": n, "position": {"name": "Referee"}} for n in offs]},
            "header": {"competitions": [{"status": {"type": {"completed": done}},
                                         "competitors": [{"score": str(s)} for s in scores]}]},
            "boxscore": {"teams": [{"statistics": [{"name": "fouls", "displayValue": str(f)}]} for f in fouls]}}


def test_game_row_and_table():
    rows = [RF.game_row("NBA", _summary(["A", "B", "C"], [110, 120], [20, 22]), 1, "2026-11-20"),
            RF.game_row("NBA", _summary(["A", "D", "E"], [100, 104], [18, 18]), 2, "2026-11-21"),
            RF.game_row("NBA", _summary(["F", "D", "E"], [96, 100], [17, 19]), 3, "2026-11-22")]
    assert rows[0]["total"] == 230 and rows[0]["stat"] == 42
    tab = RF.table(rows)
    assert tab["league"]["n"] == 3 and abs(tab["officials"]["A"]["d_total"] - (217 - 210)) < 0.11
    assert RF.game_row("NBA", _summary(["A"], [1, 2], [1, 1], done=False), 4, "x") is None


def test_lean_needs_enough_games():
    tab = {"officials": {"A": {"n": 6, "d_total": 4.0, "d_stat": 2.0}, "B": {"n": 2, "d_total": -9.0, "d_stat": 1.0}}}
    ln = RF.lean(tab, ["A", "B"])
    assert ln["d_total"] == 4.0 and ln["rows"][1].get("d_total") is None


def test_update_reads_only_new_games():
    store, put = {"NBA|2026-11-20|1": json.dumps({"id": "1", "officials": ["A"], "total": 200, "stat": 40})}, {}
    calls = []

    def fetch(url, params=None):
        calls.append(url)
        if url.endswith("scoreboard"):
            if params["dates"] != "20261120":
                return {}
            return {"events": [{"id": "1", "competitions": [{"status": {"type": {"completed": True}}}]},
                               {"id": "2", "competitions": [{"status": {"type": {"completed": True}}}]}]}
        return _summary(["B"], [100, 101], [20, 20])
    import datetime as dt
    old_start = RF.CONFIG["NBA"]["start"]
    RF.CONFIG["NBA"]["start"] = "2026-11-20"
    try:
        r = RF.update("NBA", today=dt.date(2026, 11, 22), fetch=fetch, blobs_since=lambda s: dict(store),
                      add=lambda items: store.update(items), put=lambda k, v: put.update({k: v}))
    finally:
        RF.CONFIG["NBA"]["start"] = old_start
    assert r == {"new": 1, "games": 2} and sum(1 for u in calls if u.endswith("summary")) == 1
    assert set(put["refs:NBA"]["officials"]) == {"A", "B"}


def test_trends_compact_filter_summary():
    rows = [{"player": "X", "market": "Points", "side": "Over", "line": 20.5, "chance": 0.62, "use_tag": "🎯 Single only",
             "price": 120, "result": "hit", "cushion": 0.1, "team": "a", "opp": "b"},
            {"player": "Y", "market": "Points", "side": "Under", "line": 10.5, "chance": 0.55, "use_tag": None,
             "price": None, "result": "miss"},
            {"player": "Z", "market": "Assists", "side": "Over", "line": 5.5, "chance": 0.5, "result": "push"}]
    c = TR.compact(rows)
    assert len(c) == 2
    store = {}
    TR.save_days("NBA", {"2026-11-28": rows}, save=lambda it: store.update(it))
    got = TR.load("NBA", "2026-11-01", get=lambda s: store)
    assert len(got) == 2 and got[0]["d"] == "2026-11-28"
    s = TR.summary(TR.filt(got, side="Over"))
    assert s["n"] == 1 and s["hit"] == 1 and abs(s["roi"] - 1.2) < 1e-9
    assert abs(TR.summary(got)["roi"] - 0.1) < 1e-9
    assert TR.chance_band(0.62) == "60–65%"
