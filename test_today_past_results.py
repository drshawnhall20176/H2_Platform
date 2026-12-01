"""Nov 30 (pro-desk decision 4): a past day's Today cards show how they did."""
import today_visual as TV


def test_past_results_props_and_lines():
    rows = [{"kind": "Prop", "sport": "NBA", "pick": "A Over 20.5 Points", "player": "A", "market": "Points",
             "side": "Over", "line": 20.5, "game": "X @ Y"},
            {"kind": "Prop", "sport": "NBA", "pick": "B Under 7.5 Rebounds", "player": "B", "market": "Rebounds",
             "side": "Under", "line": 7.5, "game": "X @ Y"}]
    cards = [{"kind": "Prop", "sport": "NBA", "pick": "A Over 20.5 Points"},
             {"kind": "Prop", "sport": "NBA", "pick": "B Under 7.5 Rebounds"},
             {"kind": "Line", "sport": "NBA", "pick": "Y -4.5"},
             {"kind": "Line", "sport": "NBA", "pick": "Z +3"}]
    graded = lambda day, legs: {legs[0]: {"hit": True, "actual": 27.0}}     # noqa: E731 -- B not final yet
    got = TV.past_results("NBA", "2026-11-29", cards, rows, graded=graded, ledger={"Y -4.5": "loss"})
    assert got == ["✅ Won (27)", None, "❌ Lost", None]


def test_card_html_shows_result():
    html = TV.pick_card_html({"pick": "A Over 20.5 Points", "chance": 0.6, "_result": "✅ Won (27)",
                              "record": "10-5"})
    assert "✅ Won (27)" in html and "10-5" not in html
    assert "10-5" in TV.pick_card_html({"pick": "A", "chance": 0.6, "record": "10-5"})


def test_past_results_carry_the_close_nov30():
    cards = [{"kind": "Line", "sport": "NBA", "pick": "Y -4.5"}, {"kind": "Line", "sport": "NBA", "pick": "Z +3"}]
    led = {"Y -4.5": {"result": "win", "clv_mark": "beat", "clv_pct": 3.12},
           "Z +3": {"result": "loss", "clv_mark": "lost", "clv_pct": -1.5}}
    got = TV.past_results("NBA", "2026-11-29", cards, [], graded=lambda d, l: {}, ledger=led)
    assert got == ["✅ Won · beat the close (+3.1%)", "❌ Lost · lost to the close (-1.5%)"]
    assert TV.clv_text("same") == " · matched the close" and TV.clv_text(None) == ""
