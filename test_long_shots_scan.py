"""Nov 14: the day's long-shot scan and the public build's guards."""
import long_shots_scan as LSS


def _r(player, price, honest, ev, market="Assists", flags="", proj=6.0, main=5.5):
    return {"Player": player, "Bet": f"8+ {market}", "Market": market, "Price": price, "Honest chance": honest,
            "EV per $1": ev, "Flags": flags, "Projection": proj, "Main line": main}


def test_pick_top_most_probable_value_long_shots_one_per_player():
    rows = [_r("A", 1500, 0.12, 0.9), _r("A", 900, 0.15, 0.5), _r("B", 300, 0.30, 0.2),     # B under +400
            _r("C", 2000, 0.10, -0.1), _r("D", 1200, 0.11, 0.4, flags="check news"),          # C no value, D flagged
            _r("E", 700, 0.14, 0.1), _r("F", 450, 0.20, 0.05), _r("G", 2500, 0.05, 0.3)]
    top = LSS.pick_top(rows)
    assert [r["Player"] for r in top] == ["F", "A", "E", "G"]
    assert top[1]["Price"] == 900                                # A's most probable rung, not the +1500


def test_stale():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 11, 14, 15, tzinfo=timezone.utc)
    assert LSS.stale(None, now) and LSS.stale({"at": (now - timedelta(hours=4)).isoformat()}, now)
    assert not LSS.stale({"at": (now - timedelta(hours=1)).isoformat()}, now)


def test_public_build_never_logs(monkeypatch):
    import components as C
    import log_ui as LU
    import pandas as pd
    monkeypatch.setattr(C, "is_owner", lambda: False)
    calls = []
    monkeypatch.setattr(LU.st, "dataframe", lambda df, **k: calls.append(k))
    assert LU.selectable(pd.DataFrame([{"a": 1}]), "k") == [] and "on_select" not in calls[0]
    monkeypatch.setattr(LU.st, "button", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no buttons")))
    LU.panel([{"sport": "NBA", "pick": "x", "price": 500}], "k", "2026-11-14")        # returns without a button


def test_props_rows_keep_every_lock(monkeypatch):
    import props_engine as PE
    import todays_best as TB
    monkeypatch.setattr(PE, "most_probable", lambda p, c, g: p >= 0.7)
    plays = [{"Player": f"L{i}", "Market": "Points", "Side": "Over", "Line": 10.5, "ModelProb": 0.75,
              "Use": PE.USE_PARLAY} for i in range(50)]
    plays += [{"Player": f"P{i}", "Market": "Points", "Side": "Over", "Line": 10.5, "ModelProb": 0.6,
               "Use": PE.USE_PARLAY} for i in range(50)]
    out = TB.props_rows("NBA", plays)
    assert sum(r["lock"] for r in out) == 50 and len(out) == 50 + TB.TOP_PER_SPORT


def test_disagreements_with_the_book_are_not_most_probable():
    sharpe = _r("Sharpe", 433, 0.49, 1.6, proj=7.5, main=4.5)          # the book knows something
    kyrie = _r("Kyrie", 420, 0.24, 0.26, market="Points", proj=25.2, main=21.5)
    threes = _r("Thomas", 471, 0.32, 0.8, market="Threes Made", proj=3.2, main=1.5)
    assert [r["Player"] for r in LSS.pick_top([sharpe, kyrie, threes])] == ["Kyrie"]
    assert not LSS.agrees({"Projection": 6.0})                          # no main line: can't tell


def test_lead_cards_put_tested_markets_first_and_say_which_is_which():
    # Nov 16: the Long Shots page opens on the day's scan
    saved = {"at": "2026-11-16T20:00:00+00:00", "games": 7,
             "top": [{"pick": "A 8+ Assists", "Price": 650, "Honest chance": 0.14, "Book says": 0.13, "EV per $1": 0.05,
                      "game": "X @ Y", "time": "7:00 PM", "tested": False, "Market": "Points"},
                     {"pick": "B 10+ Assists", "Price": 900, "Honest chance": 0.11, "Book says": 0.10, "EV per $1": 0.10,
                      "game": "X @ Y", "time": "7:00 PM", "tested": True, "Market": "Assists"},
                     {"Player": "C", "Bet": "30+ Points", "Price": 500, "Honest chance": 0.18, "tested": False, "Market": "Points"}],
             "rows": [{"pick": "A 8+ Assists", "Price": 650, "Honest chance": 0.14, "tested": False, "Market": "Points"},
                      {"pick": "B 10+ Assists", "Price": 900, "Honest chance": 0.11, "tested": True, "Market": "Assists"}]}
    cards = LSS.lead_cards(saved)
    assert [c["pick"] for c in cards] == ["B 10+ Assists", "C 30+ Points", "A 8+ Assists"]
    assert cards[0]["tested"] and cards[0]["note"] == LSS.TESTED_NOTE and cards[1]["note"] == LSS.UNTESTED_NOTE
    assert cards[0]["price"] == 900 and cards[0]["game"] == "X @ Y" and cards[1]["game"] == ""
    assert len(LSS.lead_cards(saved, n=2)) == 2 and LSS.lead_cards(None) == [] and LSS.lead_cards({"top": []}) == []
    rows = LSS.all_rows(saved)
    assert [r["Pick"] for r in rows] == ["B 10+ Assists", "A 8+ Assists"] and rows[0]["Market"] == "✅ Assists"
    assert LSS.all_rows(None) == []


def test_old_scan_recalibrated_on_load_nov30():
    import long_shots_scan as LSS
    old = {"at": "x", "rows": [
        {"Player": "A", "Bet": "8+ Assists", "Market": "Assists", "Price": 500, "Honest chance": 0.28, "EV per $1": 0.68,
         "Projection": 6.0, "Main line": 5.5, "Flags": ""},
        {"Player": "B", "Bet": "200+ Rush Yards", "Market": "Rush Yards", "Price": 1500, "Honest chance": 0.12,
         "EV per $1": 0.92, "Projection": 90, "Main line": 85.5, "Flags": ""}], "top": []}
    got = LSS.load("NFL", "2026-11-29", get=lambda k: old, live=False)
    a, b = {r["Player"]: r for r in got["rows"]}["A"], {r["Player"]: r for r in got["rows"]}["B"]
    assert a["Before record"] == 0.28 and a["Honest chance"] < 0.28 and b["tested"]
    assert [r["Player"] for r in got["top"]] == [r["Player"] for r in got["rows"] if r["EV per $1"] > 0][:len(got["top"])]
    assert LSS.recalibrate(got, "NFL") is got                   # already carries the record


def test_note_market_with_live_record_is_not_new_nov30():
    import long_shots_scan as LSS
    assert LSS.note({"sport": "NHL", "Market": "Points"}) == LSS.UNTESTED_NOTE     # 422 graded rungs, -16%
    assert LSS.note({"sport": "NFL", "Market": "Longest Reception"}) == LSS.NEW_NOTE


def test_lead_cards_carry_the_player_nov30():
    import long_shots_scan as LSS
    c = LSS.lead_cards({"top": [{"Player": "A", "Bet": "8+ Assists", "Market": "Assists", "Price": 600,
                                 "Honest chance": 0.2, "game": "X @ Y"}]})[0]
    assert c["Player"] == "A" and c["Market"] == "Assists" and c["Game"] == "X @ Y"
