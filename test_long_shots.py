import long_shots as LS


def test_honest_shrinks_the_overconfident_middle_and_lifts_the_far_tail():
    assert round(LS.honest(0.25, "Points"), 4) == round(0.25 * 0.65, 4)
    assert LS.honest(0.03, "Assists") > 0.03
    assert LS.honest(0.25, "Pts+Reb+Ast") == LS.honest(0.25, "PRA")


def test_finder_values_an_alt_rung_like_fears_8_plus():
    reads = {(1, "player_assists"): {"player": "Jeremiah Fears", "market": "Assists", "projection": 6.0,
                                    "values": [5, 7, 6, 8, 4, 6, 7], "dist": "count", "line": 4.5, "game": "NO @ GS"}}
    quotes = [{"market": "player_assists_alternate", "name": "Over", "description": "Jeremiah Fears", "point": 7.5,
               "price": 1500.0},
              {"market": "player_assists_alternate", "name": "Over", "description": "Jeremiah Fears", "point": 5.5,
               "price": 499.0}]
    rows = LS.finder(reads, quotes, lambda s: s.lower(), lambda proj, vals, line, dist, *f: {7.5: 0.22, 5.5: 0.55}[line])
    assert [r["Bet"] for r in rows][0] in ("8+ Assists", "6+ Assists")
    eight = next(r for r in rows if r["Bet"] == "8+ Assists")
    assert eight["Honest chance"] < 0.22 and eight["EV per $1"] > 0.5 and eight["EV before record"] > 1.0
    assert eight["Honest chance"] < eight["Before record"] and round(eight["Book says"], 4) == round(100 / 1600, 4)


def test_fit_reproduces_the_saved_main_line_chance():
    import props_engine as PE
    snap = {"market": "Assists", "projection": 5.98, "line": 4.5, "p_model": 0.70}
    f = LS.fit(snap)
    assert abs(PE.count_sf(5.98, f["spread"], 5) - 0.70) < 0.01
    pts = LS.fit({"market": "Points", "projection": 22.0, "line": 19.5, "p_model": 0.65})
    assert abs(LS.rung_raw(pts, 20) - 0.65) < 0.01


def test_lookback_rungs_above_the_line_with_result_and_saved_price():
    s = {"player": "Jeremiah Fears", "market": "Assists", "projection": 5.98, "line": 4.5, "p_model": 0.70,
         "game": "NO @ GS", "actual": 8, "ts": "1"}
    old = dict(s, projection=3.0, ts="0")                       # an earlier snapshot of the same prop is ignored
    q = [{"market": "player_assists_alternate", "name": "Over", "description": "Jeremiah Fears", "point": 7.5,
          "price": 1500}]
    rows = LS.lookback([old, s], q)
    bets = [r["Bet"] for r in rows]
    assert "6+ Assists" in bets and "8+ Assists" in bets and "5+ Assists" not in bets
    eight = next(r for r in rows if r["Bet"] == "8+ Assists")
    assert eight["Hit"] == "✅" and eight["Price"] == 1500 and eight["EV per $1"] > 1 and eight["Fair price"] < 1500
    assert rows[0]["Hit"] == "✅"                               # hits first, longest shots first
    summ = LS.night_summary(rows)
    assert summ["rungs"] == len(rows) and summ["hits"] == 2


def test_lookback_without_a_result_is_pending():
    rows = LS.lookback([{"player": "A", "market": "Points", "projection": 20.0, "line": 18.5, "p_model": 0.6,
                         "game": "X @ Y", "actual": None}])
    assert rows and all(r["Hit"] is None for r in rows) and LS.night_summary(rows)["rungs"] == 0


def test_finder_reads_nfl_alternate_rush_yards():
    import long_shots as LS
    import props_engine as PE
    reads = {("p1", "player_rush_yds"): {"player": "Bijan Robinson", "market": "Rush Yards", "projection": 88.0,
                                          "values": [70, 95, 110, 60, 88, 102, 79, 91], "line": 79.5, "game": "A @ B",
                                          "dist": "normal", "sd_floor": (0.45, 8.0)}}
    quotes = [{"market": "player_rush_yds_alternate", "name": "Over", "point": 99.5, "price": 260,
               "description": "Bijan Robinson"},
              {"market": "player_points_alternate", "name": "Over", "point": 9.5, "price": 200,
               "description": "Bijan Robinson"}]
    rows = LS.finder(reads, quotes, PE.norm_name, PE.prob_over, sport="NFL")
    assert len(rows) == 1 and rows[0]["Bet"] == "100+ Rush Yards" and rows[0]["line"] == 99.5
    assert LS.finder(reads, quotes, PE.norm_name, PE.prob_over) == []        # NBA map: no NFL markets


def test_long_shot_rows_log_to_the_bet_log():
    import long_shots as LS
    import props_engine as PE
    import todays_best as TB
    reads = {("p1", "player_rush_yds"): {"player": "Brian Robinson", "market": "Rush Yards", "projection": 70.0,
                                          "values": [70, 95, 60, 88, 52, 79, 91], "line": 59.5, "game": "WAS @ NYG",
                                          "dist": "normal", "sd_floor": (0.45, 8.0), "player_id": "9"}}
    quotes = [{"market": "player_rush_yds_alternate", "name": "Over", "point": 99.5, "price": 900,
               "description": "Brian Robinson"}]
    r = LS.finder(reads, quotes, PE.norm_name, PE.prob_over, sport="NFL")[0]
    assert r["sport"] == "NFL" and r["pick"] == "Brian Robinson 100+ Rush Yards"
    rows = TB.bet_rows([r], 1.0, True, "long-shot", "2026-11-12")
    assert rows and rows[0]["sport"] == "NFL" and rows[0]["line"] == 99.5 and rows[0]["side"] == "Over"


def test_anytime_td_yes_quote_is_the_one_touchdown_rung():
    import long_shots as LS
    import props_engine as PE
    reads = {(1, "player_anytime_td"): {"player": "Tight End", "market": "Anytime TD", "projection": 0.32,
                                        "values": [0, 1, 0, 0, 1, 0, 0, 0], "dist": "count", "line": 0.5,
                                        "game": "A @ B", "sd_floor": (0.45, 8.0)}}
    quotes = [{"market": "player_anytime_td", "name": "Yes", "description": "Tight End", "point": None, "price": 450},
              {"market": "player_anytime_td", "name": "No", "description": "Tight End", "point": None, "price": -800}]
    rows = LS.finder(reads, quotes, PE.norm_name, PE.prob_over, sport="NFL")
    assert len(rows) == 1
    r = rows[0]
    assert r["Bet"] == "Anytime TD" and r["_n"] == 1.0 and r["line"] == 0.5 and r["side"] == "Over"
    assert r["pick"] == "Tight End Anytime TD" and 0 < r["Honest chance"] < 1


def test_anytime_td_grades_as_one_plus():
    import long_shots_scan as LSS
    assert LSS._rung({"Bet": "Anytime TD", "Market": "Anytime TD"}) == 1.0
    assert LSS._rung({"Bet": "8+ Assists", "Market": "Assists"}) == 8.0
    import long_shots as LS
    assert "player_anytime_td" in LS.SPORTS["NFL"]["alt"] and "player_anytime_td" in LS.SPORTS["NCAAF"]["alt"]


def test_anytime_td_uses_the_blended_chance_when_lower():
    import long_shots as LS
    import props_engine as PE
    reads = {(1, "player_anytime_td"): {"player": "Tight End", "market": "Anytime TD", "projection": 0.6,
                                        "values": [1, 1, 0, 1, 0, 1, 0, 1], "dist": "count", "line": 0.5,
                                        "game": "A @ B", "p_final": 0.21}}
    quotes = [{"market": "player_anytime_td", "name": "Yes", "description": "Tight End", "point": None, "price": 450}]
    r = LS.finder(reads, quotes, PE.norm_name, PE.prob_over, sport="NFL")[0]
    assert abs(r["Model raw"] - 0.21) < 1e-9



def test_live_cal_nov30():
    import long_shots as LS
    assert abs(LS.live_cal(0.20, "Pass Yards", "NFL") - 0.20 * 0.32) < 1e-9
    assert abs(LS.live_cal(0.10, "Unknown", "NBA") - 0.10 * LS.LIVE_DEFAULT) < 1e-9
    assert LS.live_cal(0.6, "Points", "NBA") == 0.6 and LS.live_cal(None, "Points") is None
    mid = LS.live_cal(0.40, "Points", "NBA")                    # eased halfway back between 30% and 50%
    assert 0.40 * 0.47 < mid < 0.40
