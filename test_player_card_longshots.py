"""Nov 29: the player card's long shots can be logged from the card (owner build)."""
from streamlit.testing.v1 import AppTest


def _app():
    import player_card as PC
    rows = [{"Bet": "6+ Assists", "Price": 515.0, "Honest chance": 0.18, "Book says": 0.16, "tested": True,
             "pick": "Paul George 6+ Assists", "player": "Paul George", "market": "Assists", "side": "Over",
             "line": 5.5, "game": "Boston Celtics @ San Antonio Spurs", "chance": 0.18, "price": 515.0, "sport": "NBA"}]
    PC.long_shot_strip({"Player": "Paul George"}, "NBA", rows=rows)


def test_the_card_offers_a_log_box_for_its_long_shots():
    at = AppTest.from_function(_app).run()
    assert not at.exception
    assert any("Log his long shots (1)" in e.label for e in at.expander)
    at.multiselect[0].select(0).run()
    assert not at.exception
    boxes = list(at.success) + list(at.warning) + list(at.error) + list(at.info)
    assert any("Coach grade" in m.value for m in boxes) or any("Coach check unavailable" in c.value for c in at.caption)
