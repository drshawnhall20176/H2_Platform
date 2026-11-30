from datetime import datetime, timedelta, timezone

import line_moves as LM

NOW = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)
LATER = (NOW + timedelta(hours=3)).isoformat()


def _offer(player, point, books, mk="player_points", when=LATER):
    return {"market": mk, "player": player, "point": point, "over": {b: -110 for b in books},
            "under": {b: -110 for b in books}, "commence_time": when}


def _bet(**kw):
    b = {"id": 7, "slate_date": "2026-11-30", "sport": "NBA", "player": "Jalen Brunson", "market": "Points",
         "side": "Over", "line": 24.5, "result": None, "is_real_bet": True}
    b.update(kw)
    return b


def test_consensus_is_the_line_most_books_deal():
    offers = [_offer("Jalen Brunson", 26.5, ["dk", "fd", "mgm"]), _offer("Jalen Brunson", 25.5, ["br"])]
    assert LM.consensus(offers, "Jalen Brunson", "player_points")["point"] == 26.5


def test_a_full_step_move_is_flagged_with_its_direction():
    offers = [_offer("Jalen Brunson", 26.5, ["dk", "fd", "mgm"])]
    got = LM.moves("2026-11-30", [_bet()], lambda sp: offers, NOW)
    assert len(got) == 1 and got[0]["your_way"] and got[0]["now"] == 26.5
    got = LM.moves("2026-11-30", [_bet(side="Under")], lambda sp: offers, NOW)
    assert got and not got[0]["your_way"]


def test_no_flag_for_half_point_wobble_settled_started_or_paper_bets():
    off = [_offer("Jalen Brunson", 25.0, ["dk", "fd"])]
    assert LM.moves("2026-11-30", [_bet()], lambda sp: off, NOW) == []                      # half a point
    big = [_offer("Jalen Brunson", 27.5, ["dk"])]
    assert LM.moves("2026-11-30", [_bet(result="W")], lambda sp: big, NOW) == []
    assert LM.moves("2026-11-30", [_bet(is_real_bet=False)], lambda sp: big, NOW) == []
    assert LM.moves("2026-11-29", [_bet()], lambda sp: big, NOW) == []                      # another day
    gone = [_offer("Jalen Brunson", 27.5, ["dk"], when=(NOW - timedelta(minutes=1)).isoformat())]
    assert LM.moves("2026-11-30", [_bet()], lambda sp: gone, NOW) == []                     # started


def test_run_returns_counts_only_and_alerts_each_move_once():
    offers = [_offer("Jalen Brunson", 26.5, ["dk", "fd"])]
    seen, store, posted = set(), {}, []

    def claim(items):
        new = [k for k in items if k not in seen]
        seen.update(new)
        return len(new)
    kw = dict(now=NOW, bets=[_bet()], offers_for=lambda sp: offers, claim=claim, get=store.get,
              put=store.__setitem__, post=lambda t: posted.append(t) or "sent")
    r = LM.run("2026-11-30", **kw)
    assert r == {"moved": 1, "new": 1, "sent": "sent"} and "Jalen Brunson" not in str(r)
    assert store["linemove:2026-11-30"]["items"][0]["player"] == "Jalen Brunson" and "moved your way" in posted[0]
    assert LM.run("2026-11-30", **kw)["new"] == 0 and len(posted) == 1


def test_the_panel_is_owner_only(monkeypatch):
    import model_store as MS
    from streamlit.testing.v1 import AppTest
    item = {"bet_id": 7, "player": "Jalen Brunson", "side": "Over", "line": 24.5, "market": "Points", "now": 26.5,
            "books": 4, "your_way": True}
    monkeypatch.setattr(MS, "get_setting", lambda k: {"items": [item]} if k.startswith("linemove:") else None)

    def app():
        import brief_panel as BP
        BP.render("2026-11-30")
    for aud, shown in (("owner", True), ("public", False)):
        at = AppTest.from_function(app, default_timeout=30)
        at.secrets["AUDIENCE"] = aud
        at.run()
        assert not at.exception
        assert any("lines moved" in e.label for e in at.expander) is shown
