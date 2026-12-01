from streamlit.testing.v1 import AppTest

import todays_best as TB
import who_benefits as WB


def _app():
    import game_card as GC
    GC._sgp_tool("New York Knicks", "Boston Celtics", "2026-12-01", "t")


def test_pair_pricer_on_card(monkeypatch):
    box = {"guard a": {"name": "Guard A", "team": "BOS", "PTS": "25", "AST": "5"},
           "center b": {"name": "Center B", "team": "BOS", "PTS": "10", "AST": "8"}}
    monkeypatch.setattr(TB, "load_all_props", lambda sp, d: [
        {"player": "Guard A", "market": "Points", "side": "Over", "line": 19.5, "chance": 0.55,
         "pick": "Guard A Points Over 19.5", "game": "New York Knicks @ Boston Celtics"},
        {"player": "Center B", "market": "Assists", "side": "Over", "line": 4.5, "chance": 0.5,
         "pick": "Center B Assists Over 4.5", "game": "New York Knicks @ Boston Celtics"}])
    monkeypatch.setattr(WB, "team_boxes", lambda sp, t: [box] * 10 if t == "BOS" else [])
    at = AppTest.from_function(_app, default_timeout=60).run()
    assert not at.exception, at.exception
    at.selectbox(key="t_sgp_b").select("Center B Assists Over 4.5 · 50%").run()
    at.text_input(key="t_sgp_px").input("+150").run()
    at.toggle(key="t_sgp_go").set_value(True).run()
    assert not at.exception, at.exception
    txt = " ".join(m.value for m in at.markdown)
    assert "Pair chance" in txt and "moved together" in txt and "expected return" in txt
