"""
sports.py — the sport registry: the heart of the H2 Sports multi-sport platform.

ONE place that describes every league. Each sport declares its data engine, projections module,
config, the Odds API sport key, its markets, and the market-map used to capture closing lines. The
shared proof/content pages (Edge Board, Bet Log, Track Record, Media Room, Podcast, Retrospective)
never import a specific sport — they ask this registry for the *active* sport and route through it.

Adding a league later = add ONE entry here (plus its engine/projections modules). Nothing in the
shared layer changes. That's the leverage that makes a seven-league platform maintainable.

The active sport is held in st.session_state["sport"] and chosen by the sidebar selector
(render_sport_selector). Sport-specific analysis pages (e.g. MLB's Dinger Engine) check the active
sport and politely no-op when a different sport is selected.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple


@dataclass
class Sport:
    """Everything the shared layer needs to run one league."""
    key: str                       # short id, e.g. "MLB"
    label: str                     # display name, e.g. "MLB — Baseball"
    icon: str                      # emoji for the selector
    odds_sport_key: str            # The Odds API sport key, e.g. "baseball_mlb"
    markets: List[str]             # Odds API market keys this sport prices
    market_map: Dict[str, str]     # Bet Log display market -> Odds API key (for CLV capture)
    default_markets: Optional[List[str]] = None   # curated default for "Markets to include"
    # filters (Suggested Parlays, Graded Picks, Speculative Basket) -- None means "every market
    # this sport has," the original behavior. A real, deliberate curation for MLB specifically:
    # leaving rare-event markets (Stolen Bases, HR, Doubles, Triples, Singles) selected by
    # default let the "payout"-chasing parlay tiers compound several already-longshot legs
    # together into combined odds in the MILLIONS -- mathematically real, but numbers no actual
    # sportsbook has ever offered, already addressed on the display side (see Suggested
    # Parlays' own "Off the board" cap). This is the same real fix one level upstream: a
    # smaller, more STABLE default market set (the batter markets with genuinely moderate,
    # well-anchored typical rates, plus every pitcher market, whose probabilities are anchored
    # to a known starter's own role/innings rather than a single hitter's binary swing outcome)
    # means the astronomical case is rarer to begin with, not just capped after the fact.
    # Nothing is removed -- every market remains one click away in the same multiselect, this
    # only changes what's pre-selected before a person touches anything.
    single_line_markets: set = field(default_factory=set)  # markets matched w/o a point (e.g. HR)
    # Markets switched on by default on the SINGLE-PLAY boards (Best Bets, Graded Picks) on top of default_markets. The
    # parlay builders (Suggested Parlays, Speculative Basket, Slip Lab) keep default_markets alone, because stacking
    # several long-shot legs is what pushed combined parlay odds into the millions (see default_markets above).
    featured_markets: Optional[List[str]] = None
    engine_module: str = ""        # import path of the sport's data engine
    projections_module: str = ""   # import path of the sport's projections
    config_module: str = ""        # import path of the sport's config
    enabled: bool = True           # False = defined but not yet live (shown greyed / hidden)

    # lazily-imported modules (populated by .engine / .projections)
    _engine: object = None
    _projections: object = None

    def board_defaults(self) -> Optional[List[str]]:
        """default_markets plus featured_markets, for the single-play boards. None when the sport has no curation."""
        if not self.default_markets:
            return self.default_markets
        return list(self.default_markets) + [m for m in (self.featured_markets or []) if m not in self.default_markets]

    @property
    def has_projections(self) -> bool:
        """True for counting-stat sports (MLB, NFL, WNBA, NBA, etc.) that have a full
        projections pipeline (build_best_bets, build_projection_index, etc.).
        False for outcome-based sports (UFC, boxing, golf) that use dedicated pages
        instead of the generic Best Bets / Edge Board / Model Dashboard pipeline.

        Derived from projections_module so it never needs to be set manually --
        adding a new outcome-based sport with projections_module="" automatically
        gets has_projections=False with no other changes needed."""
        return bool(self.projections_module)

    @property
    def engine(self):
        if self._engine is None and self.engine_module:
            self._engine = __import__(self.engine_module)
        return self._engine

    @property
    def projections(self):
        if self._projections is None and self.projections_module:
            self._projections = __import__(self.projections_module)
        return self._projections


# --------------------------------------------------------------------------- registry
# MLB — fully built. NFL — engine present, wiring in progress. The other five are placeholders
# (enabled=False) so the vision is visible in the selector and each becomes live when its engine
# lands. Adding a real sport = fill in the modules/markets and flip enabled=True.
_MLB_MARKETS = [
    "batter_home_runs", "batter_total_bases", "batter_hits", "batter_strikeouts",
    "pitcher_strikeouts", "pitcher_outs", "pitcher_walks",
    "batter_runs_scored", "batter_rbis", "batter_stolen_bases", "pitcher_earned_runs",
    "batter_singles", "batter_doubles", "batter_triples", "batter_walks", "pitcher_hits_allowed",
    "batter_hits_runs_rbis",
]
_MLB_MARKET_MAP = {
    "Batter HR": "batter_home_runs", "Batter Total Bases": "batter_total_bases",
    "Batter Total Hits": "batter_hits", "Batter Strikeouts": "batter_strikeouts",
    "Pitcher Strikeouts": "pitcher_strikeouts", "Pitcher Outs": "pitcher_outs",
    "Pitcher Walks": "pitcher_walks",
    # Market keys confirmed directly against the-odds-api.com's own live "Betting Markets"
    # documentation (the exact provider odds_api.py integrates with) -- not guessed or inferred
    # from naming convention alone.
    "Batter Runs": "batter_runs_scored", "Batter RBIs": "batter_rbis",
    "Batter Stolen Bases": "batter_stolen_bases", "Pitcher Earned Runs": "pitcher_earned_runs",
    "Batter Singles": "batter_singles", "Batter Doubles": "batter_doubles",
    "Batter Triples": "batter_triples", "Batter Walks": "batter_walks",
    "Pitcher Hits Allowed": "pitcher_hits_allowed",
    "Batter Hits+Runs+RBIs": "batter_hits_runs_rbis",
}

# Basketball (NBA / WNBA / NCAAMB share one set of market names). The four core props plus the build-246 additions:
# combos (Pts+Reb+Ast, Pts+Reb, Pts+Ast, Reb+Ast), Steals, Blocks, Blocks+Steals and Turnovers — all real Odds API markets — and
# Threes Attempted, which has NO sportsbook market (model-only: never requested, never pre-selected).
import basketball_markets as _BM

_BB_CORE_MARKETS = ["player_points", "player_rebounds", "player_assists", "player_threes"]
_BB_CORE_MAP = {"Points": "player_points", "Rebounds": "player_rebounds", "Assists": "player_assists",
                "Threes Made": "player_threes"}
_BB_MARKETS = _BB_CORE_MARKETS + list(_BM.EXTRA_ODDS_KEYS)
_BB_MARKET_MAP = {**_BB_CORE_MAP, **_BM.EXTRA_DISPLAY_TO_ODDS_KEY}
# Pre-selected on the boards and parlay builders: everything a book prices. Threes Attempted is left out (no book line,
# so every play on it would sit on a placeholder number) and stays one click away in the same picker.
_BB_DEFAULT_MARKETS = list(_BB_CORE_MAP) + [d for d in _BM.EXTRA_DISPLAY if d not in _BM.MODEL_ONLY_DISPLAY]

REGISTRY: Dict[str, Sport] = {
    "MLB": Sport(
        key="MLB", label="MLB — Baseball", icon="⚾", odds_sport_key="baseball_mlb",
        markets=_MLB_MARKETS, market_map=_MLB_MARKET_MAP,
        default_markets=["Batter Hits+Runs+RBIs", "Batter Strikeouts", "Batter Total Bases",
                         "Batter Total Hits", "Pitcher Earned Runs", "Pitcher Hits Allowed",
                         "Pitcher Outs", "Pitcher Strikeouts", "Pitcher Walks"],
        single_line_markets={"batter_home_runs"},
        featured_markets=["Batter HR", "Batter Stolen Bases"],     # key props, especially in the postseason
        engine_module="mlb_engine", projections_module="projections", config_module="config",
        enabled=True,
    ),
    "NFL": Sport(
        key="NFL", label="NFL — Football", icon="🏈", odds_sport_key="americanfootball_nfl",
        markets=["player_pass_yds", "player_rush_yds", "player_receptions", "player_reception_yds",
                 # added on request: odds-API keys confirmed in book_menu.py's football list
                 "player_pass_attempts", "player_pass_completions", "player_pass_interceptions",
                 "player_pass_tds", "player_rush_attempts", "player_field_goals",
                 # Oct 30: kicking + defensive props (Position Matchups' football_special model)
                 "player_kicking_points", "player_pats", "player_sacks", "player_tackles_assists",
                 "player_solo_tackles",
                 "player_anytime_td", "player_1st_td", "player_last_td"],
        market_map={"Pass Yards": "player_pass_yds", "Rush Yards": "player_rush_yds",
                    "Receptions": "player_receptions", "Receiving Yards": "player_reception_yds",
                    "Pass Attempts": "player_pass_attempts", "Pass Completions": "player_pass_completions",
                    "Interceptions": "player_pass_interceptions", "Passing TDs": "player_pass_tds",
                    "Rush Attempts": "player_rush_attempts",
                    "FG Made": "player_field_goals", "Anytime TD": "player_anytime_td",
                    "Kicking Points": "player_kicking_points", "PATs Made": "player_pats", "Sacks": "player_sacks",
                    "Tackles + Assists": "player_tackles_assists", "Solo Tackles": "player_solo_tackles",
                    "First TD Scorer": "player_1st_td", "Last TD Scorer": "player_last_td"},
        # Yes-only markets (no Over/Under): matched on player + market, not on a line.
        single_line_markets={"player_anytime_td", "player_1st_td", "player_last_td"},
        engine_module="nfl_engine", projections_module="nfl_projections",
        config_module="config_nfl",
        enabled=True,    # LIVE as of 2026-07-17. Engine rebuilt from scratch this session — the
                        # ORIGINAL draft's SUPPORTED_MARKETS were entirely fabricated market keys
                        # ("quarterback_passing_yards" etc.) that don't exist in Odds API's real
                        # taxonomy at all; Edge Board would have silently fetched zero real NFL
                        # odds. The real, confirmed keys above (player_pass_yds/player_rush_yds/
                        # player_receptions/player_reception_yds) come directly from Odds API's
                        # own documentation. Also rebuilt: the data source itself — the original
                        # draft depended on nfl_data_py, confirmed during this build to be
                        # DEPRECATED and archived by its own maintainers (Sep 2025) in favor of
                        # nflreadpy, which this engine now uses instead. The full pipeline
                        # (schedule -> weekly stats -> position-aware slate -> bootstrap
                        # projections -> Edge Board/Best Bets shape) was verified end to end
                        # against REAL, LIVE 2025-season data during this build — not just
                        # documentation — producing real, sensible results (513 real projected
                        # offers from 270 real players on a real Week 6 slate), plus a real review
                        # pass (team abbreviations confirmed matching across schedule/roster data,
                        # playoff weeks confirmed non-colliding with the regular season, the real
                        # Super Bowl week slate confirmed working end to end). Flipped live after
                        # that review — the only thing not checkable from this sandbox is
                        # nflreadpy's real network behavior once actually deployed on Streamlit
                        # Cloud, worth a first look once it's up.
                        # NOT yet built: a Hot Hand Engine-equivalent or Matchup Lab-equivalent
                        # (see nfl_projections.py's own staged-scope note) — this covers what
                        # Edge Board and Best Bets need, deliberately, not the full page set yet.
    ),
    # ---- vision placeholders (become live as each engine is built) ----
    "WNBA":   Sport(
        key="WNBA", label="WNBA — Basketball", icon="🏀", odds_sport_key="basketball_wnba",
        markets=list(_BB_MARKETS), market_map=dict(_BB_MARKET_MAP),
        default_markets=list(_BB_DEFAULT_MARKETS),
        engine_module="wnba_engine", projections_module="wnba_projections",
        config_module="config_wnba",
        enabled=True,   # live as of Stage 2's WNBA build — Core 4 markets (Pts/Reb/Ast/3PM)
    ),
    "NBA":    Sport(
        key="NBA", label="NBA — Basketball", icon="🏀", odds_sport_key="basketball_nba",
        markets=list(_BB_MARKETS), market_map=dict(_BB_MARKET_MAP),
        default_markets=list(_BB_DEFAULT_MARKETS),
        engine_module="nba_engine", projections_module="nba_projections",
        config_module="config_nba",
        enabled=True,   # live as of 2026-07-15 — built as a copy-adapt of the WNBA engine (see
                        # basketball_engine.py's module docstring for the extraction plan), then
                        # confirmed against a real live game (Nets @ Clippers, Jan 25 2026,
                        # gameId 401810511): both get_game_team_totals and get_game_boxscore
                        # verified correct against the actual CDN response, the same bar WNBA's
                        # build cleared before its own launch (see PLATFORM_CHECKPOINT.md for the
                        # full verification writeup, including a real "points" field bug caught
                        # and fixed along the way). Hot Hand Engine/Matchup Lab's require_sport
                        # gates updated to accept NBA too. Since re-verified live
                        # (2026-09-21, real 2025-26 game PHI @ WSH): scoreboard, roster shape,
                        # and the CDN per-player boxscore all match. SEASON_START is now the real,
                        # confirmed 2026-27 opener (Oct 20, 2026). Early-season note: the first
                        # slates lean on preseason games (see nba_engine's SEASON_START comment).
    ),
    "NHL":    Sport(
        key="NHL", label="NHL — Hockey", icon="🏒", odds_sport_key="icehockey_nhl",
        markets=["player_points", "player_assists", "player_goals", "player_shots_on_goal",
                 "player_blocked_shots", "player_total_saves"],
        market_map={"Points": "player_points", "Assists": "player_assists", "Goals": "player_goals",
                    "Shots on Goal": "player_shots_on_goal", "Blocked Shots": "player_blocked_shots",
                    "Saves": "player_total_saves"},
        engine_module="nhl_engine", projections_module="nhl_projections",
        config_module="config_nhl",
        enabled=True,    # LIVE as of 2026-09-21, the first day of NHL preseason data. Built on
                        # ESPN's hockey API with every shape CONFIRMED live before code was
                        # written (real 2025-26 game VAN 8 @ COL 6, gameId 401803539): scoreboard,
                        # team roster (grouped by position), injuries, and the per-game
                        # `summary?event=` boxscore with full player lines (the cdn.espn.com boxscore
                        # the basketball engines use 404s for NHL). Market keys are the real Odds
                        # API NHL keys, checked against the-odds-api.com's own market list.
                        # SCOPE, same staged-build honesty as NFL/NCAAF: Edge Board, Best Bets,
                        # Graded Picks, Parlays, Basket, Retrospective, Model Dashboard, Bet Log,
                        # Track Record and the schedule board work; there is NO Hot Hand Engine or
                        # Matchup Lab for hockey yet (those pages are basketball-shaped).
                        # NOT verified from the sandbox: the deployed page itself (ESPN is not
                        # reachable from here), and the Odds API's actual NHL prop coverage/prices —
                        # the first real slate load is the real test. Early season projections
                        # lean on preseason games (thin, and lineups are experimental), and a
                        # goalie's Saves play is "if he starts": the starter is only confirmed on
                        # game day.
    ),
    "NCAAF":  Sport(
        key="NCAAF", label="NCAA Football", icon="🏈", odds_sport_key="americanfootball_ncaaf",
        markets=["player_pass_yds", "player_rush_yds", "player_receptions", "player_reception_yds"],
        market_map={"Pass Yards": "player_pass_yds", "Rush Yards": "player_rush_yds",
                    "Receptions": "player_receptions", "Receiving Yards": "player_reception_yds"},
        engine_module="ncaaf_engine", projections_module="ncaaf_projections",
        config_module="config_ncaaf",
        enabled=True,    # LIVE — but with a real verification gap worth knowing about, unlike
                        # NFL's own launch: NFL was tested end to end against REAL, LIVE data
                        # inside this sandbox before being flipped on (nflreadpy's network is
                        # reachable here). CFBD's API is NOT reachable from this sandbox at all
                        # -- every column name and the whole build_slate/build_projection_index/
                        # build_best_bets pipeline was verified against realistic data
                        # constructed to match the CONFIRMED real schema from a real user-run
                        # refresh-ncaaf.yml log (real column names, real player/game counts),
                        # not against an actual live Streamlit render of these pages. Flipped on
                        # anyway to unblock real end-to-end feedback the same way several other
                        # pieces this session shipped ("the first real run is the actual
                        # verification step") -- the first real page load is what closes this
                        # gap, not a claim that it's already closed.
                        # SCOPE, same staged-build honesty nfl_projections.py's own docstring
                        # carries: no Hot Hand Engine/Matchup Lab-equivalent yet, and the
                        # projection MODEL ITSELF is parametric (season-average rate + an
                        # unvalidated assumed spread), not a bootstrap from real per-game logs
                        # the way every other sport here works -- see ncaaf_projections.py's own
                        # docstring for why (CFBD's season-stats cache has no per-game
                        # breakdown) and the upgrade path once per-game logs are added.
    ),
    "UFC":    Sport(
        key="UFC", label="UFC — MMA", icon="🥊", odds_sport_key="mma_mixed_martial_arts",
        markets=["h2h", "totals", "fighter_wins_by_ko_tko",
                 "fighter_wins_by_submission", "fighter_wins_by_decision"],
        market_map={
            "Moneyline":       "h2h",
            "Fight Duration":  "totals",
            "Win by KO/TKO":   "fighter_wins_by_ko_tko",
            "Win by Sub":      "fighter_wins_by_submission",
            "Win by Decision": "fighter_wins_by_decision",
        },
        engine_module="ufc_engine", projections_module="",
        config_module="",
        enabled=True,   # Phase 1: odds display + fight card. No model yet -- UFC markets are
                        # fight-outcome focused, not counting-stat based, so the projection
                        # pipeline doesn't apply. Conviction scores derived from implied prob
                        # vs community consensus will come in Phase 2.
    ),
    "NCAAMB": Sport(
        key="NCAAMB", label="NCAA Men's Basketball", icon="🏀", odds_sport_key="basketball_ncaab",
        markets=list(_BB_MARKETS), market_map=dict(_BB_MARKET_MAP),
        default_markets=list(_BB_DEFAULT_MARKETS),
        engine_module="ncaamb_engine", projections_module="ncaamb_projections",
        config_module="config_ncaamb",
        enabled=True,    # LIVE as of 2026-07-16, flipped after Shawn's own live verification —
                        # engine built as a copy-adapt of the live NBA engine (see
                        # basketball_engine.py's module docstring for the extraction plan).
                        # CDN boxscore endpoint CONFIRMED LIVE 2026-07-16, both team- and
                        # player-level — Shawn fetched the actual raw JSON directly (a real NCAA
                        # Tournament Elite Eight game, UConn 73, Duke 72, Mar 29 2026, gameId
                        # 401856577) and pasted the literal response back, the same bar WNBA's and
                        # NBA's builds cleared before their own launches. Verified end to end with
                        # ZERO code changes needed — see ncaamb_engine.py's module docstring for
                        # the full story. The one piece NOT independently confirmed: get_team_
                        # injuries for mens-college-basketball specifically (only NBA's version was
                        # checked) — fails soft (empty list) if wrong, not a launch blocker the way
                        # the CDN boxscore was. Genuinely CONFIRMED, not guessed, during this
                        # build: the 2026-27 season starts Nov 1 2026 (NCAA's own published
                        # calendar); Odds API's basketball_ncaab sport key with real
                        # player_points/player_rebounds props already live; and a real, load-
                        # bearing quirk — the scoreboard endpoint silently truncates Division I's
                        # 350+ teams unless groups=50 is included, confirmed live 2026-07-04 (12
                        # events without it vs. 36 with it, same date) — already baked into
                        # ncaamb_engine.py's get_schedule and get_team_recent_game_ids.
    ),
}

DEFAULT_SPORT = "MLB"


# --------------------------------------------------------------------------- accessors
def get(sport_key: str) -> Sport:
    if sport_key in LAB_SPORTS:
        return LAB_SPORTS[sport_key]
    return REGISTRY.get(sport_key, REGISTRY[DEFAULT_SPORT])


# --------------------------------------------------------------------------- in season + the labs (Nov 5)
# The Home page offers only sports that are in season, plus Tennis and International Hoops, which have their own model
# pages (Tennis Lab, International Hoops) instead of the props pipeline. The labs are NOT in REGISTRY, so the jobs that
# walk every enabled sport (line snapshots, settlement, publishing) never see them; picking one shows its lab page,
# the Bet Log (its bets are logged as TENNIS / INTL) and the Progression Plan.
# Season windows are (first month-day, last month-day) inclusive; a window that wraps the new year is fine.
SEASON_WINDOWS = {
    "MLB": ("03-15", "11-04"),     # spring training opens mid-March; the World Series can run into early November
    "WNBA": ("05-01", "10-25"),
    "NFL": ("08-01", "02-15"),     # preseason through the Super Bowl
    "NCAAF": ("08-20", "01-25"),   # week 0 through the title game
    "NBA": ("10-01", "06-25"),     # preseason through the Finals
    "NHL": ("09-20", "06-30"),
    "NCAAMB": ("11-01", "04-10"),  # opening night through the title game
    # UFC: year-round (no window)
}
LAB_SPORTS = {
    "TENNIS": Sport(key="TENNIS", label="Tennis — ATP / WTA", icon="🎾", odds_sport_key="tennis", markets=[],
                    market_map={"Moneyline": "h2h", "Game spread": "spreads", "Total games": "totals"}),
    "INTL": Sport(key="INTL", label="International Hoops", icon="🌍", odds_sport_key="basketball_euroleague", markets=[],
                  market_map={"Moneyline": "h2h", "Spread": "spreads", "Total": "totals"}),
}
LAB_SPORTS["SOCCER"] = Sport(key="SOCCER", label="Soccer — Europe, MLS, Liga MX", icon="⚽", odds_sport_key="soccer_epl",
                              markets=[], market_map={"Moneyline": "h2h", "Spread": "spreads", "Total": "totals"})
LAB_PAGES = {"TENNIS": "43", "INTL": "44", "SOCCER": "55"}   # the views/ page number each lab opens (Soccer: Nov 13)
LAB_COMMON_PAGES = ("0", "18", "42", "48", "54", "59")  # Command Center (Nov 21: its lab desk), Bet Log, Progression Plan, Reports, Live Games
# Nov 21 (owner: yes to removing the Recommendations links): the full pages the Command Center's desk opens for the sports
# without a props model stay reachable (the desk's link) but leave the sidebar
DESK_PAGES = ("23", "43", "44", "55")


def in_season(sport_key: str, day=None) -> bool:
    w = SEASON_WINDOWS.get(sport_key)
    if not w:
        return True
    from datetime import date as _date
    day = day or _datetime.now(_ET_TZ()).date()
    md = day.strftime("%m-%d") if isinstance(day, _date) else str(day)[5:10]
    lo, hi = w
    return lo <= md <= hi if lo <= hi else (md >= lo or md <= hi)


def _ET_TZ():
    import pytz
    return pytz.timezone("US/Eastern")


def selectable_sports(owner: bool = True, day=None) -> List[Sport]:
    """What the sport picker offers: live sports that are in season, then the labs (Tennis, International Hoops,
    Soccer). Nov 14: the labs are in both builds (owner rule: public = owner minus the Bet Log)."""
    out = [s for s in enabled_sports() if in_season(s.key, day)]
    return out + list(LAB_SPORTS.values())


def default_selectable(owner: bool = True, day=None, games: Optional[Dict[str, int]] = None) -> str:
    """The sport a fresh visit opens on. Nov 28 (owner: a Saturday visit opened on NFL with no NFL games): the first
    sport, in menu order, with games today by the hourly build's count (`games`); the old default when none is known."""
    keys = [s.key for s in selectable_sports(owner, day)]
    from datetime import date as _date
    import datetime as _dt
    wd = (day if isinstance(day, _date) else _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-5))).date()).weekday()
    football = {"NFL": (0, 3, 6), "NCAAF": (1, 2, 3, 4, 5)}   # Dec 2: a weekly football count isn't "games today"
    if games:
        playing = [k for k in keys if (games.get(k) or 0) > 0 and (k not in football or wd in football[k])]
        if DEFAULT_SPORT in playing:
            return DEFAULT_SPORT
        if playing:
            return playing[0]
    if DEFAULT_SPORT in keys:
        return DEFAULT_SPORT
    # Dec 2 (scrub: a Wednesday visit opened on NFL before the hourly count existed): football only on its own days
    for k in keys:
        if k not in football or wd in football[k]:
            return k
    return keys[0] if keys else DEFAULT_SPORT


def enabled_sports() -> List[Sport]:
    return [s for s in REGISTRY.values() if s.enabled]


LINK_PARAM = "sport"


def from_link(keys) -> Optional[str]:
    """The sport named in the page's link (?sport=NBA), if it's one this deployment offers."""
    try:
        import streamlit as st
        v = st.query_params.get(LINK_PARAM)
    except Exception:                                           # noqa: BLE001
        return None
    v = str(v or "").upper()
    return next((k for k in keys if str(k).upper() == v), None) if v else None


def keep_in_link(sport: str) -> None:
    """Put the active sport in the page's link so a restart or a shared link reopens on it."""
    try:
        import streamlit as st
        if st.query_params.get(LINK_PARAM) != sport:
            st.query_params[LINK_PARAM] = sport
    except Exception:                                           # noqa: BLE001
        pass


def active_key() -> str:
    """The currently-selected sport key from session state (defaults to MLB)."""
    try:
        import streamlit as st
        return st.session_state.get("sport", DEFAULT_SPORT)
    except Exception:
        return DEFAULT_SPORT


def active() -> Sport:
    return get(active_key())


def require_sport(required_keys, feature_name: str = "This page") -> bool:
    """Stricter than require_live_engine. Use this for pages whose LOGIC (specific columns,
    market assumptions, display contract) has only been validated against certain sports' shapes
    — even if the page itself already dispatches cleanly through sports.active().engine/
    .projections. require_live_engine alone is NOT enough here — it only checks that the ACTIVE
    sport has markets configured, which used to imply "and therefore it's MLB" back when MLB was
    the only sport with markets. That stopped being true the moment a second sport (WNBA) got
    real markets: a require_live_engine-only guard would let a WNBA-selecting user land on a page
    that silently runs MLB's engine and mislabels the output as WNBA — worse than just not being
    available.

    required_keys: a single sport key (str, e.g. "WNBA") or an iterable of keys (list/tuple/set,
    e.g. ["WNBA", "NBA"]) — any one of which is acceptable for this page. A single string is
    still accepted directly (not wrapped in a list by the caller) for backward compatibility with
    existing single-sport call sites. Returns False (caller should st.stop()) when the active
    sport isn't one of the supported ones."""
    import streamlit as st
    keys = [required_keys] if isinstance(required_keys, str) else list(required_keys)
    s = active()
    if s.key not in keys:
        labels = " or ".join(f"{get(k).icon} {get(k).label}" for k in keys)
        st.info(
            f"🚧 {feature_name} is only wired for {labels} so far. "
            f"Pick one of those from the sidebar — support for {s.label} here is "
            f"planned but not yet built for this specific page."
        )
        return False
    return True


def season_notice(sport_key: str, date_str: str) -> Optional[str]:
    """A short plain-language warning for the part of the year when a sport's form data is unreliable,
    or None. NBA only for now: from ~45 days before opening night the slate is PRESEASON (exhibition
    minutes and rotations aren't predictive; few props are posted), and for ~30 days after opening
    night thin logs are still being padded from last season (see nba_engine.get_player_recent_games).
    Dates are compared as plain YYYY-MM-DD strings' calendar dates."""
    if sport_key == "NCAAMB":
        return _ncaamb_season_notice(date_str)
    if sport_key != "NBA":
        return None
    try:
        start = _datetime.strptime(get("NBA").engine.SEASON_START, "%Y-%m-%d")
        d = _datetime.strptime(date_str, "%Y-%m-%d")
    except (ValueError, AttributeError, TypeError):
        return None
    days = (d - start).days
    if -45 <= days < 0:
        return (f"🏀 **NBA preseason** — the regular season opens {start.strftime('%b %-d')}. Exhibition rotations and "
                "minutes aren't predictive, so this board ignores preseason box scores and leans on the end of last "
                "regular season (each play's reasoning says how many games are from last season). Players new to a "
                "team and rookies can be missing. Sportsbooks post few preseason props, so many plays are measured "
                "against placeholder lines — only plays showing a real book line (📊) are actionable; treat the rest as ideas.")
    if 0 <= days <= 30:
        return ("🏀 **Early NBA season** — until about "
                f"{(start + _timedelta(days=30)).strftime('%b %-d')}, thin logs are filled from "
                "the end of last regular season (marked in each play's reasoning), so form-based reads are less reliable than usual.")
    return None


def _ncaamb_season_notice(date_str: str) -> Optional[str]:
    """College basketball's version of season_notice. Opening week is the thinnest data of the year: no team has played, so
    form comes from LAST season (marked in each play's reasoning), and roster turnover is large — freshmen and transfers
    have no game history with their current team, so they are left off the board until they have played."""
    try:
        start = _datetime.strptime(get("NCAAMB").engine.SEASON_START, "%Y-%m-%d")
        d = _datetime.strptime(date_str, "%Y-%m-%d")
    except (ValueError, AttributeError, TypeError):
        return None
    days = (d - start).days
    if -14 <= days < 0:
        return (f"🏀 **College basketball is about to start** — the first games are {start.strftime('%b %-d')}. Until then the "
                "board has no current-season games to read, so it leans on the end of last season. Sportsbooks post few player "
                "props for early games, so many plays are measured against placeholder lines — only plays showing a real book "
                "line (📊) are actionable.")
    if 0 <= days <= 30:
        return ("🏀 **Early college basketball season** — until about "
                f"{(start + _timedelta(days=30)).strftime('%b %-d')}, thin game logs are filled from the end of last season "
                "(marked in each play's reasoning), so form-based reads are less reliable than usual. Freshmen and transfers have "
                "no history with their current team and are missing until they have played. Sportsbooks post props for only a "
                "fraction of early games; plays without a real book line (📊) are ideas, not bets.")
    return None


def require_live_engine(feature_name: str = "This page") -> bool:
    """Call at the top of a page that pulls real slate data from an engine (Edge Board, Media
    Room, Podcast Studio, Retrospective, Best Bets, Command Center). Returns True when the active
    sport has markets configured (i.e. its engine is actually wired end-to-end, not just a
    placeholder registry entry). When False, shows a friendly notice — the caller should st.stop()
    right after. This is what lets these pages be sport-routed today and "just work" the moment a
    future stage fills in a sport's markets/market_map, with no further page changes needed."""
    import streamlit as st
    s = active()
    if not s.markets:
        st.info(
            f"🚧 {feature_name} isn't wired up for {s.icon} {s.label} yet. "
            f"Pick {REGISTRY[DEFAULT_SPORT].icon} {REGISTRY[DEFAULT_SPORT].label} from the sidebar "
            f"— {s.label} is on the roadmap (see PLATFORM_CHECKPOINT.md)."
        )
        return False
    return True


def render_sport_selector(picker: bool = False, multi: bool = False, slot=None, sport_goto=None):
    """Sidebar sport indicator -- shows the active sport as a compact read-only label.
    The real interactive selector lives on the Home page where it's always visible and
    unobstructed. This label keeps sidebar users oriented without taking up space or
    getting buried below a long page list."""
    import streamlit as st
    try:
        owner = st.secrets.get("AUDIENCE", "owner") == "owner"
    except Exception:                                           # noqa: BLE001
        owner = True
    keys = [s.key for s in selectable_sports(owner)]
    current = st.session_state.get("sport", DEFAULT_SPORT)
    if current not in keys:
        current = default_selectable(owner)
        st.session_state["sport"] = current

    active = get(current)
    with (slot if slot is not None else st.sidebar):
        if picker or st.session_state.get("_office_mode_sport_picker"):
            # Nov 25 (owner: "there is no way to change to a different sport within the bet log without having to
            # exit out to the today screen"): inside the Owner Office the sidebar's sport is a real picker.
            # Nov 27 (owner: the sidebar said NFL while the page showed all sports): one choice for the whole site
            # (sport_scope) -- on a page that spans sports the picker offers All sports, and the page's own filter
            # and this picker always show the same thing.
            import sport_scope as SC
            opts = SC.sidebar_options(keys, multi)
            st.session_state["_office_sport"] = SC.sidebar_value(keys, multi)

            _office = bool(st.session_state.get("_office_mode_sport_picker"))

            def _pick():                                        # Nov 26: the widget's value can be gone mid-switch
                SC.pick_from_sidebar(st.session_state.get("_office_sport"), multi, _office, sport_goto)
            # Nov 27 (owner: the link kept an old ?sport= after a change): the link says what the page shows -- the
            # sport, or nothing on an every-sport page set to All sports
            try:
                if multi and SC.current() in (SC.ALL, SC.MANY):
                    if LINK_PARAM in st.query_params:
                        del st.query_params[LINK_PARAM]
                else:
                    keep_in_link(st.session_state.get("sport") or current)
            except Exception:                                   # noqa: BLE001
                pass
            st.selectbox("Sport", opts, key="_office_sport", on_change=_pick,
                         format_func=lambda k: SC.label(k, get),
                         help="One choice for the whole site: this picker and the sport filter on the page always "
                              "match. All sports on a one-sport page opens Today.")
        else:
            st.markdown(f"**Sport:** {active.icon} {active.label}" if active else "**Sport:** MLB")
    return current


# ================================================================================================
# TIME-SLOT HELPERS — shared by every page that needs to bucket/filter games by tip-off time.
#
# Originally lived only in Best Bets (its own private game_dt/slot_of/SLOT_ORDER). Extracted here
# once Matchup Lab needed the identical logic for a real reason: with WNBA's small nightly slate,
# scrolling a player picker was fine, but a full NBA slate (and especially a much bigger NCAAMB
# one, still to come) makes "just scroll to find your player" genuinely painful — a time-slot
# filter narrows the picker to a manageable set first. Rather than copy Best Bets' three functions
# a second time (a third, when Hot Hand Engine likely wants this too for the same reason), this is
# the one shared home — matching the same "extract once a second real consumer exists, not before"
# philosophy basketball_engine.py's own extraction already follows.
# ================================================================================================
import pytz as _pytz
from datetime import datetime as _datetime, timedelta as _timedelta

_EASTERN = _pytz.timezone("US/Eastern")

SLOT_ORDER: Dict[str, int] = {"Afternoon": 0, "Evening": 1, "Late": 2, "TBD": 3}


def game_dt(iso_utc: Optional[str]):
    """Parse an ISO-8601 UTC game-date string (as already stored in every sport's build_slate row/
    meta `game_date`/`_game_date` fields) into US/Eastern local time. Returns None for missing or
    malformed input — callers treat that as a real "we don't know the time" case (bucketed as
    "TBD" by slot_of below), not something to silently paper over with a guessed time."""
    if not iso_utc:
        return None
    # A bare calendar date ("2026-10-04", no clock) is a date, not a start time: parsing it would
    # silently become midnight in the SERVER's timezone and land on the previous evening in Eastern.
    # Report it as "time unknown" (TBD) like any other missing time instead.
    if len(str(iso_utc).strip()) <= 10:
        return None
    try:
        return _datetime.fromisoformat(iso_utc.replace("Z", "+00:00")).astimezone(_EASTERN)
    except (ValueError, TypeError):
        return None


def has_started(iso_utc: Optional[str], now=None) -> Optional[bool]:
    """Whether a game with this real, scheduled start time has already begun (or is scheduled to
    have) -- True/False when the time is known and parseable, None when it isn't (an honest "we
    don't know" state, same convention game_dt itself already uses -- a caller should treat None
    as "can't tell, don't filter this out," not silently coerce it to True or False).

    Added directly on request: without this, a page suggesting parlays or basket positions has
    no way to tell a game that hasn't started yet from one that started or finished hours ago,
    and could suggest a play on a game a person can no longer actually place a new pre-game bet
    on. A REAL, STATED LIMITATION, not silently glossed over: this compares the game's own
    SCHEDULED start time to now, not live in-game status -- a delayed game that hasn't actually
    thrown a first pitch yet would still show True here. Genuine live-status tracking (polling
    real scores/game state) is separate, larger scope; this is the same honest, immediately
    actionable proxy most betting platforms use for "is this still open for a new pre-game
    position," not a claim about live game state.

    now: optional fixed "current time" for deterministic testing, same as_of convention already
    used elsewhere in this codebase (e.g. retro.trading_dates_ending_yesterday) -- defaults to
    the real current Eastern time when not supplied."""
    dt = game_dt(iso_utc)
    if dt is None:
        return None
    now = now or _datetime.now(_EASTERN)
    return now >= dt


def slot_of(dt) -> str:
    """Bucket a US/Eastern game datetime into a coarse time-slot label: Afternoon (<5pm ET),
    Evening (5-8pm ET), Late (8pm ET+), or TBD (no known time). Fixed hour boundaries, not
    sport-specific — the same buckets read naturally whether it's an MLB afternoon getaway game
    or a WNBA/NBA evening tip-off, and the boundaries are coarse enough not to need per-sport
    tuning."""
    if dt is None:
        return "TBD"
    h = dt.hour
    if h < 17:
        return "Afternoon"
    if h < 20:
        return "Evening"
    return "Late"


# --------------------------------------------------------------------------- "Selected date" vs "This week"
# Football slates are WEEKLY: pick any date and every game in that week comes back (a Saturday shows Tuesday's
# game first). Every page narrows them with the same two helpers so the games for the picked date lead and the
# rest of the week is one switch away.
WEEKLY_SLATE_SPORTS = ("NFL", "NCAAF")
SCOPE_DATE, SCOPE_WEEK = "Selected date", "This week"
SCOPES = (SCOPE_DATE, SCOPE_WEEK)


def game_on_date(game_iso: Optional[str], date_str: str) -> Optional[bool]:
    """Whether a game falls on the Eastern calendar date `date_str` (YYYY-MM-DD). A bare date ("2026-10-04") is
    compared as written; a full timestamp is converted to Eastern first (an 8:15 PM ET kickoff is the NEXT day in
    UTC). None when the game has no usable date — callers keep such a game rather than hide it."""
    if not game_iso:
        return None
    text = str(game_iso).strip()
    if len(text) <= 10:
        return text == date_str if len(text) == 10 else None
    dt = game_dt(text)
    return None if dt is None else dt.strftime("%Y-%m-%d") == date_str


def in_scope(game_iso: Optional[str], date_str: str, scope: str) -> bool:
    """True when a game belongs in the page: always for This week; for Selected date, unless the game is known to
    be on another day (an unknown date stays visible)."""
    return scope != SCOPE_DATE or game_on_date(game_iso, date_str) is not False


def scope_filter(items, date_of: Callable, date_str: str, scope: str) -> List:
    """The items (rows, plays, games, meta) whose game is in scope — `date_of(item)` returns the game's start."""
    return [it for it in (items or []) if in_scope(date_of(it), date_str, scope)]


def kickoff_text(dt, with_day: bool = False) -> str:
    """'3:30 PM ET', or 'Sat 3:30 PM ET' when the list spans several days; 'time TBD' for an unknown time."""
    if dt is None:
        return "time TBD"
    return dt.strftime("%a %-I:%M %p ET" if with_day else "%-I:%M %p ET")


def _check_trading_password(entered: str, expected) -> bool:
    """Pure, testable comparison — the actual widget/session-state handling lives in
    require_trading_access below, which needs a real Streamlit context this doesn't.

    FAILS CLOSED, NOT OPEN, ON A MISSING SECRET: if TRADING_PASSWORD isn't configured at all
    (expected is falsy), this returns False regardless of what's entered — an unconfigured
    secret should never silently grant access. Same "refuse rather than fabricate a pass"
    discipline already used throughout this platform's own data-quality checks (e.g.
    data_freshness.py refusing to report "green" for a file that doesn't exist)."""
    if not expected:
        return False
    return entered == str(expected)


def require_trading_access(page_name: str = "This page") -> bool:
    """A second, narrower gate specifically for Bet Log and Track Record — a person's own real
    trading/betting history, separate from the existing owner/public audience split (which
    governs the WHOLE deployment, not one page). Someone with owner access sees Best Bets,
    Graded Picks, Matchup Lab, everything — but Bet Log/Track Record additionally ask for a
    second, narrower password before showing anything.

    A REAL, DELIBERATE FIRST STEP TOWARD FUTURE MULTI-USER LOGIN, NOT A FULL LOGIN SYSTEM ITSELF:
    this is one shared password, not per-person identity — there's no concept of "which person"
    entered it. betlog.py's own new "trader" column is the other half of this same forward-
    looking step: the DATA MODEL can already record whose bet something is, even though nothing
    yet asks a real per-person login question to populate it correctly. Building a full
    multi-user auth system now would be scope creep beyond what was actually asked for; this
    closes the real, current gap (Bet Log/Track Record visible to anyone with owner access, full
    stop) without pretending to solve a broader problem that hasn't been scoped yet.

    Reuses st.session_state so a correct password only needs to be entered once per browser
    session, not re-typed on every page navigation within it. Returns True once unlocked (caller
    proceeds normally); returns False and renders the password prompt itself (caller should
    st.stop() right after, matching require_live_engine/require_sport's own return contract).

    A REAL, CONFIRMED FIX, not the original design: this used to render only the warning text
    above and never the actual text_input a person would type a password INTO -- meaning
    trading_unlocked could never become True by any real path, and Bet Log/Track Record were
    permanently inaccessible to everyone, forever, with no visible way to unlock them. Caught
    directly from a real report ("Bet log and Track record do not have the entry box for the
    password"). Now actually renders the input, checks it against the real secret via this
    module's own _check_trading_password, and sets session_state on a correct entry -- in the
    SAME script run the correct password is submitted, so the caller's own
    `if not require_trading_access(...): st.stop()` pattern proceeds immediately with no extra
    rerun/flicker, matching every other require_* gate's own return-True-this-run contract."""
    import streamlit as st
    if st.session_state.get("trading_unlocked") or st.session_state.get("office_unlocked"):
        return True
    st.warning(f"🔒 {page_name} needs a separate password — this is real trading history, kept "
              f"apart from the rest of the owner build.")
    entered = st.text_input("Trading password", type="password", key="trading_password_input")
    if entered:
        if _check_trading_password(entered, st.secrets.get("TRADING_PASSWORD")):
            st.session_state["trading_unlocked"] = True
            return True
        st.error("Incorrect password.")
    return False

def team_trend_tag(recent: Optional[float], season: Optional[float]) -> Tuple[str, Optional[float]]:
    """Turns a team's own recent scoring output vs. their season norm into one of 3 tags -- the
    SAME thresholds and label style wnba_projections/nba_projections/ncaamb_projections' own
    per-market "Defense Trend" already uses (📈/📉/➡️, 1.08/0.92 cutoffs), reused here on
    purpose rather than reinvented, so "trending" means the same thing everywhere on this
    platform, not a subtly different bar depending which page you're looking at.

    ADDED DIRECTLY ON REQUEST, closing a real, evidenced gap: multiple real traders in this
    project's own community independently described watching an entire team's lineup produce
    while their own specific pick didn't ("everybody around 'em in the lineup gets a homerun or
    a hit"), and the underlying signal (a team's own recent-vs-season scoring rate) either
    existed but never reached the actual pick page (MLB: get_team_recent_form was real, wired
    only into Game Watch), or didn't exist at all yet (WNBA/NBA/NCAAMB had the OPPONENT's
    defensive trend but nothing for the player's OWN team's offense; NFL/NCAAF had neither).
    This is the shared, final step every sport's own team-trend function now feeds into.

    Returns (tag, ratio). ratio is None (not a fabricated 1.0) when either input is missing or
    season is zero/None -- ratio can't be computed, so the tag is honestly "➡️ Steady" (the
    neutral default) rather than a computed-looking number with nothing real behind it."""
    if recent is None or season is None or season <= 0:
        return "➡️ Steady", None
    ratio = recent / season
    if ratio >= 1.08:
        return "📈 Hot", round(ratio, 2)
    if ratio <= 0.92:
        return "📉 Cold", round(ratio, 2)
    return "➡️ Steady", round(ratio, 2)



def et_clock(game_iso) -> str:
    """Nov 22 (owner: "TD engine does not have times"): a game's start as "1:00 PM" New York, or "" when unknown."""
    dt = game_dt(game_iso)
    if dt is None:
        return ""
    try:
        import pytz
        return dt.astimezone(pytz.timezone("US/Eastern")).strftime("%-I:%M %p")
    except Exception:                                           # noqa: BLE001
        return ""
