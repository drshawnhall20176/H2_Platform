"""Dec 8: the alt-line record (every rung shown, graded next morning) and day lists that survive tip-off."""
from datetime import date

import alt_hits as AH
import todays_best as TB


def _rung(p, m, need, price, rate, be):
    return {"player": p, "market": m, "need": need, "price": price, "rate": rate, "break_even": be}


def test_grade_rungs_hits_at_or_over_the_rung():
    rs = [_rung("A", "Points", 20, 150, 0.6, 0.4), _rung("B", "Points", 10, -200, 0.9, 0.667),
          _rung("C", "Points", 5, 100, 0.5, 0.5)]
    act = {("A", "Points"): 20.0, ("B", "Points"): 9.0}
    g = AH.grade_rungs(rs, lambda p, m: act.get((p, m)))
    assert [r[0] for r in g] == ["A", "B"] and [r[6] for r in g] == [True, False]


def test_tally_flat_dollar_at_each_price():
    g = [["A", "Points", 20, 150, 0.6, 0.4, True], ["B", "Points", 10, -200, 0.9, 0.667, False]]
    t = AH.tally(g)
    assert t["w"] == 1 and t["l"] == 1 and abs(t["units"] - 0.5) < 1e-9
    assert AH.tally(g, where=lambda r: r[4] - r[5] >= AH.EDGE)["w"] == 1


def test_record_reads_since_start_and_splits_yesterday():
    store = {AH.REC_KEY.format(sport="NBA", day="2026-12-08"): {"rows": [["A", "P", 1, 100, .5, .5, True]]},
             AH.REC_KEY.format(sport="NBA", day="2026-12-09"): {"rows": [["B", "P", 1, 100, .5, .5, False]]}}
    rec = AH.record(["NBA"], date(2026, 12, 10), get=lambda k: store.get(k))
    assert len(rec["total"]) == 2 and [r[0] for r in rec["yday"]] == ["B"]


def test_a_rebuild_after_tipoff_keeps_started_games_rows():
    old = [{"game": "X @ Y", "player": "A"}, {"game": "Z @ W", "player": "B"}]
    new = [{"game": "Z @ W", "player": "B2"}]
    kept = TB.keep_started(new, old, on_board={"Z @ W"})
    assert {r["player"] for r in kept} == {"B2", "A"}
    assert TB.keep_started([], old, on_board=set()) == old     # every game started: the day's list survives


def test_one_leading_order_site_wide_dec8():
    import pandas as pd
    import table_style as TS
    df = pd.DataFrame([{"Player": "A", "Bet": "Over", "Time": "7:00 PM", "Game": "X @ Y", "Team": "X", "Result": "W"}])
    assert TS.lead_cols(list(df.columns), df)[:5] == ["Result", "Time", "Game", "Team", "Player"]
    with_l = TS.add_league(df, "NBA")
    assert TS.lead_cols(list(with_l.columns), with_l)[:3] == ["Result", "League", "Time"]
    assert "League" not in TS.add_league(df, "ALL").columns                   # all sports: unknown league, left alone
    assert "League" not in TS.add_league(pd.DataFrame([{"Market": "Points", "W-L": "3-2"}]), "NBA").columns
    grid = pd.DataFrame([{"Pick": "x", "✓": False, "Game": "g"}])
    assert TS.lead_cols(list(grid.columns), grid)[0] == "✓"                  # a tick box stays first


def test_top_sport_bar_covers_sport_pages_but_not_pages_with_their_own_dec8():
    import streamlit_app as SA
    import sport_scope as SC
    for p in SA.OWN_BAR:
        assert p in ("", "today", "best_bets", "pickem_board", "live_games")
    assert "league_schedules" not in SA.OWN_BAR and "league_schedules" in SC.MULTI_PAGES
    assert SC.is_one_sport("nba_game_lab") and SC.is_one_sport("players")
    assert SA.sport_pill_label("NCAAMB").endswith(" NCAAMB")              # Dec 8: Today's pill names everywhere
    assert SA.sport_pill_label("INTL").endswith(" INTL · beta")


def test_many_league_pages_name_the_league_dec8(monkeypatch):
    import pandas as pd
    import streamlit as st
    import table_style as TS
    st.session_state[TS.TABLE_LEAGUE] = "Premier League"
    try:
        df = TS.add_league(pd.DataFrame([{"Kickoff (ET)": "3:00 PM", "Match": "A vs B"}]))
        assert list(df.columns)[0] == "League" and df["League"].iloc[0] == "Premier League"
        assert TS.lead_cols(list(df.columns), df)[:3] == ["League", "Kickoff (ET)", "Match"]
    finally:
        st.session_state.pop(TS.TABLE_LEAGUE, None)


def test_graded_counts_stay_put_and_sport_leads_like_league_dec8():
    import pandas as pd
    import table_style as TS
    summ = pd.DataFrame([{"Angle": "x", "Graded": 10, "Hit rate": 0.5}])
    assert TS.lead_cols(list(summ.columns), summ) == ["Angle", "Graded", "Hit rate"]
    grid = pd.DataFrame([{"Result": "W", "Game time (ET)": "7:00 PM", "Captured (ET)": "1:00 PM", "Sport": "NBA",
                          "Player": "A"}])
    assert TS.lead_cols(list(grid.columns), grid)[:3] == ["Result", "Sport", "Game time (ET)"]


def test_one_league_page_gets_league_even_when_all_sports_flag_is_on_dec8(monkeypatch):
    import pandas as pd
    import streamlit as st
    import sport_scope as SC
    import table_style as TS
    monkeypatch.setattr(SC, "current", lambda: SC.ALL)
    st.session_state[SC.PAGE_KEY] = "hot_hand_engine"
    st.session_state["sport"] = "NBA"
    try:
        df = TS.add_league(pd.DataFrame([{"Game": "A @ B", "Player": "x"}]))
        assert list(df.columns)[0] == "League"
        st.session_state[SC.PAGE_KEY] = "price_edge"                       # a page spanning sports, All on
        assert "League" not in TS.add_league(pd.DataFrame([{"Game": "A @ B", "Player": "x"}])).columns
    finally:
        st.session_state.pop(SC.PAGE_KEY, None)
