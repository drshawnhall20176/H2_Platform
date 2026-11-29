"""Nov 29: the pick'em entry slip -- legs from the board or a card, priced, logged in one tap, Flex settled by hits."""
import betlog as B
import pickem_slip as PS


def leg(player, game, sport="NBA", side="More", line=4.5, chance=0.6, market="Assists"):
    return {"player": player, "game": game, "sport": sport, "side": side, "app_line": line, "chance": chance,
            "market": market, "kickoff": "2026-11-29T20:00:00Z", "basis": "books"}


def test_slip_adds_once_warns_same_game_and_caps():
    s = {}
    assert PS.add(leg("A One", "X @ Y"), "prizepicks", s) == "added"
    assert PS.add(leg("A One", "X @ Y"), "prizepicks", s) == "already in"
    assert PS.add(leg("B Two", "X @ Y"), "prizepicks", s) == "same game"
    for i in range(PS.MAX_LEGS - 2):
        PS.add(leg(f"P {i}", f"G{i} @ H{i}"), "prizepicks", s)
    assert PS.add(leg("Too Many", "Z @ W"), "prizepicks", s) == "full"
    PS.remove(0, s)
    assert len(PS.legs(s)) == PS.MAX_LEGS - 1 and PS.legs(s)[0]["player"] == "B Two"
    PS.clear(s)
    assert PS.legs(s) == []


def test_multipliers_become_american_odds():
    assert PS.american(6) == 500 and PS.american(37.5) == 3650 and PS.american(1.5) == -200


def test_log_entry_writes_one_ticket_with_each_legs_own_sport():
    got = {}

    def fake_log(name, legs, odds, stake, day, sport, book, notes):
        got.update(name=name, legs=legs, odds=odds, stake=stake, day=day, sport=sport, book=book, notes=notes)
        return {"header_id": 1}
    slip = [leg("A One", "X @ Y", "NBA", "More", 4.5, 0.61), leg("C Three", "Q @ R", "NFL", "Less", 52.5, 0.58,
                                                                 "Rush Yards")]
    PS.log_entry(slip, "prizepicks", "PrizePicks", 5, 3.0, "2026-11-29", log=fake_log)
    assert got["name"] == "PrizePicks 2-pick Power 11/29" and got["odds"] == 200 and got["sport"] == "MULTI"
    assert [(l["player"], l["side"], l["line"], l["sport"], l["game"]) for l in got["legs"]] == [
        ("A One", "Over", 4.5, "NBA", "X @ Y"), ("C Three", "Under", 52.5, "NFL", "Q @ R")]
    assert got["notes"] == "pickem=prizepicks" and got["legs"][0]["model_prob"] == 0.61
    PS.log_entry(slip, "prizepicks", "PrizePicks", 5, 3.0, "2026-11-29", flex_table={2: 2.0, 1: 0.5}, log=fake_log)
    assert "Flex" in got["name"] and "flex=2:2|1:0.5" in got["notes"]


def test_board_keeps_each_lines_first_read_and_saves_at_most_every_ten_minutes():
    store = {}
    get = lambda k, d=None: store.get(k, d)                     # noqa: E731
    put = lambda k, v: store.__setitem__(k, v)                  # noqa: E731
    PS._LAST_SAVE.clear()
    a = leg("A One", "X @ Y", chance=0.60)
    assert PS.save_board("prizepicks", "2026-11-29", [a], now=1000, get=get, put=put)
    assert not PS.save_board("prizepicks", "2026-11-29", [dict(a, chance=0.70)], now=1300, get=get, put=put)
    assert PS.save_board("prizepicks", "2026-11-29", [dict(a, chance=0.70)], now=1700, get=get, put=put)
    rec = store["pkboard:prizepicks:2026-11-29"]
    assert rec["latest"][0]["chance"] == 0.70
    assert list(rec["first"].values())[0]["chance"] == 0.60     # graded as first suggested
    assert [x["player"] for x in PS.lines_for("a one", "NBA", rec["latest"])] == ["A One"]
    assert PS.lines_for("A One", "NFL", rec["latest"]) == []


def _ticket(notes, stake=5.0, odds=2400):
    return {"id": 1, "ticket": "T", "market": B.PARLAY_MARKET, "stake": stake, "entry_odds": odds, "notes": notes,
            "result": None}


def _legs(*res):
    return [{"id": 10 + i, "ticket": "T", "market": "Points", "stake": 0, "result": r} for i, r in enumerate(res)]


def test_flex_entry_settles_by_how_many_hit():
    table = B.flex_note({6: 25.0, 5: 2.0, 4: 0.4})
    s = B.ticket_settlements([_ticket(f"pickem=prizepicks,{table}")] + _legs(*["win"] * 5 + ["loss"]))
    assert s[0]["result"] == "win" and "paid=10" in s[0]["fields"]["notes"]
    hdr = dict(_ticket(s[0]["fields"]["notes"]), result="win")
    assert B.bet_pnl(hdr) == 5.0                                 # $5 entry, 5 of 6 hit at 2x -> paid $10
    s = B.ticket_settlements([_ticket(f"pickem=prizepicks,{table}")] + _legs(*["win"] * 4 + ["loss"] * 2))
    assert s[0]["result"] == "loss" and B.bet_pnl(dict(_ticket(s[0]["fields"]["notes"]), result="loss")) == -3.0
    assert B.ticket_settlements([_ticket(table)] + _legs("win", None)) == []          # still open
    assert B.ticket_settlements([_ticket(table)] + _legs("win", "void")) == []        # voided: a person settles it


def test_a_power_entry_still_settles_all_or_nothing():
    s = B.ticket_settlements([_ticket("pickem=prizepicks")] + _legs("win", "loss"))
    assert s[0]["fields"] == {"result": "loss"}


def test_the_board_is_graded_from_the_box_score_as_first_suggested():
    import json
    from pathlib import Path
    summary = json.loads((Path(__file__).parent / "test_fixtures" / "espn_ncaaf_summary_401856844_trimmed.json")
                         .read_text())
    board_ = {"events": [{"id": "401856844", "competitions": [{"competitors": [
        {"team": {"abbreviation": "UCF", "displayName": "UCF Knights", "location": "UCF", "id": "2116"}},
        {"team": {"abbreviation": "BAY", "displayName": "Baylor Bears", "location": "Baylor", "id": "239"}}]}]}]}
    fetch = lambda url, params=None: board_ if url.endswith("scoreboard") else summary    # noqa: E731
    store = {"pkboard:prizepicks:2026-10-30": {"first": {
        "a": {"player": "Duke Watson", "market": "Rush Attempts", "side": "Less", "app_line": 14.5, "chance": 0.62,
              "basis": "books", "sport": "NCAAF", "game": "Baylor @ UCF"},             # 7 -> hit
        "b": {"player": "D.J. Lagway", "market": "Pass Yards", "side": "Less", "app_line": 256.5, "chance": 0.55,
              "basis": "model only", "sport": "NCAAF", "game": "Baylor @ UCF"},        # 319 -> miss
        "c": {"player": "Nobody", "market": "Receptions", "side": "More", "app_line": 2.5, "chance": 0.5,
              "basis": "books", "sport": "NCAAF", "game": "Baylor @ UCF"}}}}          # not in the box -> left out
    get = lambda k, d=None: store.get(k, d)                     # noqa: E731
    put = lambda k, v: store.__setitem__(k, v)                  # noqa: E731
    out = PS.grade_day("2026-10-30", apps=["prizepicks"], fetch=fetch, get=get, put=put)
    s = out["prizepicks"]
    assert (s["n"], s["hits"]) == (2, 1) and s["cleared"][:2] == [1, 1]
    assert store["pkboard:prizepicks:2026-10-30"]["graded"] == s
    assert PS.grade_day("2026-10-30", apps=["prizepicks"], fetch=fetch, get=get, put=put) == {}   # once
    from datetime import date
    rec = PS.record("prizepicks", date(2026, 10, 31), get=get)
    assert (rec["n"], rec["hits"], rec["cleared_n"]) == (2, 1, 1)
