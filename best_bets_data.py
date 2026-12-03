"""
best_bets_data.py — the ONE shared loader for MLB's "best bets" board (statcast, weather,
hitter/pitcher projections, ranked plays, and the bullpen-blend re-pricing pass).

WHY THIS FILE EXISTS: Best Bets and Command Center's "Tonight's top leans" are supposed to show
the SAME plays with the SAME conviction numbers — they're two views onto one board, not two
independent models. Before this file existed, each page had its OWN, separately-written copy of
this loading logic. When the bullpen-blend re-pricing pass (apply_bullpen_blend_to_top_plays) was
added to fix a real, confirmed conviction-overstatement bug, it was added to Best Bets' own copy —
and Command Center's separate copy silently kept using the old, unblended numbers, with no error,
no warning, just two pages quietly showing different convictions for the same play. That's exactly
the kind of drift that happens when the same logic lives in two places; the fix is to make it live
in exactly one.

Both views should call load_mlb_best_bets_board(date_str, fip_constant) and nothing else for this
purpose — if a THIRD page ever needs this board, it calls this too, not a new copy.

Imports mlb_engine/projections DIRECTLY, not via sports.active() — a real, deliberate choice, not
an oversight: this function is explicitly MLB-only, and going through the generic sport-dispatch
registry would mean E/P get set ONCE at module import time (Python only runs a module's top-level
code on its FIRST import, not on every subsequent one) — if this module happened to be first
imported while a different sport was active, E/P would stay frozen to that sport's modules for
the rest of the process, silently wrong for every later MLB call. The original per-view inline
code didn't have this risk (the whole view file re-runs fresh on every page load in Streamlit);
consolidating into a shared module would have quietly introduced it if not for this fix.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import os
import streamlit as st

import mlb_engine as E
import projections as P
import odds_api as O
import sports


def attach_team_trend(sport_key: str, plays: List[Dict], rows: List[Dict], date_str: str) -> None:
    """Attaches "TeamTrend" (a tag: 📈 Hot / 📉 Cold / ➡️ Steady) and "TeamTrendRatio" (the real
    number behind it, or None) to every play IN PLACE -- the core "reach" fix, added directly on
    request after a real, evidenced gap: real traders in this project's own community
    independently described watching an entire team's lineup produce while their own specific
    pick didn't ("everybody around 'em in the lineup gets a homerun or a hit"), and the
    underlying signal either existed but never reached the actual pick page (MLB's own
    get_team_recent_form was real, wired only into Game Watch) or didn't exist anywhere yet
    (WNBA/NBA/NCAAMB had the OPPONENT's defensive trend but nothing for the player's OWN team's
    offense; NFL/NCAAF had neither). See sports.team_trend_tag's own docstring for the shared
    tag/threshold logic every sport below feeds into -- same bar everywhere on this platform.

    COMPUTED ONCE PER UNIQUE TEAM ON THE BOARD, not once per play -- a team with 8 hitters/
    receivers on the slate only needs its own recent-form fetch once, reused for all 8 plays.
    team_id (MLB/WNBA/NBA/NCAAMB) is read from `rows` (the pre-build_best_bets rows, which carry
    "_team_id" -- plays themselves only carry the display "Team" name, not an id to look up with).

    FAILS SOFT, ALWAYS: any fetch problem for a specific team leaves that team's plays at the
    same honest "➡️ Steady"/None default team_trend_tag itself returns for missing data -- one
    team's fetch failing (or a sport with no team_trend source at all) must never break the
    board, and never fabricates a trend that isn't real."""
    team_ids = {r["Team"]: r.get("_team_id") for r in rows
               if isinstance(r, dict) and r.get("Team") and r.get("_team_id")}
    cache: Dict[str, Tuple[str, Optional[float]]] = {}

    # NFL/NCAAF need a resolved (schedule, week) pair, fetched once for the whole board (not
    # once per team) -- both engines' own get_schedule already caches the full season, so this
    # costs at most one call, reused by every team lookup below via the closures.
    nfl_schedule = nfl_week = ncaaf_schedule = ncaaf_week = None
    if sport_key == "NFL":
        import nfl_engine as NE
        season = NE._infer_season(date_str)
        if season is not None:
            nfl_schedule = NE.get_schedule(season)
            nfl_week = NE._resolve_week(nfl_schedule, date_str)
    elif sport_key == "NCAAF":
        import ncaaf_engine as CE
        season = CE._infer_season(date_str)
        if season is not None:
            ncaaf_schedule = CE.get_schedule(season)
            ncaaf_week = CE._resolve_week(ncaaf_schedule, date_str)

    def _trend_for(team_name: str) -> Tuple[str, Optional[float]]:
        if team_name in cache:
            return cache[team_name]
        tag, ratio = "➡️ Steady", None
        try:
            if sport_key == "MLB":
                team_id = team_ids.get(team_name)
                if team_id:
                    recent = E.get_team_recent_form(team_id, date_str, games_back=15)
                    season_form = E.get_team_recent_form(team_id, date_str, games_back=100)
                    if recent and season_form:
                        tag, ratio = sports.team_trend_tag(recent.get("runs_scored"),
                                                            season_form.get("runs_scored"))
            elif sport_key in ("WNBA", "NBA", "NCAAMB"):
                team_id = team_ids.get(team_name)
                if team_id:
                    eng = sports.get(sport_key).engine
                    recent = eng.get_team_recent_scored_stats(team_id, date_str)
                    season_stats = eng.get_team_recent_scored_stats(team_id, date_str,
                                                                     n=40, days_back=200)
                    if recent and season_stats:
                        tag, ratio = sports.team_trend_tag(recent.get("pts"), season_stats.get("pts"))
            elif sport_key == "NHL":
                team_id = team_ids.get(team_name)
                if team_id:
                    eng = sports.get(sport_key).engine
                    # Goals for, read off the scoreboard (get_team_recent_scoring downloads no
                    # boxscores — NHL's are ~400 KB apiece): last 10 games vs the team's own longer
                    # norm, the same hot/cold tag every other sport feeds into team_trend_tag.
                    recent = eng.get_team_recent_scoring(team_id, date_str)
                    season_stats = eng.get_team_recent_scoring(team_id, date_str, n=40, days_back=200)
                    if recent.get("games") and season_stats.get("games"):
                        tag, ratio = sports.team_trend_tag(recent.get("goals_for"),
                                                           season_stats.get("goals_for"))
            elif sport_key == "NFL" and nfl_schedule and nfl_week is not None:
                import nfl_engine as NE
                form = NE.get_team_recent_scoring(team_name, nfl_schedule, nfl_week)
                if form:
                    tag, ratio = sports.team_trend_tag(form["recent_avg"], form["season_avg"])
            elif sport_key == "NCAAF" and ncaaf_schedule and ncaaf_week is not None:
                import ncaaf_engine as CE
                form = CE.get_team_recent_scoring(team_name, ncaaf_schedule, ncaaf_week)
                if form:
                    tag, ratio = sports.team_trend_tag(form["recent_avg"], form["season_avg"])
        except Exception:
            pass   # one team's fetch failing must never break the whole board -- honest default stands
        cache[team_name] = (tag, ratio)
        return cache[team_name]

    # Nov 4: every team's trend fetched side by side, not one game at a time (~45s of a cold NBA board -> a few).
    teams = sorted({p.get("Team", "") for p in plays if p.get("Team")})
    if len(teams) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(_trend_for, teams))
    for p in plays:
        tag, ratio = _trend_for(p.get("Team", ""))
        p["TeamTrend"] = tag
        p["TeamTrendRatio"] = ratio


def get_odds_api_key() -> Optional[str]:
    """Read the Odds API key from st.secrets or the environment -- the SAME pattern Edge Board
    already uses, centralized here so every page that shares build_mlb_board doesn't each
    duplicate the key-lookup logic. Returns None when not configured (graceful fallback to
    DEFAULT_LINES, not a page crash -- the intent is that a deploy without an API key still
    works correctly, just without real lines)."""
    import os
    try:
        return st.secrets["ODDS_API_KEY"]
    except Exception:
        return os.environ.get("ODDS_API_KEY")


def render_book_selector(key_prefix: str = "book",
                         available_books: Optional[List[str]] = None,
                         date_str: Optional[str] = None) -> str:
    """Render the sportsbook selector inline on the main page (not the sidebar).
    Sidebar placement caused the dropdown to be clipped by the viewport bottom edge.
    Returns the selected Odds API book key."""
    if not get_odds_api_key():
        return O.DEFAULT_BOOK

    if available_books is None and date_str:
        available_books = get_available_books_for_date(date_str)

    books_to_show = available_books if available_books else list(O.US_BOOKS.keys())
    if O.DEFAULT_BOOK not in books_to_show:
        books_to_show = [O.DEFAULT_BOOK] + books_to_show

    # Nov 25 (owner: "does the placement make sense, am I introducing redundancy?" -> one place): the book comes
    # from the sidebar's 📖 My sportsbook (my_books.py). The page offers only the one real choice the sidebar can't
    # make for it -- price at your sportsbook, or at your pick'em app when this slate has its lines.
    try:
        import my_books as MB
        mine, app = MB.book(), MB.app()
    except Exception:                                           # noqa: BLE001
        MB, mine, app = None, O.DEFAULT_BOOK, None
    book = mine if mine in books_to_show else (O.DEFAULT_BOOK if O.DEFAULT_BOOK in books_to_show else books_to_show[0])
    wkey = f"{key_prefix}_book_selector"
    if app and app in books_to_show and O.is_pickem_book(app):
        opts = [book, app]
        pick = st.segmented_control(
            "📖 Priced at", opts, key=f"{wkey}_mode", default=book, format_func=O.book_label,
            help="Your sportsbook and pick'em app come from the sidebar (📖 My sportsbook · 🎟️ My pick'em app). A "
                 "pick'em app shows its line with no odds — only 🎟️ parlay-tagged picks qualify, measured against "
                 "the entry's payout.") or book
    else:
        pick = book
        st.caption(f"📖 Priced at **{O.book_label(book)}**" + ("" if book == mine else
                   f" ({O.book_label(mine)} has no lines on this slate)")
                   + " — change your sportsbook in the sidebar. When it doesn't post a player, plays try DraftKings, "
                     "then FanDuel (the book is shown beside the price).")
    st.session_state[wkey] = O.book_label(pick)                 # other pages (the Bet Log) read the label here
    return pick


def render_split_selector(key_prefix: str = "split") -> tuple:
    """Render the venue (Home/Away/All) and time-of-day (Day/Night/All) split selectors
    inline on the main page. Returns (venue_split, time_split) as Odds-API-style strings:
    venue_split: 'home', 'away', or None (All). time_split: 'day', 'night', or None (All).

    Placed inline (not sidebar) so users clearly understand the split toggles affect the
    CURRENT PAGE's conviction scores, grades, and rankings -- not a global preference.
    Default is All/All (full-season, existing behavior), so the page works identically for
    users who never touch the toggles.

    IMPORTANT -- these drive a real recomputation of every probability on the board when
    set. A clear per-play indicator (via _split_label in the Why column) ensures no one
    looks at a changed conviction score without knowing the split drove it."""
    vc1, vc2 = st.columns(2)
    with vc1:
        venue_opt = st.radio(
            "🏟️ Venue split",
            ["All", "Home", "Away"],
            horizontal=True,
            key=f"{key_prefix}_venue",
            help="Recomputes model probabilities using only each pitcher's and hitter's "
                 "home (or away) game log. Falls back to full-season when fewer than 5 "
                 "qualifying starts/games exist — shown in 'Why the model likes it'.")
    with vc2:
        time_opt = st.radio(
            "🕐 Time split",
            ["All", "Day", "Night"],
            horizontal=True,
            key=f"{key_prefix}_time",
            help="Recomputes using only day games (before 5pm ET) or night games. "
                 "Day games are a minority of the schedule so samples are often thin — "
                 "the model will show 'full-season used (thin split)' when fewer than 5 "
                 "qualifying games exist.")
    venue_split = None if venue_opt == "All" else venue_opt.lower()
    time_split = None if time_opt == "All" else time_opt.lower()

    if venue_split or time_split:
        parts = [p for p in [venue_opt if venue_split else None,
                              time_opt if time_split else None] if p]
        st.caption(f"⚠️ **Split mode active: {' + '.join(parts)} games only.** "
                  "The board shows only players who are actually in this situation tonight "
                  f"(e.g. Away = only away teams; Night = only night games). "
                  "Conviction scores reflect each player's own historical performance in "
                  "this split, not their full-season baseline. "
                  "Plays showing 'full-season used' in the Why column had fewer than 5 "
                  "qualifying games in this split.")
    return venue_split, time_split


def get_available_books_for_date(date_str: str) -> List[str]:
    """Returns the list of books stored in session state for tonight, or the full US_BOOKS
    list as a safe fallback when nothing has been stored yet."""
    return st.session_state.get(f"_available_books_{date_str}", list(O.US_BOOKS.keys()))


@st.cache_data(ttl=300, show_spinner=False)
def fetch_mlb_offers(date_str: str, odds_api_key: str):
    """The real, expensive Odds API network call underneath fetch_mlb_real_lines (255 quota units
    for a full slate — see that function's own docstring), split out and cached on (date_str,
    odds_api_key) ONLY — never preferred_book. A single fetch already returns every requested
    bookmaker's prices in one response, so which book a person prefers cannot change what this
    call needs to fetch; only fetch_mlb_real_lines' own market_lines_for_slate step (a plain local
    pass over the offers already in memory, no network involved) actually depends on it.

    A REAL, CONFIRMED FIX, not the original design: fetch_mlb_real_lines used to do this fetch
    directly inside its own preferred_book-keyed cache, so switching the book selector on any
    page (Slip Lab's most directly, since it puts that selector at the top of the page and
    invites switching it) was a full cache MISS on the whole function — repeating this exact same
    255-quota real network fetch for data that had not changed, on every single switch. Reported
    directly: "runs fine until I change to a different book." This is the identical split
    load_generic_best_bets_board's own fetch_generic_offers already uses for every non-MLB sport
    (see that function's docstring) — MLB was the one board-building path that never got it."""
    offers, _info = O.fetch_slate_props(date_str, odds_api_key, list(O.SUPPORTED_MARKETS), sport=O.SPORT)
    return offers


@st.cache_data(ttl=300, show_spinner=False)
def fetch_mlb_real_lines(date_str: str, odds_api_key: Optional[str],
                         preferred_book: str = O.DEFAULT_BOOK):
    """The ONE real-lines fetch for MLB — extracted directly out of build_mlb_board so every
    page that needs real sportsbook lines calls this SAME function, instead of each
    independently reimplementing (or, as found during a real audit, silently omitting) the
    fetch. This is the actual fix for a real, confirmed structural risk: Dinger Engine, Pitching
    Lab, Media Room, and Podcast Studio were each found to have their OWN separate copy of the
    slate-building pipeline that never fetched real lines at all, even though build_mlb_board
    (used by Best Bets, Graded Picks, Command Center, Suggested Parlays, Speculative Basket,
    Retrospective, and Model Dashboard) had already been fixed. Extracting the fetch itself into
    one shared function, rather than just patching each duplicate independently, is what
    actually closes the "modules functioning independently instead of plugged into the same
    live stream" gap, not just its most recently-discovered symptom.

    Returns (real_lines, real_offers, available_books) — real_lines is the {(player, market):
    point} dict real_line_or_default needs, real_offers is the raw per-book data real_entry_
    price/real_market_prob need, available_books is the real list of books that actually posted
    something today (falls back to the full known book list when nothing live is available).
    real_lines is None (not {}) when no fetch was attempted or it failed — the same "no real
    data, not empty real data" distinction build_mlb_board's own code already made, preserved
    here rather than flattened into something ambiguous.

    CACHED HERE DIRECTLY (300s, matching build_mlb_board's own ttl) -- necessary once this
    function had more than one real caller: without its own cache, build_mlb_board's internal
    call and a separate caller (Pitching Lab, Dinger Engine, Retrospective) requesting the same
    (date_str, odds_api_key, preferred_book) within the same page load would each trigger a
    genuinely separate real Odds API fetch for identical data -- real, wasted quota cost, not
    just a style concern.

    THE REAL NETWORK FETCH ITSELF LIVES IN fetch_mlb_offers (date_str, odds_api_key only, no
    preferred_book) -- this function still caches its own preferred_book-keyed result (every
    caller's return shape is unchanged), but a book switch is now a cheap re-filter of offers
    already sitting in fetch_mlb_offers' own cache, not a second real Odds API fetch. See that
    function's docstring for the full, confirmed cause this split fixes.

    DOES NOT WRITE session_state ITSELF -- a real, confirmed bug this function used to have,
    caught during a final pre-deploy review, not found earlier: st.cache_data caches GLOBALLY
    across ALL users/sessions by default (Streamlit's own docs confirm this directly). A cache
    HIT skips re-executing the function body entirely, so a session-state write placed inside a
    cached function only reliably fires for whichever session happened to trigger the actual
    fetch -- every OTHER session hitting the same cache within the same window would get the
    correct real_offers RETURNED (return values are always correctly delivered regardless of
    cache status) but would never see quick_log's own real-price side-channel populated for
    THEIR session, silently falling back to model-generated pricing despite real data existing
    and being available. Every caller of this function MUST write
    st.session_state[f"_real_offers_MLB_{{date_str}}"] = real_offers THEMSELVES, in their own
    UNCACHED page-level code (never inside another @st.cache_data-wrapped function, which would
    reintroduce the identical bug one layer removed) -- see any of this function's real callers
    (Best Bets, Pitching Lab, Dinger Engine) for the correct pattern."""
    real_lines = None
    real_offers: List[Dict] = []
    available_books: List[str] = list(O.US_BOOKS.keys())
    if odds_api_key:
        try:
            offers = fetch_mlb_offers(date_str, odds_api_key)
            real_lines = O.market_lines_for_slate(offers, preferred_book=preferred_book)
            real_offers = offers
            live_books = O.books_in_offers(offers)
            if live_books:
                available_books = live_books
        except Exception:
            real_lines = None   # fall back to DEFAULT_LINES, not a page crash
    return real_lines, real_offers, available_books


def ensure_mlb_offers_session_state(date_str: str, odds_api_key: Optional[str],
                                    preferred_book: str = O.DEFAULT_BOOK) -> None:
    """Guarantees THIS user's own session has the real-price side-channel populated, regardless
    of how many layers of @st.cache_data sit between this call and the real Odds API fetch.

    DELIBERATELY NEVER DECORATED WITH @st.cache_data -- that is the entire point of this
    function existing. A real, confirmed bug, caught during a final pre-deploy review: writing
    st.session_state INSIDE a cached function (fetch_mlb_real_lines used to do this directly)
    only reliably fires for whichever session happened to trigger the actual fetch — Streamlit's
    own docs confirm st.cache_data caches GLOBALLY across every user/session by default, and a
    cache HIT skips re-executing the function body (and therefore any side effect inside it)
    entirely. A second person, or the same person on a fresh session, hitting a warm cache would
    get the correct real_offers back as a RETURN VALUE (that part always works) but would never
    see their OWN session's quick_log side-channel populated — silently falling back to model-
    generated Fair pricing on their own logged bet, despite real market data existing and having
    already been fetched by someone else moments earlier.

    Call this from a page's own TOP-LEVEL script code (never from inside another @st.cache_data-
    wrapped loader) every time that page needs quick_log's real-price lookup to work. Internally
    calls the cached fetch_mlb_real_lines (a cache hit if this date/key/book combination was
    already fetched this window — cheap, not a second real API cost), then writes session_state
    directly in this function's own always-executed body."""
    _real_lines, real_offers, _books = fetch_mlb_real_lines(date_str, odds_api_key, preferred_book)
    try:
        st.session_state[f"_real_offers_MLB_{date_str}"] = real_offers
    except Exception:
        pass   # no Streamlit runtime (e.g. a test or script context)


@st.cache_data(ttl=300, show_spinner=False)
def build_mlb_board(date_str: str, fip_constant: float, odds_api_key: Optional[str] = None,
                    preferred_book: str = O.DEFAULT_BOOK,
                    venue_split: Optional[str] = None,
                    time_split: Optional[str] = None):
    """The ONE shared MLB board-building pipeline — slate -> real sportsbook lines -> statcast/
    weather enrichment -> hitter/pitcher projections -> ranked plays -> bullpen-blend re-pricing.
    Returns (rows, meta, plays).

    odds_api_key: the real The Odds API key (from st.secrets/env, same as Edge Board already
    uses). When None (not configured), every market falls back to this platform's own
    DEFAULT_LINES placeholder -- the exact original behavior -- so a deploy without an API key
    still works correctly, just without real lines. When supplied, a single real batch fetch
    pulls real sportsbook lines for all 17 real MLB markets at once, and every probability
    computed by enrich_hitter_rows/build_pitcher_projection_rows is computed against the real
    line for that specific player, not a one-size-fits-all placeholder.

    REAL COST, STATED DIRECTLY: player props cost 1 quota unit per market per event. This fetch
    requests all 17 real markets for every game on the slate -- a full 15-game slate is 15 × 17
    = 255 quota units per build_mlb_board call. Cached at the same 5-minute ttl as the rest of
    this pipeline (so a full slate refresh costs 255 quota, not 255 per page navigation within
    that window), and fetched once here for every page that shares this pipeline (Best Bets,
    Graded Picks, Suggested Parlays, Speculative Basket, Command Center) rather than once per
    page -- confirmed that this consolidation is what best_bets_data.py was built for in the
    first place.

    PUBLIC, NOT INTERNAL — a real, deliberate widening of scope, not the original design:
    Retrospective had its own separate, third copy of this exact pipeline (load_retro_mlb),
    found during a later cross-sport audit — structurally the same duplication-drift risk that
    caused the real Command Center/Best Bets conviction mismatch earlier, just not yet triggered
    into a visible bug. Consolidating this here means Retrospective now grades against the SAME
    bullpen-blended probabilities actually shown on Best Bets and Graded Picks, not a duplicate,
    unblended computation — a real accuracy improvement for Retrospective, not just deduplication
    for its own sake.

    Cached here (not just at each public function's own level) so every caller — Best Bets,
    Graded Picks, and now Retrospective — when called with the same (date_str, fip_constant) in
    the same session, share ONE result instead of each re-running build_slate and everything
    downstream of it — real network cost avoided, not just a style preference. rows is exposed
    (not just plays) because both Graded Picks (compute_one_sided_banner, which reads real
    per-hitter fields like "Opp HR/9" that don't survive into the flattened plays list) and
    Retrospective (pitcher-K miss explanations, which need the pitcher rows themselves) need more
    than just the ranked plays."""
    import statcast_data as SC
    import weather as WX

    # load_statcast (a local @st.cache_data wrapper around SC.load()) consolidated into
    # statcast_data.load_cached — this exact wrapper used to be independently redefined in 6
    # places platform-wide (this one included), each its own separate, unshared cache entry
    # despite doing identical real work. Highest-value of the 6: this IS the shared board-
    # building pipeline every page (Best Bets, Graded Picks, Command Center, Suggested Parlays,
    # Speculative Basket, Retrospective, Media Room, Podcast Studio) already funnels through, so
    # this single fix is what actually makes the other 5 pages' own consolidation matter — before
    # this, even build_mlb_board's OWN Statcast read was its own unshared cache. See that
    # function's own docstring for the full real, confirmed finding.

    # load_weather (a local @st.cache_data wrapper doing a SEQUENTIAL per-game loop) consolidated
    # into weather.load_slate_weather — this exact wrapper used to be independently redefined in
    # 3 places platform-wide (this one included, Edge Board, Dinger Engine), and unlike every
    # other per-game/per-player fetch in this codebase (mlb_engine.build_slate's own
    # ThreadPoolExecutor(max_workers=8) fan-outs), it fetched one game's weather at a time with
    # zero concurrency -- the one real exception to an otherwise consistently-parallelized
    # codebase. See that function's own docstring for the full real, confirmed finding (measured:
    # 3.0-7.5s sequential vs 0.4-1.0s parallel on a simulated 15-game slate).

    @st.cache_data(ttl=1800, show_spinner=False)
    def load_bullpen_aggregate_for_blend(team_id, exclude_pid, fip_constant_inner):
        if not team_id:
            return None
        return E.get_bullpen_aggregate_stat(team_id, exclude_pid=exclude_pid,
                                            fip_constant=fip_constant_inner)

    @st.cache_data(ttl=1800, show_spinner=False)
    def load_starter_rest(pitcher_id, team_id, date_str_inner):
        if not pitcher_id or not team_id:
            return None
        return E.get_starter_rest_info(pitcher_id, team_id, date_str_inner).get("days_rest")

    @st.cache_data(ttl=1800, show_spinner=False)
    def load_bullpen_fatigue_for_blend(team_id, exclude_pid, date_str_inner):
        if not team_id:
            return None
        fatigue_rows = E.get_team_bullpen_fatigue(team_id, date_str_inner)
        return P.bullpen_fatigued_fraction(fatigue_rows, exclude_pid=exclude_pid)

    @st.cache_data(ttl=1800, show_spinner=False)
    def load_team_hitter_workload(team_id, date_str_inner):
        if not team_id:
            return {}
        workload_rows = E.get_team_hitter_workload(team_id, date_str_inner)
        return {r["player_id"]: r.get("consecutive_games_started") for r in workload_rows}

    rows, meta = E.build_slate(date_str, fip_constant)
    sc, k = SC.load_cached()
    wx = WX.load_slate_weather(tuple((m.get("venue_id"), m.get("game_date"), m.get("venue")) for m in meta))

    # Split stat overrides -- when venue_split or time_split is set, replace each pitcher's
    # full-season stat (and each hitter's _stat) with their filtered game log, so the model
    # computes probabilities against what this player actually does in THIS type of game.
    # Falls back to full-season silently when the split sample is below MIN_SPLIT_STARTS (5).
    # The _split_label attached here flows through to the Why column so every play shows
    # which data source was used -- never a silent substitution.
    season = int(date_str[:4])
    if venue_split or time_split:
        # Compute label base first so it's available in the loops below
        split_parts = [p for p in [venue_split, time_split] if p]
        split_label_base = "/".join(split_parts) if split_parts else None

        # Pitcher splits: replace pm.stat in meta for each starter
        for m in meta:
            for pm_attr in ("home_pm", "away_pm"):
                pm = m.get(pm_attr)
                if pm is None or pm.id is None or not pm.stat:
                    continue
                pitcher_team_id = m.get("home_id") if pm_attr == "home_pm" else m.get("away_id")
                split_stat, n = E.get_pitcher_split_stat(
                    pm.id, season, date_str,
                    venue=venue_split, time_of_day=time_split,
                    team_id=pitcher_team_id)
                if split_stat is not None:
                    import dataclasses
                    m[pm_attr] = dataclasses.replace(pm, stat=split_stat)
                    m[f"_{pm_attr}_split_n"] = n
                    m[f"_{pm_attr}_split_label"] = f"{split_label_base} split ({n} starts)"
                else:
                    m[f"_{pm_attr}_split_label"] = None

        # Hitter splits: replace _stat on each row
        for r in rows:
            pid = r.get("_pid")
            if not pid:
                continue
            split_stat, n = E.get_hitter_split_stat(
                pid, season, date_str,
                venue=venue_split, time_of_day=time_split)
            if split_stat is not None:
                r["_stat"] = split_stat
                r["_split_n"] = n
                r["_split_label"] = f"{split_label_base} split ({n} games)"
            else:
                r["_split_label"] = None
    else:
        split_label_base = None
        for r in rows:
            r["_split_label"] = None

    # Real sportsbook lines -- one batch fetch for all 17 real markets across every game on the
    # slate, feeding every probability the pipeline computes downstream. Extracted into
    # fetch_mlb_real_lines (see its own docstring) so this exact fetch is a single, shared
    # function every MLB page can call, not logic that lives only inside this one function.
    real_lines, real_offers, available_books = fetch_mlb_real_lines(
        date_str, odds_api_key, preferred_book)

    # Starter rest, added directly on request -- one cached fetch per real starter (home/away
    # per game), not per hitter row. Attached to meta (home_days_rest/away_days_rest) for
    # build_pitcher_projection_rows' own use, and mirrored into a pitcher_id -> days_rest lookup
    # so every hitter row can carry its OPPOSING starter's rest via the same _opp_pid it already
    # has -- the same per-row metadata convention as _opp_stat.
    rest_by_pitcher_id: Dict[int, Optional[int]] = {}
    for m in meta:
        home_pid = m["home_pm"].id
        away_pid = m["away_pm"].id
        m["home_days_rest"] = load_starter_rest(home_pid, m.get("home_id"), date_str)
        m["away_days_rest"] = load_starter_rest(away_pid, m.get("away_id"), date_str)
        if home_pid is not None:
            rest_by_pitcher_id[home_pid] = m["home_days_rest"]
        if away_pid is not None:
            rest_by_pitcher_id[away_pid] = m["away_days_rest"]
    # Hitter workload, added directly on request: fetched once per DISTINCT team (not per
    # hitter row) since every hitter on the same team shares the same team-level fetch, same
    # cost-efficiency posture as the pitcher-side rest/fatigue fetches above.
    workload_by_team: Dict[Any, Dict[int, Optional[int]]] = {}
    for r in rows:
        w = wx.get(r.get("_venue_id"))
        r["_weather_hr"] = w["hr_factor"] if w else 1.0
        if w:                              # keep the pieces so the inspector can decompose weather
            r["_wx_temp"] = w.get("temp_f")
            r["_wx_outwind"] = w.get("out_wind_mph", 0.0)
            r["_wx_desc"] = w.get("wind_desc")
            r["_wx_roof"] = w.get("roof", "open")
        r["_opp_days_rest"] = rest_by_pitcher_id.get(r.get("_opp_pid"))
        team_id = r.get("_team_id")
        if team_id not in workload_by_team:
            workload_by_team[team_id] = load_team_hitter_workload(team_id, date_str)
        r["_consecutive_games_started"] = workload_by_team[team_id].get(r.get("_pid"))
    P.enrich_hitter_rows(rows, seed=7, statcast=sc, statcast_k=k, real_lines=real_lines)
    pitcher_rows = P.build_pitcher_projection_rows(rows, meta, seed=11, real_lines=real_lines)
    plays = P.build_best_bets(rows, pitcher_rows, offers=real_offers, preferred_book=preferred_book)

    # Re-price the top hitter-market plays using their real vs-starter/vs-bullpen exposure — see
    # apply_bullpen_blend_to_top_plays' own docstring for the full reasoning and the real,
    # confirmed finding this was built from. Scoped to top_n=30 for real cost reasons.
    rows_by_pid = {r.get("_pid"): r for r in rows}
    P.apply_bullpen_blend_to_top_plays(
        plays, rows_by_pid,
        get_bullpen_stat_fn=lambda tid, ex: load_bullpen_aggregate_for_blend(tid, ex, fip_constant),
        get_bullpen_fatigue_fn=lambda tid, ex: load_bullpen_fatigue_for_blend(tid, ex, date_str),
        statcast=sc, statcast_k=k, seed=7, top_n=30, real_lines=real_lines)

    return rows, meta, plays, available_books


@st.cache_data(ttl=300, show_spinner=False, max_entries=32)   # Nov 20: bounded memory under load
def load_mlb_best_bets_board(date_str: str, fip_constant: float,
                             preferred_book: str = O.DEFAULT_BOOK,
                             venue_split: Optional[str] = None,
                             time_split: Optional[str] = None):
    """Build the full MLB best-bets board with optional split filtering.
    Returns (plays, meta, available_books).

    A REAL, CONFIRMED FIX, not the original design: this function used to be uncached at this
    layer, relying only on build_mlb_board's own cache below it -- but attach_team_trend right
    after that call makes real, uncached, per-unique-team network fetches (two real calls to
    get_team_recent_form per team, confirmed directly by reading that function) that ran in
    full every single time, even on a real build_mlb_board cache hit. Confirmed as a real,
    reported slowness (Command Center specifically), and confirmed as a real, shared cost
    across six separate real callers of this function and its sibling below (Command Center,
    Best Bets, Highlights, Graded Picks, Suggested Parlays, Speculative Basket) -- each one was
    independently paying this same real per-team cost. Caching the WHOLE function here, same
    300s TTL as build_mlb_board itself, means attach_team_trend's own real work is now genuinely
    shared across all six real callers too, not just the board-build part underneath it."""
    rows, meta, plays, available_books = build_mlb_board(
        date_str, fip_constant, get_odds_api_key(), preferred_book,
        venue_split, time_split)
    attach_team_trend("MLB", plays, rows, date_str)
    return plays, meta, available_books


@st.cache_data(ttl=300, show_spinner=False)
def load_mlb_graded_picks_board(date_str: str, fip_constant: float,
                                preferred_book: str = O.DEFAULT_BOOK,
                                venue_split: Optional[str] = None,
                                time_split: Optional[str] = None):
    """Same as load_mlb_best_bets_board but also returns raw hitter rows.
    Returns (plays, meta, rows, available_books).

    Same real fix, same real reasoning, as load_mlb_best_bets_board directly above -- see that
    function's own docstring for the full, confirmed cause."""
    rows, meta, plays, available_books = build_mlb_board(
        date_str, fip_constant, get_odds_api_key(), preferred_book,
        venue_split, time_split)
    attach_team_trend("MLB", plays, rows, date_str)
    return plays, meta, rows, available_books


def filter_by_split_situation(plays: List[Dict],
                               venue_split: Optional[str],
                               time_split: Optional[str]) -> List[Dict]:
    """When a venue or time split is active, filter plays to only those where the player
    is actually in that situation TONIGHT -- not just where their historical split stats
    were used. A player whose away/night stats were used to compute the probability should
    only appear on the board when they're actually the away team in a night game tonight.

    This is the display filter that complements the model-side split stat substitution:
    - Model side: recomputes probabilities using filtered game logs (already done)
    - Display side: shows only plays where the player is in that situation tonight (this)

    Without this, 'Away + Night' shows home-team players whose away/night historical stats
    happened to be strong -- but they're not actually in that situation tonight.

    venue_split: 'home', 'away', or None. time_split: 'day', 'night', or None.
    When both None, returns plays unchanged."""
    if not venue_split and not time_split:
        return plays

    filtered = []
    for p in plays:
        is_home = p.get("_is_home")
        is_day = p.get("_is_day_game")

        # Venue filter: skip if we know the player's situation and it doesn't match
        if venue_split == "home" and is_home is False:
            continue
        if venue_split == "away" and is_home is True:
            continue
        # If _is_home is None (unknown), include the play -- never silently drop unknowns

        # Time filter: skip if we know and it doesn't match
        if time_split == "day" and is_day is False:
            continue
        if time_split == "night" and is_day is True:
            continue

        filtered.append(p)
    return filtered


# What the last real fetch for (sport, date) found out — events listed, games that came back empty, per-game errors,
# or the listing error itself — so Slip Lab can say WHY there are no lines instead of showing nothing. Written by
# fetch_generic_offers (a cache hit leaves the earlier entry in place, which is still the right answer).
_FETCH_INFO: Dict[Tuple[str, str], Dict] = {}


def generic_fetch_info(sport_key: str, date_str: str) -> Optional[Dict]:
    return _FETCH_INFO.get((sport_key, date_str))


# Nov 28 (owner: "yes speed up"): lines and reads saved 10 minutes (was 5) -- the Pick'em board rebuilt them on most
# visits; warm-pickem.yml opens it every 10 minutes. Prices can be up to 10 minutes old (owner accepted).
# Nov 30 (owner: every page at an A; live profile: Pick'em spent 8 of 11 s and the Analyst Desk 3 s waiting on the odds
# feed): the props fetches keep one copy per sport and day in this process. Under ODDS_FRESH_S it is used as is; up to
# ODDS_STALE_S it is shown at once while a background thread fetches fresh prices for the next visitor (one refresh
# per key at a time); older, the visit waits for the feed. Same memory as the 10-minute cache it replaces.
ODDS_FRESH_S = 600
ODDS_STALE_S = 1800
ODDS_MAX_KEYS = 12             # live objects, bigger than the old cache's pickles: today's sports only
_ODDS: Dict[Tuple, Tuple[float, List[Dict]]] = {}
_ODDS_REFRESHING: set = set()
_ODDS_LOCK = __import__("threading").Lock()


def _swr(key: Tuple, fetch, now: Optional[float] = None) -> List[Dict]:
    import threading
    import time as _t
    now = _t.time() if now is None else now
    hit = _ODDS.get(key)
    if hit is not None:
        age = now - hit[0]
        if age <= ODDS_FRESH_S:
            return hit[1]
        if age <= ODDS_STALE_S:
            with _ODDS_LOCK:
                go = key not in _ODDS_REFRESHING
                _ODDS_REFRESHING.add(key)
            if go:
                def work():
                    try:
                        _odds_put(key, fetch())
                    except Exception:                           # noqa: BLE001 -- the old copy stays
                        pass
                    finally:
                        _ODDS_REFRESHING.discard(key)
                threading.Thread(target=work, daemon=True, name="odds-refresh").start()
            return hit[1]
    v = fetch()
    _odds_put(key, v)
    return v


def _odds_put(key: Tuple, v: List[Dict]) -> None:
    import time as _t
    with _ODDS_LOCK:
        _ODDS[key] = (_t.time(), v)
        while len(_ODDS) > ODDS_MAX_KEYS:
            _ODDS.pop(next(iter(_ODDS)))


def _clear_odds() -> None:
    _ODDS.clear()


def fetch_generic_offers(sport_key: str, date_str: str, api_key: str) -> List[Dict]:
    """The ONE real-offers fetch for every non-MLB sport (MLB has fetch_mlb_real_lines): kept per process (see _swr),
    so load_generic_best_bets_board and Slip Lab — which needs the raw per-book offers, not just the plays built from
    them — share a single Odds API spend instead of each paying for the same slate. Raises on failure (callers
    already have their own fail-soft handling)."""
    return _swr(("generic", sport_key, date_str), lambda: _fetch_generic_offers(sport_key, date_str, api_key))


fetch_generic_offers.clear = _clear_odds                       # the st.cache_data API callers use


def _fetch_generic_offers(sport_key: str, date_str: str, api_key: str) -> List[Dict]:
    sport = sports.get(sport_key)
    try:
        offers, info = O.fetch_slate_props(date_str, api_key, list(sport.markets), sport=sport.odds_sport_key)
    except Exception as exc:                                    # noqa: BLE001 — recorded for the page, then raised as before
        _FETCH_INFO[(sport_key, date_str)] = {"listing_error": str(exc)[:200]}
        raise
    _FETCH_INFO[(sport_key, date_str)] = info
    _keep_offers(sport_key, date_str, offers)
    return offers


def fetch_pickem_extra_offers(sport_key: str, date_str: str, api_key: str,
                              event_ids: Optional[Tuple[str, ...]] = None) -> List[Dict]:
    """Nov 18: the Pick'em Board's own fetch -- Underdog, Dabble, ParlayPlay and the Novig / ProphetX exchanges
    (odds_api.PICKEM_EXTRA_FETCH, 5 books = one region's credits a market). Only the Pick'em Board pays for it; the
    boards' main fetch is unchanged. Fails soft to [] (the board still works from the main fetch). Kept per process
    like fetch_generic_offers (Nov 30)."""
    return _swr(("pickem", sport_key, date_str, event_ids),
                lambda: _fetch_pickem_extra_offers(sport_key, date_str, api_key, event_ids))


fetch_pickem_extra_offers.clear = _clear_odds


def _fetch_pickem_extra_offers(sport_key: str, date_str: str, api_key: str,
                               event_ids: Optional[Tuple[str, ...]] = None) -> List[Dict]:
    sport = sports.get(sport_key)
    try:
        offers, _info = O.fetch_slate_props(date_str, api_key, list(sport.markets), sport=sport.odds_sport_key,
                                            bookmakers=list(O.PICKEM_EXTRA_FETCH),
                                            event_ids=list(event_ids) if event_ids is not None else None)
        return offers
    except Exception:                                           # noqa: BLE001
        return []


PICKEM_OFFERS_KEY = "pkoffers:{sport}:{date}"
PICKEM_FRESH_MIN = 10          # the owner accepted prices up to 10 minutes old (Nov 28)


def pickem_offers(sport_key: str, date_str: str, api_key: str, get=None, put=None, fetch=None,
                  now=None) -> List[Dict]:
    """Nov 29 (audit: Pick'em took 16 s on a first visit, 9 s of it the odds feed): the sportsbooks' props and the
    pick'em apps' lines, merged, saved in the model database for PICKEM_FRESH_MIN minutes. Either site's visit (or the
    10-minute warm run) fetches; every other visit in that window, on either site, reads the saved copy."""
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    k = PICKEM_OFFERS_KEY.format(sport=sport_key, date=date_str)
    try:
        if get is None or put is None:
            import model_store as MS
            get, put = get or MS.get_setting, put or MS.save_setting
        rec = get(k, None) or {}
        at = datetime.fromisoformat(str(rec.get("at"))) if rec.get("at") else None
        if at is not None and at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if rec.get("offers") and at is not None and 0 <= (now - at).total_seconds() <= PICKEM_FRESH_MIN * 60:
            return rec["offers"]
    except Exception:                                           # noqa: BLE001
        put = None
    if fetch is None:
        def fetch():
            main = fetch_generic_offers(sport_key, date_str, api_key)
            # Nov 18: only the games the books already posted props for (college basketball lists 70+ games a night)
            ids = tuple(sorted({o["event_id"] for o in main if o.get("event_id")}))
            return merge_offers(main, fetch_pickem_extra_offers(sport_key, date_str, api_key, ids))
    offers = fetch()
    if offers and put is not None:
        try:
            put(k, {"at": now.isoformat(timespec="seconds"), "offers": offers})
        except Exception:                                       # noqa: BLE001
            pass
    return offers


def merge_offers(*groups: List[Dict]) -> List[Dict]:
    """One offer per (market, player, line) across fetches: book prices and pick'em lines combined."""
    out: Dict[Tuple, Dict] = {}
    for g in groups:
        for o in g or []:
            k = (o.get("market"), o.get("player"), o.get("point"))
            slot = out.get(k)
            if slot is None:
                slot = out[k] = {**o, "over": dict(o.get("over") or {}), "under": dict(o.get("under") or {})}
                if o.get("pickem"):
                    slot["pickem"] = {b: dict(v) for b, v in o["pickem"].items()}
                continue
            slot["over"].update({b: v for b, v in (o.get("over") or {}).items() if b not in slot["over"]})
            slot["under"].update({b: v for b, v in (o.get("under") or {}).items() if b not in slot["under"]})
            for b, v in (o.get("pickem") or {}).items():
                slot.setdefault("pickem", {}).setdefault(b, {}).update(v)
            for m in ("commence_time", "home_team", "away_team", "event_id"):
                if slot.get(m) is None and o.get(m) is not None:
                    slot[m] = o[m]
    return list(out.values())


# Nov 16: the long-shots scan runs right after warm-slates builds the boards, in a new process -- and paid for the
# whole props slate a second time. A scheduled job's fetch is now kept (one saved copy per sport and day), and the
# scan reads it when it is fresh. Only jobs save (GITHUB_ACTIONS): the apps keep their own 5-minute cache.
OFFERS_KEY = "slate_offers:{sport}:{date}"
OFFERS_FRESH_MIN = 45


def _keep_offers(sport_key: str, date_str: str, offers: List[Dict]) -> None:
    import os
    if not offers or not os.environ.get("GITHUB_ACTIONS"):
        return
    try:
        from datetime import datetime, timezone
        import model_store as MS
        MS.save_setting(OFFERS_KEY.format(sport=sport_key, date=date_str),
                        {"at": datetime.now(timezone.utc).isoformat(), "offers": offers})
    except Exception:                                           # noqa: BLE001
        pass


def saved_offers(sport_key: str, date_str: str, max_age_min: float = OFFERS_FRESH_MIN, now=None,
                 get=None) -> Optional[List[Dict]]:
    """The props offers a scheduled job saved for this slate, if no older than `max_age_min`; else None."""
    from datetime import datetime, timezone
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        got = get(OFFERS_KEY.format(sport=sport_key, date=date_str))
        if not got or not got.get("offers"):
            return None
        at = datetime.fromisoformat(str(got["at"]))
        at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        age = ((now or datetime.now(timezone.utc)) - at).total_seconds() / 60.0
        return got["offers"] if 0 <= age <= max_age_min else None
    except Exception:                                           # noqa: BLE001
        return None


def recent_offers(sport_key: str, date_str: str, api_key: str) -> List[Dict]:
    """Saved offers when fresh (no credits), else a live fetch."""
    got = saved_offers(sport_key, date_str)
    return got if got is not None else fetch_generic_offers(sport_key, date_str, api_key)


# --------------------------------------------------------------------------- one model on every page (Oct 28)
# Sports whose pick pages read players through the Player props model (slate_props) instead of the older
# recent-games resample. NBA first: it has the league-wide box-score sample the matchup factor needs.
PROPS_MODEL_SPORTS = ("NBA", "NFL", "NCAAF", "NHL", "NCAAMB")   # Oct 29: football + hockey; Nov 18: college hoops
# Nov 18 (research/coverage.py): college basketball's board ran on the older recent-games engine, so its 400+ nightly
# plays were never saved, graded, tagged or calibrated -- 325 posted book lines in two weeks, none read by the model.
# It now reads each game the way Position Matchups does (the two teams' own games; 360 teams is too many to rank).


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_slate_game_lines_cached(sport_key: str, date_str: str, api_key: str) -> List[Dict]:
    """Every game's spread and total (2 Odds API credits a game, kept 30 minutes) -- the game environment Player
    props folds into each projection."""
    try:
        games, _info = O.fetch_slate_game_lines(date_str, api_key, sport=sports.get(sport_key).odds_sport_key)
        return games
    except Exception:                                           # noqa: BLE001 -- neutral environment instead
        return []


@st.cache_data(ttl=900, show_spinner=False)
def load_props_model_inputs(sport_key: str, date_str: str, teams: tuple) -> Dict:
    """The league player-game sample (this season + the end of last), each team's injuries and rest -- exactly
    what Position Matchups' Player props reads. `teams` is ((team id, abbreviation), ...)."""
    import position_data as PD
    eng = sports.get(sport_key).engine
    sample = PD.nba_league_props_sample(date_str)
    injuries, rest = {}, {}
    for tid, abbr in teams:
        injuries[tid] = PD._injury_map(eng, abbr)
        try:
            rest[tid] = (eng.get_team_rest_info(tid, date_str) or {}).get("rest_days")
        except Exception:                                       # noqa: BLE001
            rest[tid] = None
    charts = PD.depth_charts(sport_key, [t for t, _a in teams])
    return {"sample": sample, "injuries": injuries, "rest": rest, "charts": charts}


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_game_lines_by_label(sport_key: str, date_str: str, api_key: str, games_json: str) -> Dict:
    """{game label: props_odds.game_lines} -- spread, total and moneyline for every game on the slate from ONE
    sport-wide request (3 credits), matched to each game the way Position Matchups matches it."""
    import json
    import position_lines as PL
    import props_odds as PO
    try:
        events, _hdr = O.fetch_sport_game_lines(api_key, sport=sports.get(sport_key).odds_sport_key)
    except Exception:                                           # noqa: BLE001 -- neutral environment instead
        return {}
    out = {}
    for g in json.loads(games_json):
        ev = PL.match_event(events, g["home"], g["away"])
        if ev:
            out[g["label"]] = PO.game_lines(ev)
    return out


@st.cache_data(ttl=900, show_spinner=False)
def load_family_bundles(sport_key: str, date_str: str, labels: tuple) -> Dict:
    """{label: position_data game bundle} for the football / hockey games on the slate -- the same bundles
    Position Matchups builds for one game at a time."""
    from concurrent.futures import ThreadPoolExecutor
    import position_data as PD
    games = [g for g in PD.list_games(sport_key, date_str) if g["label"] in set(labels)]

    def one(g):
        try:
            return g["label"], PD.load_bundle(sport_key, date_str, g)
        except Exception:                                       # noqa: BLE001 -- that game falls back to the old engine
            return g["label"], None
    with ThreadPoolExecutor(max_workers=6) as ex:
        return {lab: b for lab, b in ex.map(one, games) if b}


def slate_reads_for(sport_key: str, date_str: str, meta: List[Dict], offers: List[Dict],
                    preferred_book: Optional[str]) -> Optional[Dict]:
    """The Player props reads for every game on the slate, or None when this sport isn't on the shared model yet
    or there are no book lines to read against."""
    if sport_key not in PROPS_MODEL_SPORTS or not offers or not meta:
        return None
    # Nov 21 (page audit: Long Shots on NCAA Football peaked at 4.1 GB): in the app, every caller reads the warm job's
    # saved reads first, and the heavy sports never compute them here.
    if _heavy_guard():
        _saved = saved_reads(sport_key, date_str)
        if _saved:
            return _saved
        if sport_key in HEAVY_BOARDS:
            return None
    import json
    import position_data as PD
    import position_lines as PL
    import position_matchups as PM
    import slate_props as SP
    if sport_key == "NCAAMB":
        reads = _ncaamb_reads(date_str, meta, offers, preferred_book)
        _snapshot(sport_key, date_str, reads)
        reads = _with_display_names(sport_key, reads) or None
        _save_reads(sport_key, date_str, reads)
        return reads
    if PM.FAMILY_BY_SPORT.get(sport_key) in ("football", "hockey"):
        labels = tuple(sorted({m.get("label") for m in meta if m.get("label")}))
        games = [g for g in PD.list_games(sport_key, date_str) if g["label"] in set(labels)]
        # Only games the books posted player props for (a college Saturday lists 60+ games; props come for a few).
        posted = list({(o.get("home_team"), o.get("away_team")): {"home_team": o.get("home_team"),
                                                                  "away_team": o.get("away_team")}
                       for o in offers if o.get("home_team")}.values())
        if posted:
            games = [g for g in games if PL.match_event(posted, g["home"], g["away"])]
        if not games:
            return None
        labels = tuple(sorted(g["label"] for g in games))
        api_key = get_odds_api_key()
        gjson = json.dumps([{k: g.get(k) for k in ("label", "home", "away")} for g in games])
        lines = fetch_game_lines_by_label(sport_key, date_str, api_key, gjson) if api_key else {}
        bundles = load_family_bundles(sport_key, date_str, labels)
        reads = SP.family_slate_reads(sport_key, games, bundles, offers, lines,
                                      book=None if preferred_book in (None, "best") else preferred_book)
        _snapshot(sport_key, date_str, reads)
        reads = _with_display_names(sport_key, reads) or None
        _save_reads(sport_key, date_str, reads)
        return reads
    teams = tuple(sorted({(SP._int_or(m.get(f"{s}_id")), m.get(f"{s}_abbr")) for m in meta for s in ("home", "away")},
                         key=lambda t: str(t[0])))
    inputs = load_props_model_inputs(sport_key, date_str, teams)
    api_key = get_odds_api_key()
    lines = fetch_slate_game_lines_cached(sport_key, date_str, api_key) if api_key else []
    book = None if preferred_book in (None, "best") else preferred_book
    reads = SP.slate_reads(meta, inputs["sample"], offers, book=book, injuries=inputs["injuries"],
                           rest=inputs["rest"], game_lines=lines, sport=sport_key, charts=inputs.get("charts"))
    _snapshot(sport_key, date_str, reads)
    reads = _with_display_names(sport_key, reads) or None
    _save_reads(sport_key, date_str, reads)
    return reads


def _ncaamb_reads(date_str: str, meta: List[Dict], offers: List[Dict], preferred_book: Optional[str]) -> Dict:
    """College basketball props reads, game by game: each game's bundle (position_data.load_basketball -- the two teams'
    own games, last season's end early on, this season's rosters) feeds the same Player props model as the NBA."""
    import json
    import position_data as PD
    import position_lines as PL
    import slate_props as SP
    labels = {m.get("label") for m in meta if m.get("label")}
    games = [g for g in PD.list_games("NCAAMB", date_str) if g["label"] in labels]
    posted = list({(o.get("home_team"), o.get("away_team")): {"home_team": o.get("home_team"),
                                                              "away_team": o.get("away_team")}
                   for o in offers if o.get("home_team")}.values())
    games = [g for g in games if PL.match_event(posted, g["home"], g["away"])] if posted else []
    if not games:
        return {}
    bundles = load_family_bundles("NCAAMB", date_str, tuple(sorted(g["label"] for g in games)))
    api_key = get_odds_api_key()
    gjson = json.dumps([{k: g.get(k) for k in ("label", "home", "away")} for g in games])
    lines = fetch_game_lines_by_label("NCAAMB", date_str, api_key, gjson) if api_key else {}
    eng = sports.get("NCAAMB").engine
    book = None if preferred_book in (None, "best") else preferred_book
    out: Dict = {}
    for g in games:
        b = bundles.get(g["label"])
        props = (b or {}).get("props") or {}
        if not props.get("cur_pgames") and not props.get("prior_pgames"):
            continue
        home, away = SP._int_or(g.get("home_id")), SP._int_or(g.get("away_id"))
        rot = props.get("rotation") or {}
        game_meta = {"label": g["label"], "home_id": home, "away_id": away, "home_name": g.get("home"),
                     "away_name": g.get("away")}
        inj = {}
        for tid, abbr in ((home, g.get("home_abbr")), (away, g.get("away_abbr"))):
            try:
                inj[tid] = PD._injury_map(eng, abbr) if abbr else {}
            except Exception:                                   # noqa: BLE001
                inj[tid] = {}
        rest = {t: (props.get("rest") or {}).get(t, {}).get("rest_days") for t in (home, away)}
        try:
            r = SP.slate_reads([game_meta], {"cur": props.get("cur_pgames") or [], "prior": props.get("prior_pgames") or []},
                               offers, book=book, injuries=inj, rest=rest, game_lines=lines, sport="NCAAMB")
        except Exception:                                       # noqa: BLE001 -- one game never sinks the board
            continue
        keep = {p.get("pid") for t in (home, away) for p in (rot.get(t) or [])}
        for k, row in r.items():
            if not keep or row.get("pid") in keep:              # this season's roster only (bundle's rotation)
                row.setdefault("game_date", g.get("game_date"))
                out[k] = row
    return out


READS_KEY = "READS:{sport}"


def _save_reads(sport_key: str, date_str: str, reads) -> None:
    """Nov 21: a college sport's reads, saved by the warm job's board build for the pages that need reads (the
    Pick'em Board, the Edge Board) -- computing them takes ~4 GB, far past the Cloud app's memory."""
    if not reads or _in_app():                                  # every sport: the pages read it before computing
        return
    try:
        import slate_store as SS
        if not SS._off():
            SS.save(READS_KEY.format(sport=sport_key), date_str, reads)
    except Exception:                                           # noqa: BLE001
        pass


def props_team_ids(sport_key: str, date_str: str) -> Optional[set]:
    """Nov 21 (page audit): the team ids of the games the books posted player props for, from the warm job's saved
    board -- a big slate's pages (college basketball: 300 teams) work on these only. None without a saved board."""
    sb = saved_board(sport_key, date_str, O.DEFAULT_BOOK)
    if not sb or not sb[1]:
        return None
    return {str(m.get(k)) for m in sb[1] for k in ("home_id", "away_id") if m.get(k) is not None}


READS_FRESH_S = 5400    # Nov 30: warm-slates saves hourly but GitHub often starts it late; past 60 minutes a visit
                        # rebuilt the reads itself (seconds) -- 90 minutes covers the late start


def saved_reads(sport_key: str, date_str: str) -> Optional[Dict]:
    try:
        import slate_store as SS
        blob = SS.load(READS_KEY.format(sport=sport_key), date_str,
                       max_age=SS.HEAVY_FRESH_S if sport_key in HEAVY_BOARDS else READS_FRESH_S)
        return SS.decode(blob) if blob is not None else None
    except Exception:                                           # noqa: BLE001
        return None


def _snapshot(sport_key: str, date_str: str, reads) -> None:
    """Keep what the model said before each game started, for the Postgame Review (model_store). Never fails a page."""
    try:
        import model_store as MS
        MS.save_reads(sport_key, date_str, reads or {})
    except Exception:                                           # noqa: BLE001
        pass


def _with_display_names(sport_key: str, reads: Dict) -> Dict:
    """Each read's market named the way this sport's pick pages name it (their filters and defaults use it)."""
    spec = getattr(sports.get(sport_key).projections, "_MARKET_SPEC", {}) or {}
    for (_pid, mk), row in (reads or {}).items():
        if mk in spec:
            row["market"] = spec[mk][1]
    return reads


def compose_board(sport_key: str, reads: Optional[Dict], rows: List[Dict], legacy_plays: List[Dict]) -> List[Dict]:
    """The pick pages' plays: Player props reads for every market they cover, the older engine (placeholder lines
    dropped) for markets the props model doesn't have."""
    import slate_props as SP
    if not reads:
        return drop_placeholder_plays(legacy_plays)
    covered = {row.get("market") for row in reads.values()}
    rest = [p for p in drop_placeholder_plays(legacy_plays) if p.get("Market") not in covered]
    return SP.plays(reads, rows, sport_key) + rest


@st.cache_data(ttl=600, show_spinner=False, max_entries=32)
def load_slate_reads(sport_key: str, date_str: str, preferred_book: str = O.DEFAULT_BOOK) -> Optional[Dict]:
    """slate_reads_for with its own slate + offers fetch (both shared with Best Bets through their caches), for
    pages that build their own board (Edge Board).

    Nov 18: cached (the Pick'em Board rebuilt every read on each click), and a big slate (college basketball, 71 games
    and 2,200 roster spots tonight) builds only the games the books posted props for -- the full build never finished
    on the Pick'em Board's 'Reading the apps' lines' spinner."""
    if sport_key not in PROPS_MODEL_SPORTS:
        return None
    api_key = get_odds_api_key()
    if not api_key:
        return None
    sport = sports.get(sport_key)
    if _heavy_guard():                                      # Nov 21: every sport reads the saved copy first
        _saved = saved_reads(sport_key, date_str)
        if _saved:
            return _saved
    if sport_key in HEAVY_BOARDS and _heavy_guard():
        # Nov 21 (owner: the site crashed switching the Pick'em Board to NCAA Football): building a college slate and
        # its reads here takes ~4 GB -- the Cloud app runs out of memory and dies for everyone. The warm job saves the
        # reads with each board build (_save_reads); nothing saved yet = no reads (the page says so), never a build.
        return saved_reads(sport_key, date_str) or {}
    elif sport_key in BIG_SLATE_SPORTS:
        _rows, meta = _big_slate_props_games(sport, sport_key, date_str, api_key)
        if not meta:
            return {}
    else:
        _rows, meta = sport.engine.build_slate(date_str)
    try:
        offers = fetch_generic_offers(sport_key, date_str, api_key)
    except Exception:                                           # noqa: BLE001
        return None
    return slate_reads_for(sport_key, date_str, meta, offers, preferred_book)


def drop_placeholder_plays(plays: List[Dict]) -> List[Dict]:
    """When the books have posted lines for the slate, a play measured against the platform's placeholder line
    (22.5 points for a bench player...) isn't a bet -- only real-line plays stay on the boards."""
    if any(p.get("LineSource") == "book" for p in plays):
        return [p for p in plays if p.get("LineSource") != "default"]
    return plays


BIG_SLATE_SPORTS = ("NCAAMB",)


def _big_slate_props_games(sport, sport_key: str, date_str: str, api_key: Optional[str]):
    """(rows, meta) for only the games the books posted player props for; nothing when none are posted (no key,
    no lines yet) -- a board without book lines has nothing to bet anyway."""
    if not api_key or not sport.markets:
        return [], []
    try:
        offers = fetch_generic_offers(sport_key, date_str, api_key)
    except Exception:                                           # noqa: BLE001
        return [], []
    posted = list({(o.get("home_team"), o.get("away_team")): {"home_team": o.get("home_team"),
                                                              "away_team": o.get("away_team")}
                   for o in offers if o.get("home_team")}.values())
    if not posted:
        return [], []
    import position_lines as PL
    return sport.engine.build_slate(
        date_str, keep=lambda g: bool(PL.match_event(posted, g.get("home_name"), g.get("away_name"))))


# --------------------------------------------------------------------------- saved boards (Nov 20)
# Owner: the app kept crashing Streamlit's memory -- the last time on college football's Command Center. One college
# football board build measured ~1 GB and 31 minutes (research/board_memory.py: 70 games, every player's logs), on an
# app whose whole allowance is a few GB. The warm-slates job already builds every props board hourly on GitHub's
# machines and kept only Today's-best rows. Now it keeps the whole finished board (plays + games + books + offers,
# compressed: a few hundred KB) and the app loads that instead of building -- seconds, a few MB. The app still builds
# live when no saved board is fresh enough (a new day before the first warm run, another book).
BOARD_FRESH_S = 4500                     # 75 minutes: the warm job runs hourly
HEAVY_BOARDS = ("NCAAF", "NCAAMB", "NFL")   # Nov 21: NFL's reads measured 2.1 GB on a Sunday slate       # too big to build in the app: an older same-day board beats a crash
HEAVY_STALE_OK_S = 6 * 3600


def _board_key(sport_key: str, book: str) -> str:
    return f"BOARD:{sport_key}:{book}"


def saved_board(sport_key: str, date_str: str, book: str, now: Optional[float] = None):
    """(plays, meta, books, offers, diag) from the last warm build, or None."""
    import base64
    import time as _t
    from datetime import datetime as _dt, timezone as _tz
    import slate_store as SS
    if SS._off() or os.environ.get("H2_BOARD_LIVE"):
        return None
    try:
        import model_store as MS
        row = MS.load_slate(_board_key(sport_key, book), date_str)
        if not row:
            return None
        ts = _dt.fromisoformat(str(row["ts"]))
        age = (now or _t.time()) - (ts if ts.tzinfo else ts.replace(tzinfo=_tz.utc)).timestamp()
        past = date_str < SS._today_et()
        if not (past or age < BOARD_FRESH_S or (sport_key in HEAVY_BOARDS and age < HEAVY_STALE_OK_S)):
            return None
        out = SS.decode(base64.b64decode(row["payload"]))
        try:
            st.session_state[f"_board_saved_at_{sport_key}_{date_str}"] = str(row["ts"])
        except Exception:                                       # noqa: BLE001
            pass
        return out
    except Exception:                                           # noqa: BLE001 -- a bad copy: build instead
        return None


def save_board(sport_key: str, date_str: str, book: str, value) -> None:
    import base64
    import slate_store as SS
    if SS._off():
        return
    try:
        import model_store as MS
        MS.save_slate(_board_key(sport_key, book), date_str, base64.b64encode(SS.encode(value)).decode())
    except Exception:                                           # noqa: BLE001 -- saving is a bonus
        pass


@st.cache_data(ttl=300, show_spinner=False, max_entries=32)   # Nov 20: bounded memory under load
def load_generic_best_bets_board(sport_key: str, date_str: str,
                                 preferred_book: str = O.DEFAULT_BOOK) -> tuple:
    """The board: the warm job's saved copy when fresh (saved_board), else built here (build_generic_board)."""
    saved = saved_board(sport_key, date_str, preferred_book)
    if saved is not None:
        plays, meta, books, offers, diag = saved
        try:
            st.session_state[f"_real_lines_diag_{sport_key}_{date_str}"] = diag
            st.session_state[f"_real_offers_{sport_key}_{date_str}"] = offers
        except Exception:                                       # noqa: BLE001
            pass
        return plays, meta, books
    # Nov 20 (owner: the app crashed again opening college basketball, then college football, before the first saved
    # board existed): inside the app, the two heavy sports are never built live -- the page says the board is on its
    # way instead. Scripts (no Streamlit runtime) still build.
    if sport_key in HEAVY_BOARDS and _heavy_guard():
        try:
            st.session_state[f"_board_pending_{sport_key}"] = True
        except Exception:                                       # noqa: BLE001
            pass
        return [], [], list(O.US_BOOKS.keys())
    return build_generic_board(sport_key, date_str, preferred_book)


def _heavy_guard() -> bool:
    """In the Cloud app (not a job, not a test run, not H2_BOARD_LIVE): heavy boards and reads are never built here."""
    return _in_app() and not os.environ.get("H2_BOARD_LIVE") and "PYTEST_CURRENT_TEST" not in os.environ


def _in_app() -> bool:
    try:
        from streamlit import runtime
        return runtime.exists()
    except Exception:                                           # noqa: BLE001
        return False


def board_pending_note(sport_key: str, date_str: str, book: str = O.DEFAULT_BOOK) -> None:
    """The message a page shows when a heavy sport's board hasn't been saved yet."""
    try:
        if sport_key in HEAVY_BOARDS and _in_app() and saved_board(sport_key, date_str, book) is None:
            st.info(f"⏳ Today's {sport_key} board is built on the server every hour (it's too big to build here "
                    "without crashing the app). The first one of the day lands shortly after the hourly run — check "
                    "back in a few minutes.")
    except Exception:                                           # noqa: BLE001
        pass


def build_generic_board(sport_key: str, date_str: str, preferred_book: str = O.DEFAULT_BOOK) -> tuple:
    """Any sport whose engine/projections don't need MLB's statcast/weather/bullpen-blend
    enrichment path — currently NFL, WNBA, and any future sport built the same way.

    A REAL, DELIBERATE CONSOLIDATION, not new scope creep: before this existed, Best Bets and
    Command Center each had their OWN separate copy of this exact two-line pattern
    (build_slate -> build_best_bets) — the same kind of duplication that caused the real,
    reported conviction-mismatch bug for MLB specifically, just not yet triggered here because
    nothing sport-specific has been layered onto only one copy. Consolidating this now, before a
    third page (Graded Picks) needed its own copy too, rather than after a real bug forces it —
    unlike the MLB fix, which came after a real, reported production issue.

    Real sportsbook lines fetched generically for every sport with a projections module, not
    just NFL -- this used to be NFL-only ("WNBA and other non-NFL sports still use the
    placeholder default... until their own market keys are confirmed and tested the same way"),
    a deliberate deferral at the time. That confirmation has since happened: sport.markets and
    sport.odds_sport_key are correctly populated for every live sport (WNBA/NBA/NCAAMB/NFL/
    NCAAF), so the fetch is generic now -- same one batch call per sport, real_lines passed to
    build_best_bets, no per-sport special-casing needed. A real user report is what surfaced the
    gap directly: NCAAF's Best Bets board showed every single play using the exact same
    hardcoded placeholder line (219.5/49.5/54.5/4.5, matching _MARKET_SPEC's own defaults
    exactly), because the fetch was never even attempted for anything but NFL -- not a fetch
    failure, a fetch that never ran.

    REAL, CONFIRMED PERFORMANCE FIX, not the original design: this function used to have no
    @st.cache_data at all -- unlike build_mlb_board (above), its own direct MLB counterpart,
    which was always cached. Since Streamlit reruns a page's entire script on every real widget
    interaction (a checkbox, a slider, any of them), an uncached board here meant every single
    interaction on Best Bets/Graded Picks/Suggested Parlays/Speculative Basket/Command Center
    re-ran the ENTIRE real fetch chain from scratch -- real schedule fetch, every real team's
    roster, every real team's recent-games lookup, and every individual real game's own boxscore
    -- a genuinely severe, confirmed real regression once more real interactive widgets existed
    on these pages to trigger it. preferred_book is now a real, explicit parameter (removed from
    an internal st.session_state read) for the exact same real reason build_mlb_board's own
    preferred_book already is one: a value read from session_state inside a cached function
    would silently go stale the moment someone switched books without the cache KEY itself
    changing, since Streamlit's own cache keys only ever include a function's real arguments,
    never anything read from session_state internally. Every real caller now reads the real
    preferred book from session_state ITSELF, at its own real, uncached call site, and passes it
    in explicitly -- the same real pattern build_mlb_board's own callers already use.

    Returns (plays, meta)."""
    sport = sports.get(sport_key)
    diag_key = f"_real_lines_diag_{sport_key}_{date_str}"

    # Sports like UFC are outcome-based and have no projections module -- they use
    # dedicated pages instead of the generic Best Bets pipeline. Return empty gracefully.
    if not sport.has_projections:
        return [], [], list(O.US_BOOKS.keys())

    api_key = get_odds_api_key()
    if sport_key in BIG_SLATE_SPORTS:
        # Nov 11: college basketball lists 50-100+ games a night but the books post player props for a few. Building
        # every roster ran Streamlit Cloud out of memory (My Coach), so only the games with posted props are built.
        rows, meta = _big_slate_props_games(sport, sport_key, date_str, api_key)
    else:
        rows, meta = sport.engine.build_slate(date_str)

    real_lines = None
    real_offers: List[Dict] = []
    available_books: List[str] = list(O.US_BOOKS.keys())
    diag = {"attempted": bool(api_key and sport.markets), "api_key_present": bool(api_key),
           "offers": 0, "matched_lines": 0, "error": None}
    if api_key and sport.markets:
        try:
            offers = fetch_generic_offers(sport_key, date_str, api_key)
            real_lines = O.market_lines_for_slate(offers, preferred_book=preferred_book)
            real_offers = offers
            diag["offers"] = len(offers)
            diag["matched_lines"] = len(real_lines)
            live = O.books_in_offers(offers)
            if live:
                available_books = live
        except Exception as e:  # noqa: BLE001
            real_lines = None
            diag["error"] = str(e)[:200]
    try:
        st.session_state[diag_key] = diag
        # Same side-channel pattern as the diagnostic above -- lets a calling page's own
        # quick_log widget reuse these SAME already-fetched offers for real-price bet logging
        # (odds_api.real_entry_price), instead of quick_log needing its own separate fetch (or,
        # before this existed, always falling back to the model's own Fair odds).
        st.session_state[f"_real_offers_{sport_key}_{date_str}"] = real_offers
    except Exception:
        pass   # no Streamlit runtime (e.g. a test or script context) -- both are optional

    book = preferred_book if api_key and sport.markets else O.DEFAULT_BOOK
    reads = None
    try:
        reads = slate_reads_for(sport_key, date_str, meta, real_offers, book)
    except Exception as e:                                      # noqa: BLE001 -- fall back to the recent-games model
        diag["props_model_error"] = str(e)[:200]
    diag["model"] = "player-props" if reads else "recent-games"
    try:
        st.session_state[diag_key] = diag
    except Exception:
        pass
    legacy = sport.projections.build_best_bets(rows, real_lines=real_lines, offers=real_offers, preferred_book=book)
    plays = compose_board(sport_key, reads, rows, legacy)
    attach_team_trend(sport_key, plays, rows, date_str)
    if reads:                                                   # Nov 6: Home's "Today's best" reads these (no extra credits)
        try:
            import todays_best as TB
            TB.save_props(sport_key, date_str, plays, meta)
        except Exception:                                       # noqa: BLE001
            pass
    if plays:                                                   # Nov 20: the whole board, for the app to load
        save_board(sport_key, date_str, preferred_book, (plays, meta, available_books, real_offers, diag))
    return plays, meta, available_books
