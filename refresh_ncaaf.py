"""
refresh_ncaaf.py — pull the season's CFBD roster, player season stats, and schedule, and cache
them to disk. Run on a schedule (GitHub Action) or manually. ncaaf_engine.py (not yet built)
reads the cached files and never talks to CFBD directly, the same relationship
matchup_data.py/refresh_matchups.py already have for pitch-level Statcast data.

    python refresh_ncaaf.py            # current season
    python refresh_ncaaf.py 2026       # explicit season

Requires CFBD_API_KEY (env var or Streamlit secret). No extra package beyond `requests` (already
a dependency) -- see ncaaf_data.py's own docstring for why this deliberately does NOT use the
official `cfbd` client package (a real, tested pydantic-version conflict with nflreadpy, not a
style preference).

COST NOTE: this makes 3 CFBD API calls per run for roster/season-stats/schedule, PLUS one
additional call per completed week for per-game player stats (typically 0-15 depending on how
far into the season it is) -- see ncaaf_data.refresh_player_game_stats's own docstring for the
full accounting. A full season pulled once totals roughly 3 + 15 = 18 calls; even run daily
through an entire season that's comfortably inside the provider's ~1,000-calls/month free-tier
budget. Not something to run on a tight loop regardless -- daily/weekly is the intended cadence,
not per-page-load.
"""

import os
import sys
import traceback
from datetime import date

import ncaaf_data as ND


def weeks_to_fetch(completed_weeks, cached_rows, year: int) -> list:
    """Nov 28: only the completed weeks not already cached for `year`, plus the latest completed week again (CFBD
    revises stats for a few days). Re-pulling every week on every run (~28 calls, twice a day) ran through the CFBD
    free plan's monthly quota (429 on Nov 25 and Nov 28). Both refreshes merge into the cache, so this loses nothing."""
    have = set()
    for r in cached_rows or []:
        try:
            if int(float(r.get("season"))) == int(year) and r.get("week") is not None:
                have.add(int(float(r["week"])))
        except (TypeError, ValueError):
            continue
    weeks = sorted({int(w) for w in completed_weeks or []})
    if not weeks:
        return []
    return sorted({w for w in weeks if w not in have} | {weeks[-1]})


def out_of_quota(e: Exception) -> bool:
    """True only for CFBD's 429 'out of quota' answer -- every other failure still fails the job."""
    return isinstance(e, ND.CFBDError) and str(e).startswith("429")


def main() -> int:
    year = int(sys.argv[1]) if len(sys.argv) > 1 else date.today().year

    api_key = os.environ.get("CFBD_API_KEY")
    try:
        import streamlit as st
        api_key = api_key or st.secrets.get("CFBD_API_KEY")
    except Exception:
        pass
    if not api_key:
        print("CFBD_API_KEY not set — cannot fetch CollegeFootballData.com data.")
        return 1

    print(f"Pulling NCAAF roster data for {year} from CollegeFootballData.com...")
    try:
        path = ND.refresh_rosters(year, api_key)
        rosters = ND.load_rosters(path)
        print(f"Cached {len(rosters)} roster players.")
        if not rosters:
            # Distinguish "this season's data isn't posted to CFBD yet" (a real, mundane
            # possibility a month before kickoff -- rosters often aren't finalized in their
            # system until fall camp) from "something is structurally wrong with the request"
            # (bad param, endpoint issue, etc.) -- one extra cheap probe call, only spent when
            # the primary pull actually came back empty, not on every run.
            try:
                prior = ND._get("/roster", {"year": year - 1}, api_key)
                print(f"::warning::0 roster rows for {year}. Probed {year - 1} for comparison: "
                     f"{len(prior)} rows. "
                     + (f"{year - 1} has real data -- {year}'s roster likely just isn't posted "
                        f"to CFBD yet (common a month before the season starts)."
                        if prior else
                        f"{year - 1} is ALSO empty -- this points to something structural "
                        f"(request params, account access), not a 'too early in the season' gap."))
            except Exception as probe_e:  # noqa: BLE001
                print(f"::warning::0 roster rows for {year}, and the {year - 1} comparison "
                     f"probe itself failed: {probe_e}")
    except Exception as e:  # noqa: BLE001
        if out_of_quota(e):
            # Dec 7: the monthly CFBD quota ran out. Nothing is broken and nothing new can be pulled
            # until it resets, so keep yesterday's caches and stay green instead of failing red daily.
            print("::warning::Out of CFBD quota for this period — skipping; the cached NCAAF data stays as is.")
            return 0
        tb = traceback.format_exc()
        first_line = str(e).replace("\n", " ")[:300]
        print(f"::error::NCAAF roster refresh failed: {first_line}")
        print("Full traceback:")
        print(tb)
        return 1

    print(f"\nPulling NCAAF player season stats for {year} and {year - 1}...")
    try:
        path = ND.refresh_player_season_stats(year, api_key)
        stats = ND.load_player_stats(path)
        seasons_present = sorted({s.get("season") for s in stats if s.get("season") is not None})
        print(f"Cached {len(stats)} players' season stat lines, covering season(s): {seasons_present}.")
    except Exception as e:  # noqa: BLE001
        tb = traceback.format_exc()
        first_line = str(e).replace("\n", " ")[:300]
        print(f"::error::NCAAF player season stats refresh failed: {first_line}")
        print("Full traceback:")
        print(tb)
        return 1

    # UPDATED DIRECTLY: refresh_player_season_stats now ALWAYS fetches and keeps BOTH year and
    # year-1 (see its own docstring for the real, live-confirmed bug this replaced -- the old
    # "detect which single year stats actually landed on" approach broke the moment a real pull
    # returned real, non-empty, but incomplete-coverage data, exactly what happened live). Since
    # ncaaf_engine.build_slate now resolves each TEAM's own stats-season independently (see its
    # own _team_stats_season docstring) and any team can fall back to year-1, the schedule pull
    # must unconditionally cover both years too, or _team_games_played_for_stats_season has no
    # real schedule to count year-1's completed games against -- confirmed as a real, live gap,
    # not theoretical: this exact scenario zeroed out the games-played denominator for every
    # team using the fallback, even after the stats-layer fix alone.
    needed_years = sorted({year, year - 1})
    print(f"\nPulling NCAAF schedule for {needed_years}...")
    completed_weeks: list = []
    prior_completed_weeks: list = []
    try:
        path = ND.refresh_schedule(needed_years, api_key)
        games = ND.load_schedule(path)
        print(f"Cached {len(games)} games total.")
        # Per-game stats below stay scoped to the TARGET year's own completed weeks for the
        # regular (every-run) pull -- the prior year's own completed weeks are computed here too,
        # but only actually fetched ONCE, conditionally, further below (see the real one-time
        # prior-season block after both regular pulls) -- both the schedule needed to compute
        # this AND the per-game/drives caches now carry a real "season" column (see ncaaf_data.
        # refresh_player_game_stats/refresh_drives' own docstrings), so mixing years no longer
        # risks player_recent_games silently blending two different seasons' "week 6" together.
        completed_weeks = sorted({g["week"] for g in games
                                  if g.get("season") == year and g.get("completed")
                                  and g.get("week") is not None})
        # FALLBACK: if CFBD isn't marking completed=True yet but games have real scores, treat
        # those weeks as completed. This handles the confirmed pattern where the refresh workflow
        # completes in ~90s with no per-game stats fetched because completed_weeks is empty,
        # even though 2-3 weeks of real games have been played and have scores in the cache.
        if not completed_weeks:
            scored_weeks = sorted({g["week"] for g in games
                                  if g.get("season") == year and g.get("week") is not None
                                  and g.get("home_points") is not None
                                  and g.get("away_points") is not None})
            if scored_weeks:
                print(f"[NCAAF] WARNING: completed_weeks empty but games have real scores in "
                     f"weeks {scored_weeks} -- using scored weeks as fallback for per-game stats fetch")
                completed_weeks = scored_weeks
        prior_completed_weeks = sorted({g["week"] for g in games
                                       if g.get("season") == year - 1 and g.get("completed")
                                       and g.get("week") is not None})
        # DIAGNOSTIC: log exactly what completed field looks like so the Actions log shows
        # whether CFBD is returning completed=True or something else (e.g. None, False, "false")
        sample_games_current = [g for g in games if g.get("season") == year][:3]
        for sg in sample_games_current:
            print(f"[NCAAF] sample 2026 game: week={sg.get('week')} "
                 f"completed={sg.get('completed')!r} (type={type(sg.get('completed')).__name__}) "
                 f"home_points={sg.get('home_points')!r}")
        print(f"[NCAAF] completed_weeks for {year}: {completed_weeks}")
        print(f"[NCAAF] prior_completed_weeks for {year-1}: {prior_completed_weeks}")
    except Exception as e:  # noqa: BLE001
        # Non-fatal, same posture refresh_statcast.py already has for its own secondary pulls:
        # roster + player stats are the core dependency for a projections engine; the schedule
        # is needed for week resolution but a failure here shouldn't discard the two successful
        # pulls above.
        tb = traceback.format_exc()
        first_line = str(e).replace("\n", " ")[:300]
        print(f"::warning::NCAAF schedule refresh failed (roster/stats still cached): {first_line}")
        print("Full traceback:")
        print(tb)

    print(f"\nPulling NCAAF per-game player stats for {len(completed_weeks)} completed week(s)...")
    if not completed_weeks:
        print("No completed weeks yet this season (schedule failed above, or the season hasn't "
             "started) -- skipping. Real bootstrap projections and Retrospective grading fall "
             "back to their honest degraded paths until this has real data (see ncaaf_engine.py "
             "and ncaaf_projections.py's own docstrings for what those fallbacks are).")
    else:
        try:
            _wk = weeks_to_fetch(completed_weeks, ND.load_player_game_stats(), year)
            print(f"[NCAAF] per-game stats: fetching week(s) {_wk} (the rest are cached)")
            path = ND.refresh_player_game_stats(year, api_key, _wk)
            game_stats = ND.load_player_game_stats(path)
            print(f"Cached {len(game_stats)} player-game row(s).")
        except Exception as e:  # noqa: BLE001
            # Non-fatal, same posture as the schedule pull above: this is what upgrades the
            # projections from parametric to bootstrap and enables real Retrospective grading,
            # but the platform still functions on the season-average fallback without it.
            tb = traceback.format_exc()
            first_line = str(e).replace("\n", " ")[:300]
            print(f"::warning::NCAAF per-game stats refresh failed (roster/season-stats/schedule "
                 f"still cached): {first_line}")
            print("Full traceback:")
            print(tb)

    print(f"\nPulling NCAAF drives for {len(completed_weeks)} completed week(s)...")
    if not completed_weeks:
        print("No completed weeks yet this season -- skipping. Drive-level simulation stays on "
             "its own honest \"no data yet\" path until this has real data (see ncaaf_engine.py's "
             "own get_team_drive_outcomes docstring for what that fallback is).")
    else:
        try:
            _wk = weeks_to_fetch(completed_weeks, ND.load_drives(), year)
            print(f"[NCAAF] drives: fetching week(s) {_wk} (the rest are cached)")
            path = ND.refresh_drives(year, api_key, _wk)
            drives = ND.load_drives(path)
            print(f"Cached {len(drives)} drive row(s).")
        except Exception as e:  # noqa: BLE001
            # Non-fatal, same posture as the two pulls above: this is what powers the real
            # possession-level drive simulation, but the platform still functions -- including
            # every other real NCAAF signal already built -- without it.
            tb = traceback.format_exc()
            first_line = str(e).replace("\n", " ")[:300]
            print(f"::warning::NCAAF drives refresh failed (roster/season-stats/schedule/"
                 f"player-game-stats still cached): {first_line}")
            print("Full traceback:")
            print(tb)

    # BUILT DIRECTLY ON REQUEST: a real, separate, ONE-TIME pull for the prior season's own
    # per-game stats and drives -- the exact real gap the 2025-baseline toggle exposed live:
    # neither cache had EVER been fetched for a prior season at all, only ever the current
    # target year's own completed weeks, every single run. This is what actually gives that
    # toggle real data to show, not just the season-average pathway the earlier fix repaired.
    #
    # DELIBERATELY ONE-TIME, NOT EVERY RUN -- a real, computed budget concern, not a vague
    # worry: the prior season is fully complete and never changes, so re-fetching its ~15 weeks
    # of per-game stats AND ~15 weeks of drives every single day would cost ~30 extra calls/day
    # (~900/month) for data that's already sitting in the cache, unchanged, comfortably eating
    # most of CFBD's own ~1,000/month budget for nothing. Checked directly against the cache
    # itself (not a separate marker file) -- if the prior season's own season number already
    # appears in either cache, this year's own portion of that cache is treated as complete and
    # skipped; a prior partial/failed pull would still show 0 rows for that season and correctly
    # retry on the next run.
    prior_year = year - 1
    print(f"\nChecking whether {prior_year}'s own per-game stats/drives are already cached "
         f"(one-time pull, not every run)...")
    # A season merely being PRESENT is not "done": the 2025 rows sat in the cache with team and
    # opponent_team EMPTY on every row (a field-name bug in refresh_player_game_stats, since
    # fixed), and the old "season present -> skip" check treated that as complete forever. The
    # per-game check now requires real opponent data; the drives check is independent, because
    # both used to live in one branch and prior-season drives could never be pulled once stats
    # had been.
    try:
        stats_ok = ND.seasons_with_opponent_data(ND.load_player_game_stats())
    except Exception:  # noqa: BLE001
        stats_ok = set()
    try:
        drives_ok = {int(s) for s in {r.get("season") for r in ND.load_drives()}
                     if s is not None and s == s}
    except Exception:  # noqa: BLE001
        drives_ok = set()
    need_stats = prior_year not in stats_ok
    need_drives = prior_year not in drives_ok
    if not need_stats and not need_drives:
        print(f"{prior_year}'s per-game stats (with opponent data) and drives already on file -- "
             f"skipping (one-time pull already done).")
    elif not prior_completed_weeks:
        print(f"No completed weeks found for {prior_year} in the cached schedule -- skipping "
             f"(the schedule pull above may have failed, or {prior_year}'s own schedule genuinely "
             f"has no completed games on file yet).")
    else:
        if need_stats:
            print(f"{prior_year} per-game stats missing or lacking opponent data -- pulling its "
                 f"{len(prior_completed_weeks)} completed week(s) now, once.")
            try:
                path = ND.refresh_player_game_stats(prior_year, api_key, prior_completed_weeks)
                game_stats = ND.load_player_game_stats(path)
                print(f"Cached {len(game_stats)} total player-game row(s) (all seasons combined).")
            except Exception as e:  # noqa: BLE001
                tb = traceback.format_exc()
                first_line = str(e).replace("\n", " ")[:300]
                print(f"::warning::NCAAF prior-season ({prior_year}) per-game stats refresh failed "
                     f"(current season's own cache untouched): {first_line}")
                print("Full traceback:")
                print(tb)
        if need_drives:
            print(f"{prior_year} drives not yet cached -- pulling its "
                 f"{len(prior_completed_weeks)} completed week(s) now, once.")
            try:
                path = ND.refresh_drives(prior_year, api_key, prior_completed_weeks)
                drives = ND.load_drives(path)
                print(f"Cached {len(drives)} total drive row(s) (all seasons combined).")
            except Exception as e:  # noqa: BLE001
                tb = traceback.format_exc()
                first_line = str(e).replace("\n", " ")[:300]
                print(f"::warning::NCAAF prior-season ({prior_year}) drives refresh failed "
                     f"(current season's own cache untouched): {first_line}")
                print("Full traceback:")
                print(tb)

    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
