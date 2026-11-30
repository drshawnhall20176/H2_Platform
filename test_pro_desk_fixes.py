"""Nov 30 (pro-desk test): what a professional handicapper caught on the live site."""
from datetime import datetime, timedelta, timezone

import college_lines as CLT
import customer_today as CT
import pick_records as PR
import today_visual as TV


def _prop(pick, chance, price=None, pickem=False, player="P"):
    return {"kind": "Prop", "sport": "NBA", "pick": pick, "chance": chance, "price": price, "pickem_only": pickem,
            "player": player, "use": "🎟️ Parlay leg", "game": "A @ B", "time": "7:00 PM"}


def test_a_pickem_only_pick_at_50_percent_is_never_featured():
    rows = [_prop("X Under 9.5", 0.50, pickem=True, player="X"), _prop("Y Over 3.5", 0.58, -110, player="Y")]
    rec = lambda sp: {"🎟️ Parlay leg": (60, 100)}
    cards = CT.top_cards(rows, records_for=rec)
    assert [c["pick"] for c in cards] == ["Y Over 3.5"]
    picks = CT.prop_picks(rows, records_for=rec)
    assert [p["Pick"] for p in picks] == ["Y Over 3.5"]


def test_clears_break_even_uses_the_price():
    assert not CT.clears_break_even(_prop("a", 0.50, -110))
    assert CT.clears_break_even(_prop("a", 0.55, -110))
    assert not CT.clears_break_even(_prop("a", 0.54, pickem=True))
    assert CT.clears_break_even(_prop("a", None, -110))


def test_a_puck_line_favorite_switch_is_not_a_three_point_move():
    w = {"sport": "NHL", "game": "MTL @ UTA", "_full": {"open_line": 1.5, "line": -1.5, "home": "Utah"}}
    mv = TV.line_moves([w])
    assert len(mv) == 1 and mv[0]["flip"] and mv[0]["size"] == 1.0
    nba = {"sport": "NBA", "game": "A @ B", "_full": {"open_line": -7.5, "line": -9, "home": "B"}}
    assert TV.line_moves([nba])[0]["size"] == 1.5 and not TV.line_moves([nba])[0]["flip"]


def test_a_puck_line_lean_is_graded_against_its_own_price():
    full = {"sport": "NHL", "spread_price": 190, "spread_away_price": -230}
    r = {"best": "Columbus +1.5", "bet_market": "Spread", "bet_side": "away", "_full": full, "lean_wn": (59, 85),
         "sport": "NHL"}
    g = PR.grade(r)                                             # 69% vs ~70% needed at -230
    assert g.startswith("D") or g.startswith("C"), g
    assert PR.lean_use(r) != "🎯 Single only"
    r2 = dict(r, lean_wn=(80, 100))                             # 80% clears 70% + 3
    assert PR.grade(r2).startswith("B")
    nba = {"best": "X -3", "bet_market": "Spread", "bet_side": "home", "_full": {"sport": "NBA"}, "lean_wn": (59, 100)}
    assert PR.grade(nba).startswith("B")                        # -110 sports keep the 55% bar


def test_today_cards_skip_games_under_way():
    now = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)
    started = (now - timedelta(minutes=30)).isoformat()
    later = (now + timedelta(hours=2)).isoformat()
    rows = [{"Game": "A v B", "Pick": "A", "Bet?": "Info only", "Chance": 0.6, "_kick": started, "Time": "2:30 PM"},
            {"Game": "C v D", "Pick": "C", "Bet?": "Info only", "Chance": 0.5, "_kick": later, "Time": "5:00 PM"}]
    assert [c["pick"] for c in CLT.today_cards(rows, now=now)] == ["C"]
    assert len(CLT.today_cards(rows)) == 2                      # no `now` (a past day): every game


def test_pickem_board_keeps_the_saved_app_on_a_return_visit(monkeypatch):
    """The page's selector is dropped when you leave the page; the saved app must come back, not PrizePicks."""
    from streamlit.testing.v1 import AppTest
    import best_bets_data as BBD
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: "K")
    monkeypatch.setattr(BBD, "fetch_generic_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "fetch_pickem_extra_offers", lambda *a, **k: [])
    monkeypatch.setattr(BBD, "load_slate_reads", lambda *a, **k: {})
    at = AppTest.from_file("views/61_Pickem_Board.py", default_timeout=60)
    import my_books as MB
    at.session_state[MB.APP_KEY] = "underdog"                   # the viewer's saved app (not the default)
    at.session_state["_pk_app_synced"] = "underdog"             # an earlier visit synced it; pk_app was dropped since
    at.run()
    assert at.radio(key="pk_app").value == "underdog"
