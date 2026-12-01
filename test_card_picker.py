"""Dec 1 (owner: "the pocket plays does not allow for opening game or player cards. this should be a standard function
in the tables across the site")."""


def test_card_entries_players_then_games_once_each():
    import card_links as CL
    rows = [{"sport": "NBA", "player": "A", "game": "X @ Y", "time": "9:00 PM"},
            {"sport": "NBA", "Player": "A", "game": "X @ Y", "time": "9:00 PM"},
            {"sport": "NHL", "player": "B", "game": "P @ Q", "time": "7:00 PM"}]
    e = CL.card_entries(rows)
    assert [x["_card"] for x in e] == ["player", "player", "game", "game"]
    assert e[2]["game"] == "P @ Q"                                   # games by start time
    assert e[0]["_label"].startswith("👤 A")


def test_open_any_routes(monkeypatch):
    import card_links as CL
    got = []
    monkeypatch.setattr(CL, "open_game", lambda sport_of=None: (lambda r: got.append(("game", r["game"]))))
    monkeypatch.setattr(CL, "open_player_named", lambda sp: (lambda r: got.append(("player", sp))))
    CL.open_any({"_card": "game", "game": "X @ Y", "sport": "NBA"})
    CL.open_any({"_card": "player", "player": "A", "sport": "NHL"})
    assert got == [("game", "X @ Y"), ("player", "NHL")]


def test_card_picker_opens_once_and_clears():
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        import card_links as CL
        st.session_state.setdefault("opened", [])
        CL.card_picker([{"n": 1}, {"n": 2}], key="cp", open_fn=lambda it: st.session_state["opened"].append(it["n"]),
                       fmt=lambda it: f"item {it['n']}")
        st.button("other")

    at = AppTest.from_function(app).run()
    at.selectbox(key="cp").select(1).run()
    assert at.session_state["opened"] == [2] and at.session_state["cp"] is None
    at.button[0].click().run()                                       # a later click elsewhere: no reopen
    assert at.session_state["opened"] == [2]


def test_pocket_and_finder_pages_open_cards():
    p = open("views/68_Pocket_Plays.py").read()
    f = open("views/80_Long_Shot_Finder.py").read()
    assert 'key="pocket_watch_tbl"' in p and 'key="pocket_cards"' in p
    assert 'key=f"lsf_legs_{k}"' in f and 'key="lsf_cards"' in f and '"🃏 Game card"' in f


def test_auto_table_player_game_and_plain(monkeypatch):
    import pandas as pd
    from streamlit.testing.v1 import AppTest

    def app():
        import pandas as pd
        import streamlit as st
        import card_links as CL
        st.session_state.setdefault("opened", [])
        CL.open_player_named = lambda sp: (lambda r: st.session_state["opened"].append(("player", sp, r["Player"])))
        CL.open_game = lambda sport_of=None: (lambda r: st.session_state["opened"].append(("game", sport_of(r),
                                                                                               r["Game"])))
        CL.auto_table(pd.DataFrame([{"Player": "A", "Market": "Points"}, {"Player": "B", "Market": "Rebounds"}]),
                      sport="NBA", hide_index=True)
        CL.auto_table(pd.DataFrame([{"Game": "X @ Y", "Sport": "NHL"}]), sport="NBA")
        CL.auto_table(pd.DataFrame([{"Position": "PG", "Allowed": 22.1}]), sport="NBA")

    at = AppTest.from_function(app).run()
    assert not at.exception
    assert len(at.dataframe) == 3
    import card_links as CL
    assert CL.auto_table.__defaults__[0] is None                    # key is optional: named from the table


def test_sweep_pages_use_auto_table():
    import glob
    pages = [p for p in glob.glob("views/*.py") if "_CL.auto_table(" in open(p).read()]
    assert len(pages) >= 19


def test_auto_table_keeps_little_and_stays_bounded():
    from streamlit.testing.v1 import AppTest

    def app():
        import pandas as pd
        import streamlit as st
        import card_links as CL
        n = st.session_state.get("n", 0)
        st.session_state["n"] = n + 1
        for k in range(40):                                     # 40 tables, refreshed data each run
            CL.auto_table(pd.DataFrame([{"Player": f"P{k}-{n}", "Market": "Points", "Big": "x" * 500}]), sport="NBA")

    at = AppTest.from_function(app).run()
    at.run()
    shown = at.session_state["_at_shown"]
    import card_links as CL
    assert len(shown) <= CL._SHOWN_MAX
    one = next(iter(shown.values()))[0]
    assert "Big" not in one and one["Market"] == "Points"
