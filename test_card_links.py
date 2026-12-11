import card_links as CL


def test_mentioned_finds_players_with_a_line_in_order():
    rows = [{"player": "Jalen Brunson"}, {"player": "Joel Embiid"}, {"player": "Bam Adebayo"}, {"player": "Jalen Brunson"}]
    names, games = CL.mentioned("Joel Embiid looks good tonight; Jalen Brunson's assists too.", rows,
                                ["Knicks @ Celtics", None])
    assert names == ["Joel Embiid", "Jalen Brunson"] and games == ["Knicks @ Celtics"]
    assert CL.mentioned("nothing here", rows, [])[0] == []


def test_a_table_row_opens_its_card_once():
    from streamlit.testing.v1 import AppTest

    def app():
        import pandas as pd
        import streamlit as st
        import card_links as CL
        opened = st.session_state.setdefault("opened", [])
        CL.table(pd.DataFrame([{"Player": "A"}, {"Player": "B"}]), key="t", items=["a", "b"],
                 open_fn=lambda x: opened.append(x))
    at = AppTest.from_function(app, default_timeout=30)
    at.run()
    assert not at.exception and at.session_state["opened"] == []
    at.session_state["t__open"] = "b"                                     # Nov 29: the marker holds the row's item
    at.run()
    assert at.session_state["opened"] == ["b"]
    at.run()
    assert at.session_state["opened"] == ["b"]                             # not again on the next rerun


def test_game_row_matches_abbreviations(monkeypatch):
    import todays_best as TB
    w = {"game": "New York Jets @ Miami Dolphins", "_full": {"home": "Miami Dolphins", "away": "New York Jets"}}
    monkeypatch.setattr(TB, "winner_rows", lambda day, leagues=None, past=False: [w])
    assert CL.game_row({"game": "NYJ @ MIA", "date": "2026-11-29"}, "NFL") is w
    assert CL.game_row({"game": "New York Jets @ Miami Dolphins"}, "NFL") is w
    assert CL.game_row({"game": "BUF @ KC"}, "NFL") is None


SCAN = {"rows": [{"Player": "Cam Spencer", "Bet": "10+ Assists", "Market": "Assists", "Price": 650, "Honest chance": 0.17,
                  "Book says": 0.13, "tested": True, "game": "LAC @ MEM", "pick": "Cam Spencer 10+ Assists"},
                 {"Player": "Other Guy", "Bet": "40+ Points", "Market": "Points", "Price": 900, "Honest chance": 0.12,
                  "tested": False}]}


def test_scan_rows_keep_their_names_for_the_card():
    import long_shots_scan as LSS
    raw = LSS.sorted_rows(SCAN)
    assert raw[0]["Player"] == "Cam Spencer" and LSS.all_rows(SCAN)[0]["Pick"] == "Cam Spencer 10+ Assists"


def test_long_shot_marks_and_strip(monkeypatch):
    import today_visual as TV
    import long_shots_scan as LSS
    monkeypatch.setattr(TV, "_long_shots_cached", lambda sport, day: LSS.sorted_rows(SCAN))
    assert TV.ls_mark("NBA", "Cam Spencer") == "💎 " and TV.ls_mark("NBA", "Nobody") == ""
    assert [r["Bet"] for r in TV.long_shots_for("NBA", "cam spencer")] == ["10+ Assists"]
    from streamlit.testing.v1 import AppTest

    def app():
        import player_card as PC
        PC.long_shot_strip({"Player": "Cam Spencer"}, "NBA", rows=[{"Bet": "10+ Assists", "Price": 650,
                                                                   "Honest chance": 0.17, "Book says": 0.13,
                                                                   "tested": True}])
    at = AppTest.from_function(app, default_timeout=30)
    at.run()
    md = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "Long shots tonight" in md and "tested" in md and not at.exception
    # Nov 29: the long shots are tappable chips (pills) with the bet, price and honest chance
    assert any("10+ Assists +650 · honest 17%" in str(o) for o in at.button_group[0].options)


def test_tapping_a_long_shot_switches_his_prop():
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        import player_card as PC
        st.session_state.setdefault("_pc_props_ctx", {"cam spencer": {
            "key": "pv_mk_cam_spencer", "labels": {"Assists": "Assists · Over 5.5", "Points": "Points · Over 12.5"}}})
        PC.long_shot_strip({"Player": "Cam Spencer"}, "NBA", rows=[
            {"Bet": "10+ Assists", "Market": "Assists", "Price": 650, "Honest chance": 0.17, "tested": True}])
    at = AppTest.from_function(app, default_timeout=30)
    at.run()
    at.button_group[0].set_value(0).run()
    assert at.session_state["pv_mk_cam_spencer"] == "Assists · Over 5.5" and not at.exception


def test_coach_for_card_builds_the_item():
    import today_visual as TV
    seen = []
    g = lambda it: seen.append(it) or "B · 🟢 Small bet"            # noqa: E731
    c = {"kind": "Prop", "sport": "NBA", "player": "A", "market": "Points", "side": "Over", "line": 20.5,
         "price": "+115", "chance": 0.55, "pick": "A Points Over 20.5"}
    assert TV.coach_for_card(c, g) == "B · 🟢 Small bet" and seen[0]["price"] == 115.0
    assert TV.coach_for_card(dict(c, price="—"), g) == "" and TV.coach_for_card(c, None) == ""
    assert "Coach" in TV.pick_card_html(dict(c, _coach="B · 🟢 Small bet"))


def test_game_line_rows_become_coach_items():
    import college_lines as CLB
    import game_previews as GP
    it = CLB.coach_item({"League": "NBA", "Market": "Spread", "Pick": "Knicks -3.5", "Price": -110, "Chance": 0.56,
                         "Bet?": GP.BET_YES, "Use": "🎯", "_kick": "2026-11-29T23:00:00Z"})
    assert it["_rec"] and it["bet_market"] == "Spread" and it["best_tested"] and it["best_chance"] == 0.56
    import coach as CO
    chk = CO.ticket_check([it], "Singles", 1.0, 0.0, None, [], "2026-11-29")
    assert chk["grade"] and chk["legs"][0]["verdict"]


def test_a_tap_opens_the_row_that_was_on_screen_even_if_the_list_changed():
    import card_links as CL
    on_screen = ["Shamet", "Carter", "Gobert"]
    tap = {"selection": {"rows": [2], "columns": []}}
    # the page's new list (games started and dropped off) is never consulted: the tap is the row that was shown
    assert CL.resolve_tap(tap, on_screen) == "Gobert"
    assert CL.resolve_tap({"selection": {"rows": []}}, on_screen) is None
    assert CL.resolve_tap({"selection": {"rows": [5]}}, on_screen) is None


def test_a_card_from_best_prices_shows_the_rows_exact_bet():
    import time
    import player_card as PC
    src = {"at": time.time(), "player": "Charles Bassey", "market": "Rebounds", "side": "Under", "line": 7.5,
           "bet": "Under 7.5 Rebounds", "book": "Fanatics", "price": 120, "model": 0.497, "coach": "B · Lean pass"}
    card = {"Player": "Charles Bassey", "Market": "Rebounds", "Side": "Under", "Line": 7.5, "RealPrice": -125}
    note = PC.from_row_note(card, src)
    assert "Under 7.5 Rebounds at Fanatics +120" in note and "Coach B · Lean pass" in note
    assert "this line at your book's price (-125)" in note
    other = dict(card, Line=8.5, Side="Under")
    assert "his main line (Under 8.5 Rebounds)" in PC.from_row_note(other, src)
    assert PC.from_row_note(dict(card, Player="Someone Else"), src) == ""
    assert PC.from_row_note(card, dict(src, at=time.time() - 3600)) == ""
    assert PC.from_row_note(card, None) == ""


def test_list_picker_opens_a_listed_pick_once(monkeypatch):
    """Dec 11 (owner): a pick written as a text line (Today's lanes, a pick'em entry, the slip) opens its card."""
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        import card_links as CL
        opened = st.session_state.setdefault("opened", [])
        CL.list_picker([{"player": "Dylan Harper", "sport": "NBA", "game": "Spurs @ Celtics"},
                        {"player": "No Sport"}], key="lp",
                       open_fn=lambda row: opened.append((row.get("_card"), row.get("player") or row.get("game"))))
    at = AppTest.from_function(app, default_timeout=30)
    at.run()
    box = at.selectbox(key="lp")
    assert len(box.options) == 2                                        # his card, then the game's; no-sport row left out
    box.set_value(0).run()
    assert at.session_state["opened"] == [("player", "Dylan Harper")]
    at.run()
    assert at.session_state["opened"] == [("player", "Dylan Harper")]   # not again on the next rerun
