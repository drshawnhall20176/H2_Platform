"""Nov 30 (owner): the long shot picked on the player card gets its own dotted line on the bar chart."""
import player_card as PC


def _rows():
    return PC.bars([12.0, 8.0, 11.0, 6.0, 9.0], 7.5, "Over", 5)


def _rules(ch):
    return [l for l in ch.to_dict()["layer"] if (l.get("mark") or {}).get("type") == "rule"]


def test_two_lines_without_a_long_shot():
    assert len(_rules(PC.bar_chart(_rows(), 7.5, 8.2, "Assists"))) == 2


def test_three_lines_with_a_long_shot():
    ch = PC.bar_chart(_rows(), 7.5, 8.2, "Assists", longshot=(10.0, "💎 10+ Assists +650"))
    rules = _rules(ch)
    assert len(rules) == 3
    assert any(r["mark"].get("strokeDash") == [1, 4] for r in rules)


def test_rung_from_the_bet():
    assert PC.longshot_rung({"Bet": "10+ Assists"}) == 10.0
    assert PC.longshot_rung({"Bet": "Double-double"}) is None
    assert PC.longshot_rung(None) is None


def test_strip_returns_the_pick(monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        import player_card as PC
        rows = [{"Bet": "10+ Assists", "Market": "Assists", "Price": 650, "Honest chance": 0.2},
                {"Bet": "15+ Rebounds", "Market": "Rebounds", "Price": 500, "Honest chance": 0.22}]
        st.session_state["ls_strip_NBA_cam_spencer"] = 1
        got = PC.long_shot_strip({"Player": "Cam Spencer"}, "NBA", rows=rows)
        st.write(f"PICK={(got or {}).get('Bet')}")
    at = AppTest.from_function(app, default_timeout=30)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("PICK=15+ Rebounds" in m.value for m in at.markdown)
