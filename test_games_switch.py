"""Dec 8 (click-through QC): picking another sport on a Games page opens that sport's Games page."""
import sport_scope as SA


def test_games_page_for():
    assert SA.games_page_for("nba_game_lab", "NHL") == "nhl_game_lab"
    assert SA.games_page_for("nhl_game_lab", "INTL") == "intl_hoops"
    assert SA.games_page_for("nba_game_lab", "NBA") is None          # same sport: stay
    assert SA.games_page_for("players", "NHL") is None               # not a Games page: the page itself changes
    assert SA.games_page_for("nba_game_lab", "UFC") is None          # no Games page for that sport


def test_lab_games_pages_get_the_sport_bar():
    import sport_scope as SC
    for p in ("intl_hoops", "soccer_lab", "tennis_lab", "nba_game_lab"):
        assert SC.is_one_sport(p)


def test_sidebar_names_sports_like_the_sport_bar_dec9():
    import sport_scope as SC
    assert SC.label("NCAAMB").endswith(" NCAAMB")
    assert SC.label("INTL").endswith(" INTL · beta")
    assert SC.label(SC.ALL) == "🌐 All sports"
