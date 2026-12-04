"""Dec 4 (owner, "yes"): All picks and Live open on 🌐 All sports; one-league tools say which league they show."""
from datetime import datetime, timezone


def test_all_picks_opens_on_every_sport(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import all_sports_views as AV
    import customer_today as CT
    monkeypatch.setattr(AV, "_boards", lambda day, keys: ([], []))
    monkeypatch.setattr(CT, "prop_picks", lambda rows, **k: [
        {"Sport": "NBA", "Player": "A Guy", "Pick": "A Guy Points Over 20.5", "Chance": 0.61},
        {"Sport": "NHL", "Player": "B Guy", "Pick": "B Guy SOG Over 2.5", "Chance": 0.6}])
    monkeypatch.setattr(CT, "line_picks", lambda rows, **k: [])
    at = AppTest.from_file("views/1_#U2b50_Best_Bets.py", default_timeout=60)
    at.session_state["cc_all"] = True                                  # a new visit (another test may set a sport)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    df = next(d.value for d in at.dataframe if "Player" in d.value.columns)
    col = "Sport" if "Sport" in df.columns else "League"          # a table style may rename it
    assert set(df[col]) == {"NBA", "NHL"}


def test_live_opens_on_every_league(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import all_sports_views as AV
    import sports
    ko = datetime(2026, 12, 5, 0, 10, tzinfo=timezone.utc).isoformat()
    feed = {"NBA": [{"state": "in", "home": "Knicks", "away": "Nets", "home_score": 54, "away_score": 50,
                     "detail": "Q3 4:12", "kickoff": ko}],
            "NHL": [{"state": "pre", "home": "Caps", "away": "Rangers", "home_score": 0, "away_score": 0,
                     "detail": "", "kickoff": ko}]}
    monkeypatch.setattr(AV, "_games", lambda lg, day: feed.get(lg, []))
    monkeypatch.setattr(sports, "in_season", lambda k: True)
    at = AppTest.from_file("views/54_Live_Games.py", default_timeout=60)
    at.session_state["cc_all"] = True
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    df = next(d.value for d in at.dataframe if "Score" in d.value.columns)
    col = "Sport" if "Sport" in df.columns else "League"
    assert list(df["Game"]) == ["Nets @ Knicks"] and list(df[col]) == ["NBA"]
    assert any("NHL 1 games" in c.value for c in at.caption)


def test_one_league_pages_stay_put_on_all_sports(monkeypatch):
    import sport_scope as SC
    ss = {"sport": "NBA"}
    monkeypatch.setattr(SC, "_ss", lambda: ss)
    SC.choose("NBA")
    SC.pick_from_sidebar(SC.ALL, multi=False)
    assert "_goto_page" not in ss and ss[SC.NOTE_KEY] and SC.current() == "NBA"
    assert SC.is_one_sport("soft_spots") and SC.is_one_sport("nba_game_lab") and not SC.is_one_sport("best_bets")
    assert SC.is_multi("best_bets") and SC.is_multi("live_games")
