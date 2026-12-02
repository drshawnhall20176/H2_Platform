"""Dec 2 extreme scrub: one lean rule for every page (pick_gate.py)."""
import lanes as LA
import pick_gate as PG


def test_a_side_below_half_is_no_lean():
    assert not PG.lean_ok({"side": "Under", "line": 7.5, "earned": 0.45, "market": "Points"}, "NBA", cold_table={})
    assert not PG.lean_ok({"side": "Over", "line": 7.5, "earned": 0.502, "market": "Points"}, "NBA", cold_table={})
    assert PG.lean_ok({"side": "Over", "line": 7.5, "earned": 0.53, "market": "Points"}, "NBA", cold_table={})


def test_a_pick_against_its_own_projection_is_no_lean():
    # Trey Murphy Under 15.5 with a projection of 19.7 (Dec 2 board)
    r = {"side": "Under", "line": 15.5, "projection": 19.66, "earned": 0.52, "market": "Points"}
    assert PG.against_projection(r) and not PG.lean_ok(r, "NBA", cold_table={})
    assert not PG.against_projection(dict(r, projection=15.9))          # within the margin


def test_cold_markets_are_no_lean_everywhere():
    t = {("Steals", "Under"): {"n": 32, "hit": 0.44, "said": 0.61}}
    r = {"side": "Under", "line": 0.5, "earned": 0.55, "market": "Steals"}
    assert PG.why_not(r, "NBA", cold_table=t).startswith("a cold market")


def test_line_pick_needs_a_real_gap():
    w = {"best": "Army Knights -2.5", "league": "NCAAMB", "_gaps": {"Spread": 0.02}}
    assert not PG.line_pick_ok(w)                                        # ~0.2 pt
    assert PG.line_pick_ok(dict(w, _gaps={"Spread": 0.5}))


def test_pickem_entry_only_at_break_even():
    assert not PG.entry_ok(0.45) and not PG.entry_ok(0.56) and PG.entry_ok(0.61)
    assert not PG.entry_ok(0.61, need=0.62) and PG.pickem_bar(0.577, 0.55) == 0.60


def test_a_losing_lane_stakes_nothing_and_a_lane_never_stakes_past_its_unit():
    losing = {"n": 198, "w": 92, "l": 106, "units": -14.1, "roi": -0.071}
    building = {"n": 26, "w": 14, "l": 12, "units": 0.8, "roi": 0.029}
    assert LA.stake_for("value", losing, 1.0) is None
    assert LA.stake_for("value", building, 1.0) == 0.5 and LA.stake_for("core", building, 0.75) == 0.75


def test_a_deep_loser_passes_before_thirty_picks_and_the_close_never_holds_it():
    import market_guide as MG
    import orders as OR
    rec = {"n": 29, "roi": -0.508, "beat": 19, "lost": 2}
    assert MG.status(rec) == MG.PASS
    call = OR.conductor_call({"kind": "pause", "n": 29, "roi": -0.508, "moved": 21, "beat": 19})
    assert call[0] == "approve"


def test_a_read_the_books_lean_against_is_no_lean():
    r = {"side": "Under", "line": 24.5, "earned": 0.54, "market": "Points", "p_market": 0.46}
    assert PG.why_not(r, "NBA", cold_table={}) == "the books lean the other way"
    assert PG.lean_ok(dict(r, p_market=0.51), "NBA", cold_table={})
    assert PG.lean_ok(dict(r, p_market=0.40, pickem_only=True), "NBA", cold_table={})   # no book behind a pick'em line


def test_football_and_college_basketball_props_are_paper_only():
    r = {"side": "Over", "line": 4.5, "earned": 0.58, "market": "Receptions", "p_market": 0.55}
    assert PG.why_not(r, "NFL", cold_table={}).startswith("paper only")
    assert PG.lean_ok(r, "NBA", cold_table={})
    assert PG.lean_ok(dict(r, pickem_only=True), "NCAAMB", cold_table={})
