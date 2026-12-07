"""
test_ncaaf_data.py — offline tests for ncaaf_data.py (no network, no real CFBD key).

_get is mocked at the module level throughout, the same pattern test_odds.py already uses for
odds_api.fetch_events/fetch_event_props. Two response-shape variants (snake_case and camelCase)
are tested for every parser on purpose -- ncaaf_data.py's own docstring is explicit that which
convention CFBD's raw REST API actually uses is unconfirmed until a real refresh run, so both
paths need real coverage, not just the one that happens to match the published docs' Pydantic
field names.
"""

import os
import tempfile
from unittest.mock import patch

import ncaaf_data as ND


def test_refresh_rosters_snake_case():
    fake = [{"id": "r1", "first_name": "Jane", "last_name": "Doe", "team": "Ohio State",
            "position": "QB", "year": 3, "jersey": 7, "height": 74.0, "weight": 215}]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "roster.csv")
        with patch.object(ND, "_get", return_value=fake):
            ND.refresh_rosters(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_rosters(out)
    assert len(rows) == 1
    assert rows[0]["name"] == "Jane Doe"
    assert rows[0]["team"] == "Ohio State"
    print("✓ refresh_rosters parses snake_case fields and builds a combined display name")


def test_refresh_rosters_camel_case():
    fake = [{"id": "r2", "firstName": "John", "lastName": "Smith", "team": "Georgia",
            "position": "RB", "year": 2, "jersey": 21, "height": 71.0, "weight": 205}]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "roster.csv")
        with patch.object(ND, "_get", return_value=fake):
            ND.refresh_rosters(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_rosters(out)
    assert len(rows) == 1
    assert rows[0]["name"] == "John Smith"
    print("✓ refresh_rosters also handles camelCase fields (unconfirmed which convention the "
         "real raw API uses -- both are covered)")


def test_refresh_player_season_stats_pivots_long_format_to_wide():
    # The core, real risk this module exists to handle: CFBD returns one row per
    # (player, category, stat_type), not one row per player. This must pivot correctly.
    fake = [
        {"season": 2026, "player_id": "12345", "player": "Jane Doe", "position": "QB",
         "team": "Ohio State", "conference": "Big Ten", "category": "passing",
         "stat_type": "YDS", "stat": "3245"},
        {"season": 2026, "player_id": "12345", "player": "Jane Doe", "position": "QB",
         "team": "Ohio State", "conference": "Big Ten", "category": "passing",
         "stat_type": "TD", "stat": "28"},
        {"season": 2026, "player_id": "999", "player": "John Smith", "position": "RB",
         "team": "Georgia", "conference": "SEC", "category": "rushing",
         "stat_type": "YDS", "stat": "1120"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "stats.csv")
        with patch.object(ND, "_get", return_value=fake):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_player_stats(out)

    assert len(rows) == 2   # two distinct players, not three rows
    jane = next(r for r in rows if r["player"] == "Jane Doe")
    assert jane["passing_YDS"] == 3245
    assert jane["passing_TD"] == 28
    john = next(r for r in rows if r["player"] == "John Smith")
    assert john["rushing_YDS"] == 1120
    print("✓ refresh_player_season_stats correctly pivots CFBD's long-format rows into one row "
         "per player with a column per (category, stat_type)")


def test_refresh_player_season_stats_camel_case_and_string_stat_value():
    # camelCase field names AND confirms the stat value (a STRING per CFBD's own schema) gets
    # cast to numeric, not left as text.
    fake = [{"season": 2026, "playerId": "1", "player": "X", "position": "QB", "team": "T",
            "conference": "C", "category": "passing", "statType": "YDS", "stat": "2500"}]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "stats.csv")
        with patch.object(ND, "_get", return_value=fake):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_player_stats(out)
    assert rows[0]["passing_YDS"] == 2500
    assert isinstance(rows[0]["passing_YDS"], (int, float))
    print("✓ handles camelCase field names and casts the string stat value to numeric")


def test_refresh_player_season_stats_empty_response():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "stats.csv")
        with patch.object(ND, "_get", return_value=[]):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_player_stats(out)
    assert rows == []
    print("✓ an empty response writes an empty, still-loadable cache instead of crashing")


def test_refresh_schedule_camel_case():
    fake = [{"id": 1, "season": 2026, "week": 1, "startDate": "2026-08-29T19:30:00.000Z",
            "startTimeTBD": False, "completed": False, "neutralSite": True,
            "venue": "Aviva Stadium", "homeId": 1, "homeTeam": "North Carolina",
            "homeConference": "ACC", "homePoints": None,
            "awayId": 2, "awayTeam": "TCU", "awayConference": "Big 12", "awayPoints": None}]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "sched.csv")
        with patch.object(ND, "_get", return_value=fake):
            ND.refresh_schedule([2026], "FAKE_KEY", out_path=out)
        rows = ND.load_schedule(out)
    assert len(rows) == 1
    assert rows[0]["home_team"] == "North Carolina" and rows[0]["away_team"] == "TCU"
    assert rows[0]["neutral_site"] is True
    assert rows[0]["week"] == 1
    print("✓ refresh_schedule parses camelCase game fields correctly")


def test_refresh_schedule_merges_multiple_years_into_one_cache():
    # Regression guard for a real, live-confirmed bug: refresh_schedule used to accept only a
    # single year, but roster/player-stats can fall back to year-1 while the schedule stays on
    # the target year -- ncaaf_engine._team_games_played_for_stats_season then needs the
    # FALLBACK year's own schedule too (to count its real completed games), and it simply didn't
    # exist. Confirmed live: a real refresh_ncaaf.py run showed a real 2026 schedule alongside
    # 2025-fallback stats, and Best Bets showed zero plays for every date tried. This is the fix:
    # one call per requested year, merged into a single cache get_schedule(season) can filter.
    fake_2026 = [{"id": 1, "season": 2026, "week": 1, "home_team": "A", "away_team": "B"}]
    fake_2025 = [{"id": 2, "season": 2025, "week": 6, "home_team": "C", "away_team": "D"}]
    calls = []

    def fake_get(path, params, api_key):
        calls.append(params["year"])
        return fake_2026 if params["year"] == 2026 else fake_2025

    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "sched.csv")
        with patch.object(ND, "_get", side_effect=fake_get):
            ND.refresh_schedule([2026, 2025], "FAKE_KEY", out_path=out)
        rows = ND.load_schedule(out)

    assert calls == [2026, 2025]   # one call per requested year
    assert len(rows) == 2
    seasons = {r["season"] for r in rows}
    assert seasons == {2026, 2025}   # both years present in the merged cache, not just one
    print("✓ refresh_schedule pulls and merges multiple years into one cache, so "
         "get_schedule(fallback_year) can find real games instead of coming back empty")


def test_refresh_player_game_stats_parses_nested_structure_and_tracks_opponent():
    # This function existed with only manual bash verification, never real pytest coverage --
    # closing that gap now, including the opponent_team field (derived from the OTHER team
    # already present in the same game's raw teams list, no extra call needed).
    fake_response = [{
        "id": 12345,
        "teams": [
            {"school": "Ohio State", "categories": [{"name": "passing", "types": [
                {"name": "YDS", "athletes": [{"id": "p1", "name": "Star QB", "stat": "312"}]},
                {"name": "TD", "athletes": [{"id": "p1", "name": "Star QB", "stat": "3"}]},
            ]}]},
            {"school": "Texas", "categories": [{"name": "passing", "types": [
                {"name": "YDS", "athletes": [{"id": "p2", "name": "Other QB", "stat": "250"}]},
            ]}]},
        ],
    }]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        with patch.object(ND, "_get", return_value=fake_response):
            ND.refresh_player_game_stats(2025, "FAKE_KEY", completed_weeks=[6], out_path=out)
        rows = ND.load_player_game_stats(out)

    assert len(rows) == 2
    osu = next(r for r in rows if r["player"] == "Star QB")
    tex = next(r for r in rows if r["player"] == "Other QB")
    assert osu["team"] == "Ohio State" and osu["opponent_team"] == "Texas"
    assert osu["passing_YDS"] == 312 and osu["passing_TD"] == 3
    assert tex["team"] == "Texas" and tex["opponent_team"] == "Ohio State"
    assert osu["week"] == 6 and osu["game_id"] == 12345
    print("✓ refresh_player_game_stats parses the nested structure correctly and tracks each "
         "player's real opponent for that game")


def test_refresh_player_game_stats_uses_multiple_key_name_fallbacks():
    # The two deepest models (PlayerGameTypes, PlayerGameAthletes) resisted full documentation
    # confirmation -- this locks in that the defensive multi-key-name lookups actually work,
    # not just that the happy path does.
    fake_response = [{
        "id": 1,
        "teams": [
            {"school": "A", "categories": [{"name": "rushing", "types": [
                {"type": "YDS", "athletes": [{"athleteId": "p9", "player": "Alt Keys", "value": "88"}]},
            ]}]},
            {"school": "B", "categories": []},
        ],
    }]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        with patch.object(ND, "_get", return_value=fake_response):
            ND.refresh_player_game_stats(2025, "FAKE_KEY", completed_weeks=[1], out_path=out)
        rows = ND.load_player_game_stats(out)
    assert len(rows) == 1
    assert rows[0]["player_id"] == "p9" and rows[0]["player"] == "Alt Keys"
    assert rows[0]["rushing_YDS"] == 88
    print("✓ refresh_player_game_stats' defensive key-name fallbacks (type/athleteId/value) work, "
         "not just the primary name/id/stat keys")


def test_refresh_player_game_stats_empty_completed_weeks_writes_empty_cache():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        ND.refresh_player_game_stats(2025, "FAKE_KEY", completed_weeks=[], out_path=out)
        rows = ND.load_player_game_stats(out)
    assert rows == []
    print("✓ refresh_player_game_stats writes a loadable empty cache when there are no "
         "completed weeks to pull (no API calls made, no crash)")


def test_resolve_week_finds_upcoming_and_falls_back_to_last_week():
    schedule = [
        {"week": 1, "start_date": "2026-08-29T19:30:00Z"},
        {"week": 2, "start_date": "2026-09-05T19:30:00Z"},
        {"week": 3, "start_date": "2026-09-12T19:30:00Z"},
    ]
    # A date before week 1 -> resolves to week 1 (the next upcoming week)
    assert ND.resolve_week("2026-08-20", schedule=schedule) == 1
    # A date between week 1 and week 2 -> resolves to week 2 (the next upcoming)
    assert ND.resolve_week("2026-08-30", schedule=schedule) == 2
    # A date past every game in the schedule -> falls back to the LAST week, same fallback
    # nfl_engine.py's own _resolve_week uses, not None (a date picker landing on an off day
    # shouldn't leave the page with nothing to show).
    assert ND.resolve_week("2026-12-01", schedule=schedule) == 3
    print("✓ resolve_week finds the next upcoming week and falls back to the season's last week")


def test_resolve_week_empty_schedule_returns_none():
    assert ND.resolve_week("2026-08-29", schedule=[]) is None
    print("✓ resolve_week returns None (not a crash) for an empty schedule")


def test_get_raises_cfbd_error_on_401():
    import requests as _requests

    class _FakeResp:
        status_code = 401
        text = "unauthorized"

    with patch.object(_requests, "get", return_value=_FakeResp()):
        try:
            ND._get("/roster", {"year": 2026}, "BAD_KEY")
            assert False, "expected CFBDError"
        except ND.CFBDError as e:
            assert "401" in str(e)
    print("✓ _get raises a clear CFBDError on 401 (bad/missing key), matching odds_api.py's "
         "own error-handling convention")


def test_get_retries_a_read_timeout_and_succeeds_on_a_later_attempt():
    # Regression for a real, confirmed failure: a GitHub Actions run against the real CFBD API
    # hit a single requests.exceptions.ReadTimeout and failed the whole player-season-stats
    # refresh (refresh_ncaaf.py treats that pull as fatal on purpose). _get now retries a
    # network-level failure instead of raising on the first one.
    import requests as _requests

    class _FakeResp:
        status_code = 200
        text = "ok"

        @staticmethod
        def json():
            return [{"ok": True}]

    calls = {"n": 0}

    def _flaky_get(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] < 3:
            raise _requests.exceptions.ReadTimeout("read timeout=30")
        return _FakeResp()

    with patch.object(_requests, "get", side_effect=_flaky_get), \
         patch.object(ND.time, "sleep", return_value=None) as fake_sleep:
        result = ND._get("/stats/player/season", {"year": 2026}, "FAKE_KEY")

    assert result == [{"ok": True}]
    assert calls["n"] == 3
    assert fake_sleep.call_count == 2
    print("✓ _get retries a ReadTimeout (2 failures) and succeeds on the 3rd attempt, without "
         "actually sleeping in the test")


def test_get_raises_cfbd_error_after_exhausting_all_retries_on_repeated_timeout():
    import requests as _requests

    def _always_times_out(*args, **kwargs):
        raise _requests.exceptions.ReadTimeout("read timeout=30")

    with patch.object(_requests, "get", side_effect=_always_times_out), \
         patch.object(ND.time, "sleep", return_value=None) as fake_sleep:
        try:
            ND._get("/stats/player/season", {"year": 2026}, "FAKE_KEY")
            assert False, "expected CFBDError"
        except ND.CFBDError as e:
            assert "network error" in str(e) and "timeout" in str(e).lower()

    assert fake_sleep.call_count == 2  # 3 total attempts, backoff sleeps between them only
    print("✓ _get gives up and raises a clear CFBDError after exhausting retries on a "
         "persistent timeout (not an infinite or unbounded retry loop)")


def test_get_does_not_retry_a_real_http_error_response_like_401_or_429():
    # A 401/429 is a real response from CFBD, not a network failure -- retrying won't fix a bad
    # key or exhausted quota, so these must still raise immediately, unretried, exactly as
    # before this change (see test_get_raises_cfbd_error_on_401 above for the 401 case already
    # covered; this confirms the retry logic didn't change that fast-fail path or add a sleep).
    import requests as _requests

    class _FakeResp:
        status_code = 429
        text = "out of quota"

    calls = {"n": 0}

    def _rate_limited(*args, **kwargs):
        calls["n"] += 1
        return _FakeResp()

    with patch.object(_requests, "get", side_effect=_rate_limited), \
         patch.object(ND.time, "sleep", return_value=None) as fake_sleep:
        try:
            ND._get("/roster", {"year": 2026}, "FAKE_KEY")
            assert False, "expected CFBDError"
        except ND.CFBDError as e:
            assert "429" in str(e)

    assert calls["n"] == 1
    assert fake_sleep.call_count == 0
    print("✓ _get does not retry a real 429 response (single attempt, no sleep, same as before)")


def test_load_rosters_handles_a_genuinely_empty_api_response_without_crashing():
    # Regression guard for a real, live-confirmed crash: a GitHub Actions run against the real
    # CFBD API returned 0 roster rows for 2026 (a month before the season -- rosters likely
    # aren't posted yet, see refresh_ncaaf.py's own diagnostic for that). pd.DataFrame([]) (zero
    # rows) has NO COLUMNS at all, not just zero rows, so it writes an essentially blank CSV --
    # and pd.read_csv on that raised pandas.errors.EmptyDataError: "No columns to parse from
    # file", crashing the whole refresh job instead of just reporting 0 players cached.
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "roster.csv")
        with patch.object(ND, "_get", return_value=[]):
            ND.refresh_rosters(2026, "FAKE_KEY", out_path=out)
        result = ND.load_rosters(out)   # must not raise
    assert result == []
    print("✓ load_rosters returns [] instead of crashing on a genuinely empty API response, "
         "reproducing the exact real failure from a live workflow run")


def test_load_player_stats_and_load_schedule_also_handle_empty_responses():
    with tempfile.TemporaryDirectory() as tmp:
        stats_out = os.path.join(tmp, "stats.csv")
        sched_out = os.path.join(tmp, "sched.csv")
        with patch.object(ND, "_get", return_value=[]):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=stats_out)
            ND.refresh_schedule([2026], "FAKE_KEY", out_path=sched_out)
        assert ND.load_player_stats(stats_out) == []
        assert ND.load_schedule(sched_out) == []
    print("✓ load_player_stats and load_schedule are equally robust to an empty API response")


def test_refresh_rosters_falls_back_to_prior_year_when_current_year_is_empty():
    # Regression guard for a real production bug: GET /roster?year=2026 returned 0 players on a
    # live run (confirmed via a real GitHub Actions log, not theoretical) -- weeks before the
    # 2026 season's own Week 0 kickoff. The endpoint call itself succeeded (no 401/429), it's
    # just that a not-yet-started season's roster genuinely isn't populated yet. Falls back to
    # year-1 and clearly logs it as a fallback, rather than caching nothing (which crashed
    # load_rosters downstream with EmptyDataError before this fix existed at all).
    fake_2025 = [{"id": "r1", "first_name": "Jane", "last_name": "Doe", "team": "Ohio State",
                 "position": "QB", "year": 3, "jersey": 7, "height": 74.0, "weight": 215}]
    calls = []

    def fake_get(path, params, api_key):
        calls.append(params["year"])
        return [] if params["year"] == 2026 else fake_2025

    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "roster.csv")
        with patch.object(ND, "_get", side_effect=fake_get):
            ND.refresh_rosters(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_rosters(out)

    assert calls == [2026, 2025]   # tried the requested year first, THEN fell back
    assert len(rows) == 1 and rows[0]["name"] == "Jane Doe"
    print("✓ refresh_rosters falls back to year-1 when the requested year's roster is empty, "
         "exactly reproducing and fixing the real GET /roster?year=2026 -> 0 players failure")


def test_refresh_rosters_stays_on_requested_year_when_it_has_real_data():
    # The fallback must not trigger when the requested year DOES have data -- a real, non-empty
    # roster should never be silently swapped for last year's.
    fake_2026 = [{"id": "r2", "first_name": "New", "last_name": "Guy", "team": "Georgia",
                 "position": "RB", "year": 1, "jersey": 1, "height": 70.0, "weight": 190}]
    calls = []

    def fake_get(path, params, api_key):
        calls.append(params["year"])
        return fake_2026

    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "roster.csv")
        with patch.object(ND, "_get", side_effect=fake_get):
            ND.refresh_rosters(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_rosters(out)

    assert calls == [2026]   # only ONE call -- no unnecessary fallback attempt
    assert rows[0]["name"] == "New Guy"
    print("✓ refresh_rosters does not fall back when the requested year already has real data")


def test_refresh_player_season_stats_year_1_still_contributes_when_year_is_empty():
    # RENAMED AND REWRITTEN, not just re-verified: the OLD conditional "only fetch year-1 if
    # year returned zero rows" logic is gone entirely, replaced by "always fetch both, always
    # keep both" -- this test now confirms the specific case that logic still needs to handle
    # correctly: when the target year genuinely has 0 rows, the prior year's real rows must
    # still make it into the combined output, not get lost.
    fake_2025 = [{"season": 2025, "player_id": "1", "player": "X", "position": "QB", "team": "T",
                 "conference": "C", "category": "passing", "stat_type": "YDS", "stat": "3000"}]
    calls = []

    def fake_get(path, params, api_key):
        calls.append(params["year"])
        return [] if params["year"] == 2026 else fake_2025

    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "stats.csv")
        with patch.object(ND, "_get", side_effect=fake_get):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_player_stats(out)

    assert calls == [2026, 2025]
    assert len(rows) == 1 and rows[0]["passing_YDS"] == 3000
    print("✓ refresh_player_season_stats still surfaces year-1's real rows when the target year genuinely has none")


def test_refresh_player_season_stats_always_fetches_both_years_even_when_target_has_real_data():
    # THE real, direct regression guard for the actual live bug this whole rewrite exists to
    # fix: confirms BOTH years are fetched even when the target year ALREADY has real, non-empty
    # data -- the old code would have stopped after year alone here, exactly the gap that let a
    # real, live pull return 1,082 real rows for the wrong 37 teams and silently never even try
    # year-1 for the 138 real FBS teams missing from it.
    fake_2026 = [{"season": 2026, "player_id": "1", "player": "FCS Player", "position": "QB",
                 "team": "Elon", "conference": "CAA", "category": "passing", "stat_type": "YDS", "stat": "500"}]
    fake_2025 = [{"season": 2025, "player_id": "2", "player": "FBS Player", "position": "QB",
                 "team": "Alabama", "conference": "SEC", "category": "passing", "stat_type": "YDS", "stat": "3500"}]
    calls = []

    def fake_get(path, params, api_key):
        calls.append(params["year"])
        return fake_2026 if params["year"] == 2026 else fake_2025

    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "stats.csv")
        with patch.object(ND, "_get", side_effect=fake_get):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_player_stats(out)

    assert calls == [2026, 2025], (
        "year-1 must genuinely be fetched even though year already returned real, non-empty "
        "data -- this is the actual real-world bug this rewrite fixes")
    assert len(rows) == 2   # both years' real rows present, neither dropped
    seasons_present = {r["season"] for r in rows}
    assert seasons_present == {2026, 2025}
    print("✓ refresh_player_season_stats genuinely fetches AND KEEPS both years even when the target year already has real data -- the actual fix for the live FCS/FBS team-coverage gap")


def test_refresh_player_season_stats_keeps_a_returning_players_two_seasons_separate():
    # A REAL edge case worth its own direct test: the same real player (same player_id) has a
    # real row in BOTH years -- confirms the (player_id, season) composite key genuinely keeps
    # both, rather than the old single-player_id dedup silently collapsing them into one.
    fake_2026 = [{"season": 2026, "player_id": "99", "player": "Returning Player", "position": "QB",
                 "team": "Georgia", "conference": "SEC", "category": "passing", "stat_type": "YDS", "stat": "400"}]
    fake_2025 = [{"season": 2025, "player_id": "99", "player": "Returning Player", "position": "QB",
                 "team": "Georgia", "conference": "SEC", "category": "passing", "stat_type": "YDS", "stat": "3200"}]

    def fake_get(path, params, api_key):
        return fake_2026 if params["year"] == 2026 else fake_2025

    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "stats.csv")
        with patch.object(ND, "_get", side_effect=fake_get):
            ND.refresh_player_season_stats(2026, "FAKE_KEY", out_path=out)
        rows = ND.load_player_stats(out)

    assert len(rows) == 2, "the same real player_id in two different real seasons must produce two rows, not one collapsed row"
    by_season = {r["season"]: r for r in rows}
    assert by_season[2026]["passing_YDS"] == 400
    assert by_season[2025]["passing_YDS"] == 3200
    print("✓ refresh_player_season_stats keeps a real returning player's two distinct season rows separate, not silently collapsed into one")


# ============================================================================ Performance fix
# BUILT DIRECTLY ON REQUEST, fixing a real, severe, live-confirmed performance bug -- a real
# user report of NCAAF Matchup Lab/QB Lab hanging for HOURS. Traced directly, not guessed:
# every load_* function in this module re-read its own CSV from disk on every single call, and
# ncaaf_engine.build_slate calls player_recent_games (which reads this module's per-game cache)
# once per player, for every team, for every game -- tens of thousands of redundant re-reads of
# the same, unchanged file. Measured directly against a realistically-sized cache before this
# fix: roughly 50 MINUTES for one slate, from this single function alone.

def test_cached_read_records_reuses_data_when_file_unchanged():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "test.csv")
        import pandas as pd
        pd.DataFrame([{"a": 1}]).to_csv(path, index=False)
        first = ND._cached_read_records(path)
        second = ND._cached_read_records(path)
        assert first is second, (
            "two calls against the SAME, unchanged file must return the exact same object "
            "(genuinely reused from cache), not two separately-parsed copies")
    print("✓ _cached_read_records genuinely reuses the same object across calls when the file hasn't changed")


def test_cached_read_records_detects_a_real_file_change():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "test.csv")
        import pandas as pd
        import time as _time
        pd.DataFrame([{"a": 1}]).to_csv(path, index=False)
        first = ND._cached_read_records(path)
        _time.sleep(0.01)   # ensure a real, distinct mtime -- some filesystems have coarse resolution
        pd.DataFrame([{"a": 1}, {"a": 2}]).to_csv(path, index=False)
        second = ND._cached_read_records(path)
        assert len(first) == 1
        assert len(second) == 2, (
            "a real, genuine change to the underlying file must be detected and re-read -- "
            "a cache that can never invalidate would risk silently serving stale data forever")
    print("✓ _cached_read_records correctly detects a real file change via mtime and re-reads, not silently stale forever")


def test_cached_read_records_honestly_empty_for_missing_file():
    assert ND._cached_read_records("/nonexistent/path/does/not/exist.csv") == []
    print("✓ _cached_read_records honestly returns [] for a genuinely missing file, not an error")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for t in tests:
        try:
            t(); print(f"PASS  {t.__name__}"); passed += 1
        except AssertionError as e:
            print(f"FAIL  {t.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            print(f"ERROR {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(tests)} tests passed")


# ----------------------------------------------------------------- per-game cache: live-confirmed bugs (2026-09-19)
def _cfbd_v2_game(game_id, home, away, home_qb_id, away_qb_id):
    """/games/players in CFBD's CURRENT shape: the team name is under "team" (NOT "school") and
    athlete ids are STRINGS."""
    def team(name, aid, pname, yds):
        return {"team": name, "categories": [{"name": "passing", "types": [
            {"name": "YDS", "athletes": [{"id": aid, "name": pname, "stat": str(yds)}]}]}]}
    return {"id": game_id, "teams": [team(home, home_qb_id, f"{home} QB", 300),
                                     team(away, away_qb_id, f"{away} QB", 150)]}


def test_per_game_stats_read_team_name_from_the_current_api_key_team_not_only_school():
    # REAL BUG: the real, committed cache had team AND opponent_team empty on 100% of 425k rows,
    # because the parser only read "school" and CFBD's current API says "team". Result: every
    # get_team_allowed_stats lookup found 0 rows, every NCAAF matchup factor was 1.00x, and
    # "Opp Allows" showed None everywhere.
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        with patch.object(ND, "_get", return_value=[_cfbd_v2_game(1, "Oregon State", "Montana", "111", "222")]):
            ND.refresh_player_game_stats(2026, "K", completed_weeks=[1], out_path=out)
        rows = ND.load_player_game_stats(out)
    osu = next(r for r in rows if r["player"] == "Oregon State QB")
    assert osu["team"] == "Oregon State" and osu["opponent_team"] == "Montana"
    mt = next(r for r in rows if r["player"] == "Montana QB")
    assert mt["team"] == "Montana" and mt["opponent_team"] == "Oregon State"


def test_per_game_stats_refresh_twice_does_not_duplicate_rows_when_api_ids_are_strings():
    # REAL BUG: API athlete ids are strings ("111"); the cache reads them back as ints (111). The
    # merge compared raw tuples, never matched, never replaced anything, and APPENDED the whole
    # week every run: 112k unique player-games grew to 425k rows (up to 21 copies each, 47 MB).
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        for _ in range(3):   # three "daily runs"
            with patch.object(ND, "_get", return_value=[_cfbd_v2_game(1, "Oregon State", "Montana", "111", "222")]):
                ND.refresh_player_game_stats(2026, "K", completed_weeks=[1], out_path=out)
        rows = ND.load_player_game_stats(out)
    assert len(rows) == 2, f"expected 2 unique player-game rows after 3 identical runs, got {len(rows)}"


def test_per_game_stats_refresh_repairs_an_already_bloated_cache():
    # The live cache is ALREADY bloated. The next run must collapse it, including rows for weeks
    # the run doesn't re-fetch, and replace the old empty-team rows for weeks it does.
    import pandas as pd
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        legacy = pd.DataFrame([
            # week 1 (will be re-fetched): 3 stale copies with NO team/opponent, int ids
            *[{"season": 2026, "game_id": 1, "week": 1, "team": None, "opponent_team": None,
               "player_id": 111, "player": "Oregon State QB", "passing_YDS": 300.0}] * 3,
            # week 9 of 2025 (NOT re-fetched): 4 identical copies -> must collapse to exactly 1
            *[{"season": 2025, "game_id": 9, "week": 9, "team": None, "opponent_team": None,
               "player_id": 999, "player": "Old QB", "passing_YDS": 200.0}] * 4,
        ])
        legacy.to_csv(out, index=False)
        with patch.object(ND, "_get", return_value=[_cfbd_v2_game(1, "Oregon State", "Montana", "111", "222")]):
            ND.refresh_player_game_stats(2026, "K", completed_weeks=[1], out_path=out)
        rows = ND.load_player_game_stats(out)
    keys = [(int(r["game_id"]), int(r["player_id"])) for r in rows]
    assert len(keys) == len(set(keys)), f"duplicates remain: {keys}"
    assert sorted(keys) == [(1, 111), (1, 222), (9, 999)]
    osu = next(r for r in rows if r["player_id"] == 111)
    assert osu["team"] == "Oregon State" and osu["opponent_team"] == "Montana"


def test_seasons_with_opponent_data_ignores_a_season_that_is_present_but_has_no_opponents():
    # The prior-season "already cached, skip" check used mere presence; 2025 was present with
    # opponent_team empty on every row, so it was never re-pulled and stayed unusable.
    nan = float("nan")
    rows = [{"season": 2025, "opponent_team": nan}, {"season": 2025, "opponent_team": None},
            {"season": 2026, "opponent_team": "Texas"}, {"season": nan, "opponent_team": "X"}]
    assert ND.seasons_with_opponent_data(rows) == {2026}
    assert ND.seasons_with_opponent_data([]) == set()


def test_refresh_player_game_stats_splits_completions_and_attempts():
    # Oct 31: CFBD's "C/ATT" ("23/36") used to be stored as text -> NaN -> dropped, so every college QB had
    # 0 attempts and projected 0.0 pass yards. It must land as two numeric columns.
    fake_response = [{"id": 1, "teams": [
        {"school": "Tulane", "categories": [{"name": "passing", "types": [
            {"name": "C/ATT", "athletes": [{"id": "q1", "name": "Conner Harrell", "stat": "23/36"}]},
            {"name": "YDS", "athletes": [{"id": "q1", "name": "Conner Harrell", "stat": "239"}]},
        ]}]},
        {"school": "Charlotte", "categories": []},
    ]}]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "games.csv")
        with patch.object(ND, "_get", return_value=fake_response):
            ND.refresh_player_game_stats(2026, "K", completed_weeks=[9], out_path=out)
        row = ND.load_player_game_stats(out)[0]
    assert row["passing_COMPLETIONS"] == 23 and row["passing_ATT"] == 36 and row["passing_YDS"] == 239


def test_load_rebuilds_missing_attempts_from_yards_per_attempt():
    # Rows cached before the fix have YDS and AVG (yards per attempt) but no ATT: attempts = round(YDS / AVG).
    rows = ND._fill_pass_attempts([
        {"passing_YDS": 239.0, "passing_AVG": 6.6},                         # Harrell: 36
        {"passing_YDS": 319.0, "passing_AVG": 12.8},                        # Lagway: 25
        {"passing_YDS": 150.0, "passing_AVG": 7.5, "passing_ATT": 21.0},    # already present: untouched
        {"passing_YDS": float("nan"), "passing_AVG": float("nan")},         # not a passer
        {"passing_YDS": 0.0, "passing_AVG": 0.0},                           # can't be rebuilt
    ])
    assert [r.get("passing_ATT") for r in rows[:3]] == [36.0, 25.0, 21.0]
    assert rows[3].get("passing_ATT") is None and rows[4].get("passing_ATT") is None


def test_the_pass_attempts_fill_runs_once_per_loaded_list(monkeypatch):
    """Nov 28: build_slate asks for this list once per player; re-filling ~195k rows every time took 20+ minutes."""
    import ncaaf_data as ND
    recs = [{"passing_YDS": 250, "passing_AVG": 10.0}]
    monkeypatch.setattr(ND, "_cached_read_records", lambda p: recs)
    monkeypatch.setattr(ND, "_FILLED_ID", {"id": None})
    calls = []
    real = ND._fill_pass_attempts
    monkeypatch.setattr(ND, "_fill_pass_attempts", lambda r: calls.append(1) or real(r))
    for _ in range(5):
        out = ND.load_player_game_stats()
    assert out[0]["passing_ATT"] == 25.0 and len(calls) == 1


def test_the_refresh_pulls_only_weeks_not_cached_plus_the_latest():
    """Nov 28: re-pulling every week twice a day ran out the CFBD monthly quota."""
    import refresh_ncaaf as R
    cached = [{"season": 2026, "week": w} for w in (1, 2, 3)] + [{"season": 2025, "week": 4}]
    assert R.weeks_to_fetch([1, 2, 3, 4, 5], cached, 2026) == [4, 5]          # 4 is only cached for 2025
    assert R.weeks_to_fetch([1, 2, 3], cached, 2026) == [3]                   # nothing new: just the latest again
    assert R.weeks_to_fetch([1, 2], [], 2026) == [1, 2]
    assert R.weeks_to_fetch([], cached, 2026) == []


def test_out_of_quota_skips_green_but_other_failures_still_fail(monkeypatch):
    """Dec 7: a spent monthly CFBD quota keeps the caches and exits 0; a bad key or outage still exits 1."""
    import refresh_ncaaf as R
    monkeypatch.setenv("CFBD_API_KEY", "x")
    monkeypatch.setattr(R.sys, "argv", ["refresh_ncaaf.py"])
    assert R.out_of_quota(ND.CFBDError("429 — out of CFBD quota for this period."))
    assert not R.out_of_quota(ND.CFBDError("401 Unauthorized — check CFBD_API_KEY."))
    assert not R.out_of_quota(RuntimeError("429"))

    def quota(*a, **k):
        raise ND.CFBDError("429 — out of CFBD quota for this period.")
    monkeypatch.setattr(ND, "refresh_rosters", quota)
    assert R.main() == 0

    def outage(*a, **k):
        raise ND.CFBDError("network error: timed out")
    monkeypatch.setattr(ND, "refresh_rosters", outage)
    assert R.main() == 1
