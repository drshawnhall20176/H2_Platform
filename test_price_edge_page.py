"""Nov 30 (owner: started games stayed on Best prices until a reload): the table drops started games on its own."""
from datetime import datetime, timedelta

import pytz


def _row(player, mins):
    k = (datetime.now(pytz.utc) + timedelta(minutes=mins)).isoformat()
    return {"player": player, "market": "Points", "market_key": "player_points", "side": "Over", "line": 20.5,
            "price": 120, "book": "fanduel", "fair": 0.5, "fair_price": 100, "ev": 0.1, "n_books": 5, "stale": False,
            "kickoff": k, "game": "A @ B", "key": player}


def test_best_prices_shows_only_games_not_started(monkeypatch):
    import best_bets_data as BBD
    import ev_board as EV
    import log_ui as LU
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: "k")
    monkeypatch.setattr(BBD, "fetch_generic_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "fetch_pickem_extra_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "merge_offers", lambda a, b: a)
    monkeypatch.setattr(BBD, "load_slate_reads", lambda *a, **k: {})
    monkeypatch.setattr(EV, "find", lambda *a, **k: [_row("Soon Guy", 30), _row("Gone Guy", -5)])
    monkeypatch.setattr(EV, "record_new", lambda *a, **k: None)
    monkeypatch.setattr(EV, "load", lambda *a, **k: [])
    monkeypatch.setattr(LU, "coach_grader", lambda day: None)
    at = AppTest.from_file("views/66_Price_Edge.py", default_timeout=60)
    at.session_state["sport"] = "NBA"
    at.session_state["cc_all"] = False                          # Dec 2: one sport (a fresh visit opens on All sports)
    at.run()
    assert not at.exception
    players = list(at.dataframe[0].value["Player"])
    assert players == ["Soon Guy"]


def test_market_tools_tabs_render_dec1(monkeypatch):
    import best_bets_data as BBD
    import ev_board as EV
    import log_ui as LU
    from streamlit.testing.v1 import AppTest
    k = (datetime.now(pytz.utc) + timedelta(minutes=60)).isoformat()
    offers = [{"player": "Arb Guy", "market": "player_points", "point": 10.5, "commence_time": k, "event_id": "e",
               "home_team": "B", "away_team": "A", "over": {"draftkings": 110, "betmgm": -120},
               "under": {"draftkings": -130, "betmgm": 105}}]
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: "k")
    monkeypatch.setattr(BBD, "fetch_generic_offers", lambda *a, **k: offers)
    monkeypatch.setattr(BBD, "fetch_pickem_extra_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "merge_offers", lambda a, b: a)
    monkeypatch.setattr(BBD, "load_slate_reads", lambda *a, **k: {})
    monkeypatch.setattr(EV, "find", lambda *a, **k: [_row("Soon Guy", 30)])
    monkeypatch.setattr(EV, "record_new", lambda *a, **k: None)
    monkeypatch.setattr(EV, "load", lambda *a, **k: [])
    monkeypatch.setattr(LU, "coach_grader", lambda day: None)
    at = AppTest.from_file("views/66_Price_Edge.py", default_timeout=60)
    at.session_state["sport"] = "NBA"
    at.session_state["cc_all"] = False                          # Dec 2: one sport (a fresh visit opens on All sports)
    at.run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["🧠 Sharp vs retail", "🔀 Arbs & middles"]
    assert any("Arb Guy" in list(d.value.get("Player", [])) for d in at.dataframe)


def test_all_sports_view_lists_every_sport(monkeypatch):
    """Dec 2 (owner: "when I try to look at all sports I am not allowed")."""
    import best_bets_data as BBD
    import ev_board as EV
    import sports
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: "k")
    monkeypatch.setattr(BBD, "fetch_generic_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "fetch_pickem_extra_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "merge_offers", lambda a, b: a)
    monkeypatch.setattr(sports, "in_season", lambda k, day=None: k in ("NBA", "NCAAMB"))
    monkeypatch.setattr(EV, "find", lambda offs, sk, *a, **k: [_row(f"{sk} Guy", 30), _row(f"{sk} Gone", -5)])
    at = AppTest.from_file("views/66_Price_Edge.py", default_timeout=60)
    at.session_state["cc_all"] = True
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    flat = at.dataframe[0].value.reset_index()                  # (a card-linked table may index its columns)
    assert set(flat["Player"]) == {"NBA Guy", "NCAAMB Guy"}, list(flat.columns)


def _setup(monkeypatch):
    import best_bets_data as BBD
    import ev_board as EV
    import log_ui as LU
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: "k")
    monkeypatch.setattr(BBD, "fetch_generic_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "fetch_pickem_extra_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "merge_offers", lambda a, b: a)
    monkeypatch.setattr(BBD, "load_slate_reads", lambda *a, **k: {})
    monkeypatch.setattr(EV, "find", lambda *a, **k: [_row("Soon Guy", 30), _row("Gone Guy", -5)])
    monkeypatch.setattr(EV, "record_new", lambda *a, **k: None)
    monkeypatch.setattr(EV, "load", lambda *a, **k: [])
    monkeypatch.setattr(LU, "coach_grader", lambda day: None)


def test_owner_can_log_a_best_price_row_dec7(monkeypatch):
    """Dec 7 (owner: "I can open the player card but not log the bet"): owner build gets a log box; public does not."""
    import components as C
    from streamlit.testing.v1 import AppTest
    _setup(monkeypatch)
    for owner in (True, False):
        monkeypatch.setattr(C, "is_owner", lambda o=owner: o)
        at = AppTest.from_file("views/66_Price_Edge.py", default_timeout=60)
        at.session_state["sport"] = "NBA"
        at.session_state["cc_all"] = False
        at.run()
        assert not at.exception
        boxes = [m for m in at.multiselect if m.key == "pe_log_pick"]
        if owner:
            assert boxes and [o for o in boxes[0].options if "Soon Guy" in o] and \
                not [o for o in boxes[0].options if "Gone Guy" in o]
        else:
            assert not boxes


def test_column_order_follows_the_league_rename_dec7():
    import pandas as pd
    import table_style as TS
    df, _ = TS.league_first(pd.DataFrame([{"Sport": "NHL", "Player": "A", "Bet": "Over 0.5"}]), None)
    assert list(df.columns)[0] == "League"
    assert TS.order_for(df, ["Sport", "Player", "Bet"]) == ["League", "Player", "Bet"]
    assert TS.order_for(df, ["Player", "Bet"]) == ["League", "Player", "Bet"]
    plain = pd.DataFrame([{"Player": "A", "Bet": "B"}])
    assert TS.order_for(plain, ["Bet", "Player"]) == ["Player", "Bet"]     # Dec 8: the player leads the bet


def test_table_wrapper_reads_the_reloaded_module_dec8(monkeypatch):
    """Dec 8: the installed wrapper calls table_style._table_call by name, so a reload's new styling applies."""
    import table_style as TS
    seen = []
    monkeypatch.setattr(TS, "_table_call", lambda orig, name, self, data, args, kw: seen.append(name) or "ok")
    import streamlit as st
    from streamlit.delta_generator import DeltaGenerator as DG
    for n in ("dataframe", "data_editor"):                      # put Streamlit back afterwards: other tests must
        monkeypatch.setattr(DG, n, getattr(DG, n))              # see plain tables
        monkeypatch.setattr(st, n, getattr(st, n))
    TS.install()
    assert getattr(DG.dataframe, "_h2_centered", False)
    assert DG.data_editor(None, None) == "ok" and seen == ["data_editor"]
