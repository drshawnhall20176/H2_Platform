"""
conftest.py — shared pytest fixtures for the whole test suite.

A REAL, CONFIRMED BUG FIX, not a precaution taken speculatively: while adding caching to
best_bets_data.load_mlb_best_bets_board (a real, deliberate fix for a real, reported slowness --
see that function's own docstring), a real, empirical check found that two EXISTING tests
(test_load_mlb_best_bets_board_full_pipeline_runs_and_blends and test_load_mlb_best_bets_board_
returns_meta_not_just_count) call that function with the exact same real arguments but genuinely
different mocks (one with real bullpen data, one without). Confirmed directly: the second test
was silently receiving the first test's own cached result instead of running its own real mock
setup -- st.cache_data's own in-memory store (confirmed active even outside a real Streamlit
runtime, via its own "No runtime found, using MemoryCacheStorageManager" fallback) persists
across separate test functions within the same pytest process by default, with no built-in
per-test isolation.

This wasn't caught by either test's own assertions before now purely by coincidence -- neither
test happened to assert on the specific field (_bullpen_blended) that differed between their two
mocks. A future test checking that exact field, or any other @st.cache_data-decorated function
tested the same way, would silently get a wrong, stale result with no warning.

Fixed at the root, not per-test: an autouse fixture here clears every real Streamlit cache before
each test runs, so every test's own mocks are guaranteed to produce a real, fresh call -- the
same guarantee a real, separate Streamlit Cloud session would have for two genuinely different
real requests.
"""

import pytest


@pytest.fixture(autouse=True)
def _clear_streamlit_caches():
    """Runs before every single test in the whole suite, no per-test opt-in needed. Clears
    BOTH real Streamlit cache types (cache_data AND cache_resource) -- st.cache_data.clear()
    alone doesn't touch cache_resource, and a future @st.cache_resource-decorated function
    would have the exact same real cross-test pollution risk this fixture exists to prevent."""
    try:
        import streamlit as st
        st.cache_data.clear()
        st.cache_resource.clear()
        import cache_guard as _CG                               # Nov 30: the odds feed's own kept copies too
        _CG.clear_module_caches()
    except Exception:
        # A real, honest fail-soft: if streamlit itself isn't installed in whatever real
        # environment runs this suite, there's no real cache to clear -- never block collection
        # or a real test run over a missing optional dependency.
        pass
    yield


@pytest.fixture(autouse=True)
def _game_money_not_paused(monkeypatch, request):
    """Nov 22: the 💰 college game-line rule is paused in production (money_score.PAUSED); tests of the rule itself
    run it unpaused, and test_money_score checks the pause directly. test_rules fingerprints the real setting."""
    if request.node.fspath.basename == "test_rules.py":
        return
    try:
        import money_score as _MSC
        monkeypatch.setattr(_MSC, "PAUSED", {})
        _MSC._STAGE_CACHE.clear() if hasattr(_MSC, "_STAGE_CACHE") else None
    except Exception:                                           # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _no_live_injury_report(monkeypatch):
    """Nov 25: cards re-check tonight's ESPN injury report; tests never reach the network for it."""
    try:
        import injury_check as IC
        monkeypatch.setattr(IC, "_get_json", lambda sport: {})
        IC._cache.clear()
        IC._full.clear()
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 27: nor for Today's Live-now scoreboards
        import live_now as LNW
        monkeypatch.setattr(LNW, "board", lambda league, day_s: [])
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 26: nor for the cards' news feed
        import news as NW
        monkeypatch.setattr(NW, "_get_json", lambda sport, limit=100: {})
        monkeypatch.setattr(NW, "_get_url", lambda url, params: {})
        NW._cache.clear()
        NW._board.clear()
        NW._story.clear()
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 26: nor for the football cards' weather
        import football_weather as FW
        monkeypatch.setattr(FW, "_card_slate", lambda sport, day: [])
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 26: nor for the cards' league defense tables
        import soft_spots as SS
        monkeypatch.setattr(SS, "load_league", lambda sport, day: {"games": []})
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 26: nor for NFL play-by-play (zones)
        import nfl_zones as NZ
        monkeypatch.setattr(NZ, "_load", lambda season: [])
    except Exception:                                           # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _espn_range_query_on(monkeypatch):
    """Nov 29: the app no longer tries ESPN's date-range query (basketball_engine.RANGE_QUERY = False: it answers 400
    for every range). The existing tests pin the range-then-fallback behaviour with fake fetchers, so they run with
    the attempt on; test_espn_range_off covers the app's setting."""
    try:
        import basketball_engine as _BB
        monkeypatch.setattr(_BB, "RANGE_QUERY", True)
    except Exception:                                           # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _one_sport_pages_open_on_their_sport(monkeypatch, request):
    """Dec 4: All picks and Live open on 🌐 All sports (sport_scope.MULTI_PAGES). The tests written for one sport's
    board set session_state["sport"]; for them that sport is the member's choice (cc_all off), as when a member picks
    it. test_all_sports_views tests the All sports view itself."""
    if request.module.__name__.endswith("test_all_sports_views"):
        return
    from streamlit.testing.v1 import AppTest
    orig = AppTest.from_file.__func__ if hasattr(AppTest.from_file, "__func__") else None
    if orig is None:
        return

    def from_file(cls, script_path, *a, **k):
        at = orig(cls, script_path, *a, **k)
        if any(p in str(script_path) for p in ("Best_Bets.py", "54_Live_Games.py")):
            at.session_state["cc_all"] = False
        return at
    monkeypatch.setattr(AppTest, "from_file", classmethod(from_file))


@pytest.fixture(autouse=True)
def _bet_lane_earned(monkeypatch, request):
    """Dec 6: 🃏 Bet needs the sport's Official record to have earned it (game_previews.lane_earned). Tests of the tag
    logic itself run with the lane earned; test_bet_lane_gate checks the gate directly."""
    if request.node.fspath.basename == "test_bet_lane_gate.py":
        return
    try:
        import game_previews as _GP
        monkeypatch.setattr(_GP, "_FORCE_EARNED", True)
    except Exception:                                           # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _money_unpaused(monkeypatch, request):
    """Dec 6: 💰 Money props are off in production (props_engine.MONEY_PAUSED); tests of the 💰 rule run it on, and
    test_pause_losers checks the pause directly."""
    if request.node.fspath.basename == "test_pause_losers.py":
        return
    try:
        import props_engine as _PE
        monkeypatch.setattr(_PE, "MONEY_PAUSED", False)
    except Exception:                                           # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _plain_streamlit_tables():
    """Dec 8: a test that installs the site's table styling (table_style.install) must not leave it on for the tests
    after it -- the styling now adds a League column, which pages' own table tests don't expect."""
    import streamlit as st
    from streamlit.delta_generator import DeltaGenerator as DG
    saved = {n: (getattr(DG, n), getattr(st, n)) for n in ("dataframe", "data_editor")}
    yield
    for n, (dg_fn, st_fn) in saved.items():
        setattr(DG, n, dg_fn)
        setattr(st, n, st_fn)


@pytest.fixture(autouse=True)
def _no_line_shrink(request, monkeypatch):
    """Dec 8: the per-market shrink toward the line (props_engine.SHRINK) is a fitted calibration layer with its own
    tests (test_shrink_to_line.py). The older tests exercise the lean / news-check mechanics with hand-made
    projections far from the line, so they run without it."""
    if "shrink" in request.node.nodeid:
        return
    import props_engine as _PE
    monkeypatch.setattr(_PE, "SHRINK", {})
