import promo_calc as PC


def test_boost():
    assert PC.boosted_price(150, 0.30) == 195 and PC.boosted_price(-200, 0.5) == -133
    ev = PC.boost_ev(0.40, 150, 0.30)
    assert abs(ev - (0.4 * 1.95 - 0.6)) < 1e-9


def test_bonus():
    assert abs(PC.bonus_value(0.0904, 948, 2) - 0.0904 * 9.48 * 2) < 1e-9
    assert PC.bonus_value(0.5, -110, 1) < PC.bonus_value(0.1, 900, 1)   # longer keeps more


def test_pickem():
    assert abs(PC.pickem_needed(5, 3) - 0.5848) < 1e-3                # Pick6 3-pick 5x
    assert PC.pickem_needed(5, 3, 0.30) < PC.pickem_needed(5, 3)
    assert PC.pickem_needed(1, 3) is None


def test_promotions_page_renders_calculator():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("views/59_Promotions.py", default_timeout=60).run()
    assert not at.exception, at.exception
    txt = " ".join(m.value for m in at.markdown)
    assert "Boosted price **+195**" in txt and "Each pick needs" in txt and "kept)" in txt
