"""Nov 29: My Coach everywhere a bet is logged -- the Rulebook's 6-bet cap and -3u stop, pick'em entries, and the
college football 🔒 pause."""
import coach as CO


def _bet(i, day, stake=1.0, result=None, odds=-110):
    return {"id": i, "slate_date": day, "stake": stake, "entry_odds": odds, "result": result, "is_real_bet": True,
            "player": f"P{i}", "market": "Points", "side": "Over", "line": 10.5, "sport": "NBA"}


def _item(i):
    return {"sport": "NBA", "market": "Points", "chance": 0.6, "price": -110, "use": "🃏 Bet", "pick": f"P{i} Over",
            "game": f"G{i}"}


def test_the_seventh_bet_of_the_day_is_a_red_flag():
    day = "2026-11-29"
    bets = [_bet(i, day) for i in range(6)]
    chk = CO.ticket_check([_item(9)], "Singles", 1, 0, None, bets, day)
    assert any(lv == "red" and "7 bets today" in m for lv, m in chk["flags"])
    chk = CO.ticket_check([_item(9)], "Singles", 1, 0, None, bets[:5], day)
    assert not any("bets today" in m for _, m in chk["flags"])


def test_past_the_minus_three_unit_stop_is_a_red_flag():
    day = "2026-11-29"
    bets = [_bet(i, day, result="loss") for i in range(3)]
    t = CO.today_so_far(bets, day)
    assert t["units"] == -3.0
    chk = CO.ticket_check([_item(9)], "Singles", 1, 0, None, bets, day)
    assert any("−3u stop" in m for _, m in chk["flags"])
    assert "past the stop" in CO.day_line(bets, day) and "3 of 6 bets" in CO.day_line(bets, day)


def test_a_pickem_entry_is_held_to_the_pickem_pick_limit_not_the_parlay_leg_limit():
    day = "2026-11-29"
    items = [_item(i) for i in range(5)]
    parlay = CO.ticket_check(items, "Parlay", 0, 5, 1900, [], day)
    entry = CO.ticket_check(items, "Parlay", 0, 5, 1900, [], day, pickem=True)
    assert any("5 legs — your limit is 3" in m for _, m in parlay["flags"])
    assert not any("your limit is" in m and "picks" in m for _, m in entry["flags"])


def test_college_football_most_probable_is_paused_by_decision():
    import rule_scoreboard as RS
    import shutoff as SO
    assert SO.is_off("NCAAF", "Rush Yards", "lock", day="2026-11-29", status={})
    assert not SO.is_off("NCAAF", "Rush Yards", "lock", day="2026-11-28", status={})
    assert not SO.is_off("NBA", "Points", "lock", day="2026-11-29", status={})
    assert RS.stage("lock", "NCAAF", "2026-11-29") == "Paused"
    assert RS.stage("lock", "NBA", "2026-11-29") == "Live test"
    assert any(r["Sport"] == "NCAAF" and r["State"].startswith("⏸") for r in SO.table(status={}))


def test_pickem_slip_legs_are_priced_at_what_the_entry_needs():
    import pickem_slip as PS
    slip = [{"player": "A", "side": "More", "app_line": 4.5, "market": "Assists", "chance": 0.6, "sport": "NBA",
             "game": "X @ Y"}, {"player": "B", "side": "Less", "app_line": 20.5, "market": "Points", "chance": 0.62,
                                "sport": "NBA", "game": "Q @ R"}]
    its = PS.coach_items(slip, "prizepicks", 2)
    assert its[0]["side"] == "Over" and its[1]["side"] == "Under"
    assert its[0]["price"] == PS.prob_to_american((1 / 3.0) ** 0.5)          # 2-pick Power 3x: 57.7% each


def test_a_paused_rule_keeps_its_sports_picks_on_the_strongest_list():
    import shutoff as SO
    assert not SO.is_off("NCAAF", "Rush Yards", "lock", day="2026-11-29", status={}, manual=False)
