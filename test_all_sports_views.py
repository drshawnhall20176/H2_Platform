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
    monkeypatch.setattr(AV, "_beta_games", lambda sp, day: [])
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


def test_live_every_league_includes_the_beta_sports(monkeypatch):
    """Dec 11 (owner: "none of the 'beta' sports are represented on the main screen"): a EuroLeague game in progress
    showed "every league (0)". International hoops, tennis and soccer are on the board, labelled by league / tour."""
    from streamlit.testing.v1 import AppTest
    import all_sports_views as AV
    import sports
    ko = datetime(2026, 12, 11, 19, 15, tzinfo=timezone.utc).isoformat()
    beta = {"INTL": [{"state": "in", "home": "Panathinaikos", "away": "Olympiacos", "home_score": 17, "away_score": 21,
                      "detail": "Q1 2:43", "kickoff": ko, "_label": "EuroLeague"}],
            "TENNIS": [{"state": "in", "home": "B Player", "away": "A Player", "detail": "3rd set", "kickoff": ko,
                        "_score": "6-4 3-6 2-1", "_vs": True, "_label": "ATP Finals"}]}
    monkeypatch.setattr(AV, "_games", lambda lg, day: [])
    monkeypatch.setattr(AV, "_beta_games", lambda sp, day: beta.get(sp, []))
    monkeypatch.setattr(sports, "in_season", lambda k: True)
    at = AppTest.from_file("views/54_Live_Games.py", default_timeout=60)
    at.session_state["cc_all"] = True
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    df = next(d.value for d in at.dataframe if "Score" in d.value.columns)
    col = "Sport" if "Sport" in df.columns else "League"
    assert list(df["Game"]) == ["Olympiacos @ Panathinaikos", "A Player vs B Player"]
    assert list(df[col]) == ["EuroLeague", "ATP Finals"] and list(df["Score"])[1] == "6-4 3-6 2-1"
    assert any("In progress — every league (2)" in m.value for m in at.markdown)
    labels = [b.label for b in at.button]
    assert any("International" in l for l in labels) and any("Tennis" in l for l in labels)


def test_beta_feed_shapes(monkeypatch):
    import all_sports_views as AV
    import intl_picks as IP
    import live_games as LG
    monkeypatch.setattr(IP, "slate_leagues", lambda: ["EUROLEAGUE"])
    monkeypatch.setattr(LG, "games", lambda lg, day: [{"home": "H", "away": "A", "state": "in"}] if lg == "EUROLEAGUE"
                        else (_ for _ in ()).throw(RuntimeError("feed down")))
    monkeypatch.setattr(LG, "tennis_matches", lambda day: [{"p1": "P1", "p2": "P2", "sets1": [6, 2], "sets2": [4, 1],
                                                            "state": "in", "tour": "WTA", "tournament": "Finals",
                                                            "kickoff": "2026-12-11T19:00Z", "detail": "2nd"}])
    fn = AV._beta_games.__wrapped__ if hasattr(AV._beta_games, "__wrapped__") else AV._beta_games
    assert fn("INTL", None)[0]["_label"] == LG.TITLE.get("EUROLEAGUE", "EUROLEAGUE")
    t = fn("TENNIS", None)[0]
    assert t["_score"] == "6-4 2-1" and t["_vs"] and t["_label"] == "WTA Finals" and t["away"] == "P1"
