import staking as SK


def test_kelly_and_units():
    assert abs(SK.kelly(0.55, -110) - (0.9091 * 0.55 - 0.45) / 0.9091) < 1e-3
    assert SK.units(0.55, -110) == 1.5                          # 5.5% full Kelly -> 1.375% -> 1.5 u
    assert SK.units(0.50, -110) == 0.0                          # under break-even: no bet
    assert SK.units(0.90, 200) == SK.MAX_UNITS                  # capped
    assert SK.units(0.08, 1360) == 0.25                         # a pocket play: a quarter unit at most
    assert SK.units(None, -110) is None and SK.units(0.5, 50) is None


def test_text():
    assert SK.text(0.50, -110) == "Stake: none at this price"
    assert SK.text(0.55, -110).startswith("Stake: 1.5 units")
