"""Nov 30 (owner: the card says Under while his recent games say Over, with no explanation): one reconciling line."""
import player_card as PC


def _p(**kw):
    return dict({"Side": "Under", "Line": 14.5, "_values": [16, 17, 15, 18, 20, 10], "_earned": 0.56,
                 "RealPrice": -110, "MarketProb": 0.54}, **kw)


def test_five_of_five_against_is_a_pass():
    v = PC.verdict(_p(), "NBA")
    assert v["tone"] == "pass" and "41%" in v["text"] and "173" in v["text"]


def test_earned_under_break_even_is_a_lean():
    v = PC.verdict(_p(_values=[12, 13, 16, 11, 10], _earned=0.50), "NBA")
    assert v["tone"] == "caution" and "not a bet" in v["text"] and "52.4%" in v["text"]


def test_trend_against_is_explained():
    v = PC.verdict(_p(_values=[16, 17, 15, 12, 13]), "NBA")      # 2 of 5 cleared the Under
    assert v["tone"] == "caution" and "3 of his last 5 went Over" in v["text"] and "coin flip" in v["text"]
    assert "54%" in v["text"] and "56%" in v["text"]


def test_agreeing_card_is_ok_and_no_side_is_none():
    v = PC.verdict(_p(_values=[12, 13, 11, 16, 10]), "NHL")
    assert v["tone"] == "ok" and "agree (4 of 5)" in v["text"]
    assert PC.verdict(_p(Side=""), "NBA") is None and PC.verdict(_p(Line=None), "NBA") is None


def test_verdict_carries_a_stake_nov30():
    v = PC.verdict(_p(_values=[12, 13, 11, 16, 10], _earned=0.58), "NBA")
    assert v["tone"] == "ok" and "Stake:" in v["text"] and "quarter Kelly" in v["text"]
    assert "Stake" not in PC.verdict(_p(_values=[12, 13, 11, 16, 10], _earned=0.58, Pickem=True), "NBA")["text"]


def test_verdict_carries_timing_nov30(monkeypatch):
    import bet_timing as BT
    monkeypatch.setattr(BT, "load", lambda get=None: {("NBA", "Points"): (30, 10)})
    v = PC.verdict(_p(_values=[12, 13, 11, 16, 10], _earned=0.58, Market="Points"), "NBA")
    assert "Bet early" in v["text"]


def test_the_lean_follows_the_earned_side_not_the_projection():
    # Dec 2 (owner: Patrick Ngongba II rebounds 6.5): projection 7.59 said Over, the Over's earned chance was 47.6%
    v = PC.verdict({"Side": "Over", "Line": 6.5, "Projection": 7.59, "_earned": 0.476, "RealPrice": -110,
                    "MarketProb": 0.48, "_values": []}, "NCAAMB")
    assert v["text"].startswith("**Lean Under, not a bet.**")
    assert "47.6%" in v["text"] and "Lean Over" not in v["text"]


def test_a_coin_flip_has_no_lean():
    v = PC.verdict({"Side": "Over", "Line": 6.5, "_earned": 0.495, "RealPrice": -110, "_values": []}, "NBA")
    assert v["text"].startswith("**No lean, not a bet.**")


def test_a_real_lean_that_falls_short_of_the_price_keeps_its_side():
    v = PC.verdict({"Side": "Over", "Line": 6.5, "_earned": 0.515, "RealPrice": -110, "_values": []}, "NBA")
    assert v["text"].startswith("**Lean Over, not a bet.**")
