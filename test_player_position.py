"""Nov 30 (owner): the player's position on the player card and in the game card's players list."""
import player_card as PC
import today_visual as TV


def test_pos_label():
    assert PC.pos_label("G", "NBA") == "Guard" and PC.pos_label("G", "NHL") == "Goalie"
    assert PC.pos_label("lw", "NHL") == "Left wing" and PC.pos_label("WR", "NFL") == "Wide receiver"
    assert PC.pos_label(None) == "" and PC.pos_label("XYZ") == "XYZ"


def test_game_card_tag():
    assert TV._pos_tag({"slot": "C"}) == " (C)" and TV._pos_tag({"_slot": "QB"}) == " (QB)"
    assert TV._pos_tag({}) == ""


def test_card_header_shows_position(monkeypatch):
    import streamlit as st
    shown = []
    monkeypatch.setattr(st, "markdown", lambda body, **k: shown.append(str(body)))
    for name in ("info", "warning", "error", "success", "caption", "altair_chart"):
        monkeypatch.setattr(st, name, lambda *a, **k: None)
    try:
        PC.render({"Player": "A", "Team": "X", "Opp": "Y", "Side": "Over", "Line": 10.5, "Market": "Points",
                   "_slot": "PG", "_values": []}, "NBA", extras=False)
    except Exception:                                           # noqa: BLE001 -- later parts need a page
        pass
    assert any("Point guard" in s for s in shown)


def test_rotation_carries_position():
    import rotation_panel as RP
    pg = [{"team": 1, "game": "g1", "order": "1", "pid": 7, "name": "A", "pos": "PG", "starter": True,
           "stats": {"min": 30}},
          {"team": 1, "game": "g2", "order": "2", "pid": 7, "name": "A", "pos": None, "starter": True,
           "stats": {"min": 32}},
          {"team": 1, "game": "g1", "order": "1", "pid": 8, "name": "B", "stats": {"min": 20}}]
    rot = {r["name"]: r for r in RP.rotation(pg, 1)}
    assert RP.pos_tag(rot["A"]) == " (PG)" and RP.pos_tag(rot["B"]) == ""
    assert "A (PG)" in RP.team_html("X", list(rot.values()))


def test_rotation_uses_latest_games_position():
    import rotation_panel as RP
    pg = [{"team": 1, "game": "g2", "order": "2", "pid": 7, "name": "A", "pos": "G", "stats": {"min": 30}},
          {"team": 1, "game": "g1", "order": "1", "pid": 7, "name": "A", "pos": "F", "stats": {"min": 30}}]
    assert RP.rotation(pg, 1)[0]["pos"] == "G"
