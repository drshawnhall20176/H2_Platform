"""Dec 6 (owner): no 🃏 Bet unless H2's Official record in that sport has earned it."""
import game_previews as GP
import pick_records as PR


def _by(monkeypatch, by):
    monkeypatch.setattr(GP, "_FORCE_EARNED", None)
    GP._EARN_MEMO.clear()
    monkeypatch.setattr(GP, "_official_by_sport", lambda: by)


def test_losing_sport_shows_tracking(monkeypatch):
    _by(monkeypatch, {"NBA": {"w": 40, "l": 35, "units": -2.1}, "NHL": {"w": 30, "l": 20, "units": 4.0},
                      "NFL": {"w": 8, "l": 2, "units": 5.0}})
    assert GP.prop_bet("NBA", "💰 Money") == GP.BET_TRACK                  # winning W-L, losing money
    assert GP.prop_bet("NHL", "🔒 Most probable") == GP.BET_YES             # earned
    assert GP.prop_bet("NFL", "💰 Money") == GP.BET_TRACK                  # too few graded
    assert GP.prop_bet("SOCCER", "💰 Money") == GP.BET_TRACK               # no Official record
    assert GP.game_bet("NBA", True, False, "") == GP.BET_TRACK
    assert GP.game_bet("NHL", True, False, "") == GP.BET_YES
    assert GP.prop_bet("NBA", "⚪ No edge") == GP.BET_INFO                  # untagged stays info only


def test_owner_test_list_is_ungated(monkeypatch):
    _by(monkeypatch, {})
    assert GP.prop_bet("NBA", "💰 Money", gate=False) == GP.BET_YES


def test_unreadable_record_is_not_a_bet(monkeypatch):
    monkeypatch.setattr(GP, "_FORCE_EARNED", None)
    GP._EARN_MEMO.clear()

    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(GP, "_official_by_sport", boom)
    assert GP.bet_label("NBA") == GP.BET_TRACK


def test_props_winning_label_needs_the_price():
    assert PR.verdict(53, 100) == "even"            # 53% on props (bet near -120) is not a "winning record"
    assert PR.verdict(56, 100) == "ok"
    assert PR.verdict(53, 100, line_market=True) == "ok"   # -110 game lines need 52.4%
