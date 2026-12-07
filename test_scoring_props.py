"""Dec 6 (owner: members asked for TDs, double-doubles and triple-doubles on the player cards)."""
import retro
import slate_props as SP
import today_visual as TV


def _td_row(p=0.35, price=180, side="Under"):
    return {"market_key": "player_anytime_td", "market": "Anytime TD", "line": 0.5, "line_src": "fixed",
            "over_price": price, "under_price": None, "side": side, "pid": "1", "player": "X", "game": "A @ B",
            "p_final": p, "p_model": p, "p_market": 0.36, "lean": None, "book": {}, "out": False,
            "projection": 0.4, "values": [1, 0]}


def test_anytime_td_reads_reach_the_board_as_reference_rows():
    p = SP.play_from_row(_td_row(), None, "NFL")             # before Dec 6 every one returned None ("fixed" line)
    assert p is not None and p["Market"] == "Anytime TD" and p["RealPrice"] == 180
    assert p["Use"] == "⚪ No edge"                          # information, not a pick
    hi = SP.play_from_row(_td_row(p=0.62, side="Over"), None, "NFL")
    assert hi["Use"] == "⚪ No edge" and abs(hi["ModelProb"] - 0.62) < 1e-9     # even a likely scorer


def test_td_without_price_still_dropped():
    assert SP.play_from_row(dict(_td_row(), over_price=None), None, "NFL") is None


def test_grader_double_and_triple_double():
    box = {"pts": 22, "reb": 11, "ast": 9, "stl": 1, "blk": 0}
    assert retro.grade_play("Double-Double", "Over", 0.5, box) is True
    assert retro.grade_play("Triple-Double", "Over", 0.5, box) is False
    assert retro.settle_bet_result("Triple-Double", "Over", 0.5, dict(box, ast=10)) == "win"
    assert retro.settle_bet_result("Double-Double", "Over", 0.5, {}) == "void"
    assert retro.grade_play("Rush Attempts", "Over", 19.5, {"carries": 21}) is True        # already graded
    assert retro.grade_play("Kicking Points", "Under", 6, {"kick_pts": 5}) is True


def test_card_milestones_basketball():
    rows = [{"market": "Points", "values": [24, 8, 30, 12]}, {"market": "Rebounds", "values": [11, 4, 12, 10]},
            {"market": "Assists", "values": [10, 2, 3, 4]}]
    m = TV.milestones(rows, "NBA")
    assert m == ["Double-double in 3 of his last 4", "triple-double in 1"]
    assert "his history, not a pick" in TV.milestone_line(rows, "NBA")


def test_card_milestones_football_and_hockey():
    assert TV.milestones([{"market": "Anytime TD", "values": [1, 0, 2, 0, 1]}], "NFL") == [
        "A touchdown in 3 of his last 5", "2+ in 1"]
    assert TV.milestones([{"market": "Goals", "values": [0, 1, 0]}], "NHL") == ["A goal in 1 of his last 3"]
    assert TV.milestones([{"market": "Points", "values": [20]}], "NBA") == []


def test_td_card_header_shows_chance_not_yes():
    import player_card as PC
    html = PC.td_tonight({"Market": "Anytime TD", "ModelProb": 0.35}, 180)
    assert "35% to score" in html and "the price says 36%" in html and "not a pick" in html
    assert ">Yes" not in html
