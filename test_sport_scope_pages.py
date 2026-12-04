"""Dec 4 (owner): every page opens on All sports; a sport picked on one page doesn't follow you to the next."""
import sport_scope as SC


def _state(monkeypatch):
    ss = {}
    monkeypatch.setattr(SC, "_ss", lambda: ss)
    return ss


def test_a_new_page_starts_on_all_sports(monkeypatch):
    ss = _state(monkeypatch)
    SC.on_page("official_record")
    assert SC.current() == SC.ALL
    SC.choose("NHL")
    SC.on_page("official_record")                                  # reruns on the same page keep the choice
    assert SC.current() == "NHL" and SC.wanted() == {"NHL"}
    SC.on_page("discord_picks")                                    # another tab: All sports
    assert SC.current() == SC.ALL and SC.wanted() is None
    SC.on_page("official_record")                                  # and back: still All sports
    assert SC.current() == SC.ALL
    assert ss["sport"] == "NHL"                                    # one-sport pages still show the last sport


def test_several_sports_reset_too(monkeypatch):
    _state(monkeypatch)
    SC.on_page("test_list")
    SC.choose_many(["NBA", "NHL"])
    assert SC.current() == SC.MANY
    SC.on_page("rule_scoreboard")
    assert SC.current() == SC.ALL


def test_a_handoff_the_choice_asked_for_keeps_it(monkeypatch):
    ss = _state(monkeypatch)
    SC.on_page("today")
    SC.choose("NBA")
    ss["_goto_page"] = "live_games"                                # the Live strip / a sport's desk
    SC.on_page("today")                                            # this run parks the move...
    ss.pop("_goto_page")
    SC.on_page("live_games")                                       # ...and the next page keeps NBA
    assert SC.current() == "NBA"
    SC.on_page("best_bets")                                        # an ordinary move after that resets
    assert SC.current() == SC.ALL


def test_the_page_filters_follow(monkeypatch):
    ss = _state(monkeypatch)
    SC.on_page("pickem_board")
    SC.choose("NBA")
    SC.on_page("rule_scoreboard")
    SC.seed_multi("rs_sport", ["NBA", "NHL"])
    assert ss["rs_sport"] == []                                    # the page's own filter shows All sports too
