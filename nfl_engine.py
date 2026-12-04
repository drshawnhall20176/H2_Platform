"""
nfl_engine.py — NFL data layer using nflreadpy.

LIBRARY CHOICE, CONFIRMED DURING SCOPING, NOT THE ORIGINAL DRAFT'S ASSUMPTION: this replaces an
earlier draft built on nfl_data_py. Checked directly against the source during this build:
nfl_data_py's own README now reads "nfl_data_py has been deprecated in favour of nflreadpy. All
future development will occur in nflreadpy and users are encouraged to switch immediately. No
further nfl_data_py maintenance or updates are planned." — the repo was archived Sep 25, 2025, last
release Sep 2024. Building new production code on an abandoned library was the wrong call, so this
is a full rewrite on nflreadpy (nflverse's own actively-maintained successor, v0.1.5 as of this
build, confirmed installable via `pip install nflreadpy` — a standard PyPI package, not a fragile
GitHub-only install). Honest caveat carried forward: nflreadpy's own lifecycle badge reads
"experimental," not stable 1.0 — the same "unofficial API, not guaranteed stable" posture this
platform already carries for ESPN's endpoints applies here too.

EVERY COLUMN NAME BELOW WAS CONFIRMED AGAINST REAL, LIVE DATA during this build (not just
documentation) — `nflreadpy` was actually installed and queried in the build sandbox:
load_schedules([2025]) returned 285 real rows (game_id like "2025_01_DAL_PHI", away_rest/home_rest
already computed, real scores); load_player_stats([2025], summary_level="week") returned 19,421
real rows with a real, verified Patrick Mahomes line (Week 1: 24/39, 258 yards, 1 TD); load_rosters
and load_injuries both confirmed live with real 2025 data. Column names throughout this module are
the CONFIRMED real ones, not guessed.

CRITICAL PERFORMANCE FIX vs. the original draft, not a style choice: the old code called
nfl.import_play_data([season]) — the FULL season's raw play-by-play (tens of thousands of rows) —
INSIDE player_game_log(), meaning it would reload the entire season's play-by-play from scratch
for EVERY SINGLE PLAYER on a slate. For a ~50-player week, that's ~50 redundant full-season loads.
nflreadpy's load_player_stats() returns PRE-AGGREGATED per-player-per-week rows directly — no
manual play-by-play aggregation needed at all — and this module loads it ONCE per build_slate()
call, then filters the single in-memory DataFrame per player, the same "load once per slate, not
once per player" discipline every other sport's engine in this platform already follows.

WEEKLY, NOT DAILY, SLATE STRUCTURE — the one genuine structural difference from every other sport
here: NFL games happen as a whole WEEK's slate (Thu-Mon), not on individual calendar dates the way
MLB/WNBA/NBA/NCAAMB do. Rather than redesign the shared layer's date-picker UI (every page in this
platform calls sport.engine.build_slate(date_str) and expects one calendar date in, one slate out),
build_slate(date_str) here RESOLVES the date to whichever NFL week it falls in (or the next
upcoming week, or the season's last week if the date is past it — see _resolve_week's own
docstring) and returns that WHOLE WEEK's games. Same interface the rest of the platform already
expects; NFL just looks like "a daily sport where a run of consecutive dates happens to share the
same slate," which is honestly what it is.

POSITION-AWARE, NOT ONE-SIZE-FITS-ALL, LIKE BASKETBALL'S CORE 4: a QB doesn't have receptions, a
WR doesn't have pass yards. player_row() only attaches the markets relevant to a player's own
position — see _MARKETS_FOR_POSITION below — rather than blindly projecting all four for everyone
the way basketball's Points/Rebounds/Assists/Threes apply to every rotation player regardless of
position.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

# Nov 30 (members' site over its memory limit; NFL Hot Hand added 1.5 GB): nflreadpy keeps every downloaded season in
# RAM for a day by default. On disk instead -- its own supported mode -- so a page reads the file and lets it go.
import os as _os
import tempfile as _tempfile
_os.environ.setdefault("NFLREADPY_CACHE", "filesystem")
_os.environ.setdefault("NFLREADPY_CACHE_DIR", _os.path.join(_tempfile.gettempdir(), "nflreadpy"))

try:
    import nflreadpy as nfl
except ImportError:
    raise ImportError("Install nflreadpy: pip install nflreadpy")
try:                                                          # also when another module imported nflreadpy first
    from nflreadpy.config import update_config as _nfl_update_config
    # Nov 30: a Path, not a string -- update_config stores the value as given, and the cache calls .mkdir() on it
    # ('str' object has no attribute 'mkdir': every NFL stats download failed after #655)
    from pathlib import Path as _Path
    _nfl_update_config(cache_mode="filesystem", cache_dir=_Path(_os.environ["NFLREADPY_CACHE_DIR"]))
except Exception:                                             # noqa: BLE001 -- an older nflreadpy: env vars only
    pass

import config_nfl as CFG

logger = logging.getLogger(__name__)


def _diag(msg: str) -> None:
    """Stage-by-stage visibility for the ONE failure mode logging.exception can't catch: every
    fetch succeeding while the parsing code quietly extracts nothing, because the real shape
    doesn't match what was coded against. print() (not the `logging` module) — Streamlit Cloud's
    log viewer reliably captures stdout, the same finding that shaped every other sport's engine
    in this platform."""
    print(f"[NFL] {msg}", flush=True)


# Per-position market applicability. A market only gets projected for positions that genuinely
# generate that stat — a RB with zero pass attempts doesn't get a "Pass Yards" row just because
# the market exists on the platform. QB's rushing yards deliberately excluded from v1: mobile QBs
# do carry meaningful rush volume, but folding a QB's rushing into the same "Rush Yards" market as
# RBs would mix two very different opportunity profiles under one line/market — worth a real,
# separate design decision later, not a quick addition here.
_MARKETS_FOR_POSITION: Dict[str, List[str]] = {
    "QB": ["player_pass_yds", "player_pass_attempts", "player_pass_completions",
           "player_pass_interceptions", "player_pass_tds", "player_rush_tds"],
    "RB": ["player_rush_yds", "player_rush_attempts", "player_rush_tds", "player_receptions",
           "player_reception_yds"],
    "WR": ["player_receptions", "player_reception_yds"],
    "TE": ["player_receptions", "player_reception_yds"],
    "FB": ["player_rush_yds", "player_rush_attempts", "player_rush_tds", "player_receptions",
           "player_reception_yds"],
    "K": ["player_field_goals", "player_fg_attempts"],
}

# Anytime TD is a market for every position that can score a rushing/receiving touchdown (the same
# set nfl_projections._TD_ELIGIBLE_POSITIONS uses), but it is NOT in _MARKETS_FOR_POSITION/_MARKET_SPEC:
# it has no rotation floor of its own. player_row adds it to a player's markets only when he already
# cleared a real role floor for his position, so adding this market never changes who is on the slate.
ANYTIME_TD_MARKET = "player_anytime_td"
_ANYTIME_TD_POSITIONS = {"QB", "RB", "WR", "TE", "FB"}

# A market's floor can differ by position: a QB's Rushing TDs market is gated on his PASS attempts (a
# starting QB), not on carries, which a QB rarely reaches 4 of -- only RB/FB use the carries floor.
_FLOOR_OVERRIDE = {("QB", "player_rush_tds"): ("attempts", CFG.MIN_QB_ATTEMPTS)}

# odds_market_key -> (weekly-stats column, display name, rotation-floor stat column, floor value).
# The rotation floor is checked against the SAME player's own average of the floor column — see
# player_row — not a fixed global threshold, since "enough volume to matter" means something
# different for a QB's attempts than a WR's targets.
_MARKET_SPEC: Dict[str, Tuple[str, str, str, float]] = {
    "player_pass_yds":     ("passing_yards",   "Pass Yards",     "attempts",  CFG.MIN_QB_ATTEMPTS),
    "player_rush_yds":     ("rushing_yards",   "Rush Yards",     "_touches",  CFG.MIN_RB_TOUCHES),
    "player_receptions":   ("receptions",      "Receptions",     "targets",   CFG.MIN_WR_TARGETS),
    "player_reception_yds": ("receiving_yards", "Receiving Yards", "targets", CFG.MIN_WR_TARGETS),
    # Added on request. nflreadpy's own weekly columns: "attempts" = PASS attempts, "completions",
    # "passing_interceptions" (thrown), "carries" = rush attempts, "fg_made" / "fg_att" (kickers).
    "player_pass_attempts":      ("attempts",              "Pass Attempts",     "attempts", CFG.MIN_QB_ATTEMPTS),
    "player_pass_completions":   ("completions",           "Pass Completions",  "attempts", CFG.MIN_QB_ATTEMPTS),
    "player_pass_interceptions": ("passing_interceptions", "Interceptions",     "attempts", CFG.MIN_QB_ATTEMPTS),
    "player_rush_attempts":      ("carries",               "Rush Attempts",     "carries",  CFG.MIN_RB_CARRIES),
    # Passing / rushing touchdown COUNTS (Over/Under, e.g. Over 1.5 passing TDs) -- distinct from
    # Anytime TD, which is "any rushing or receiving TD". A QB's rushing TDs are his own market here.
    "player_pass_tds":           ("passing_tds",           "Passing TDs",       "attempts", CFG.MIN_QB_ATTEMPTS),
    "player_rush_tds":           ("rushing_tds",           "Rushing TDs",       "carries",  CFG.MIN_RB_CARRIES),
    "player_field_goals":        ("fg_made",               "FG Made",           "fg_att",   CFG.MIN_K_FG_ATT),
    "player_fg_attempts":        ("fg_att",                "FG Attempted",      "fg_att",   CFG.MIN_K_FG_ATT),
}


# --------------------------------------------------------------------------- schedule / weeks
def get_schedule(season: int) -> List[Dict[str, Any]]:
    """Full-season schedule: [{game_id, week, game_date, game_time, home_team, away_team,
    home_score, away_score, home_rest, away_rest}, ...]. away_rest/home_rest come DIRECTLY from
    nflreadpy's schedule data — confirmed live — so unlike every basketball engine in this
    platform, NFL doesn't need to compute rest days itself by scanning recent games; the schedule
    already has it.

    A REAL, CONFIRMED FIX, not the original design: game_time (nflreadpy's own real "gametime"
    column, e.g. "20:20" for an 8:20 PM ET kickoff) used to simply never be extracted here at
    all -- a real, reported gap (NFL.com showing a real kickoff time for a game this platform's
    own schedule displayed as "Time TBD"), NOT a genuine limitation of the underlying data as an
    earlier version of this docstring claimed. Confirmed directly against nflreadr's own real
    published data dictionary and a real sample pull (nflreadr.nflverse.com/reference/load_
    schedules.html): "gametime" is a real, live column on modern seasons, Eastern Time, 24-hour
    HH:MM (matching NFL broadcast convention exactly -- the same "20:20" shown there IS "8:20 PM
    ET"). Genuinely NA/missing for older/historical seasons in nflreadr's own real data (its own
    published 1999 example shows NA) -- callers should still treat a missing/unparseable
    game_time as an honest "don't know," not assume it's always populated.

    PRESEASON, RESOLVED AS A REAL DATA-SOURCE LIMITATION, NOT A FIXABLE BUG: confirmed directly
    against a real, live nflreadpy pull (a real 2025 season schedule) that load_schedules()
    returns ONLY regular-season and playoff games (game_type in {REG, WC, DIV, CON, SB}) -- zero
    preseason rows, for a season that's fully complete and therefore has no missing-data excuse.
    nflreadpy's own load_schedules() signature has no season_type/game_type parameter to request
    preseason specifically either (confirmed via its own docstring) -- this isn't this platform
    choosing to exclude preseason, the underlying data source doesn't carry it at all through this
    function. Supporting NFL preseason for real would need an entirely different data source, not
    a code fix here -- a genuinely separate, much larger project, not something this function's
    own logic could be changed to unlock. (Unrelated to the game_time fix above -- this remains a
    real, separate, still-open gap.)"""
    df = _schedule_frame(season)
    if df is None:
        return []
    if df.empty:
        _diag(f"get_schedule({season}): load_schedules returned 0 rows")
        return []

    out = []
    for _, r in df.iterrows():
        try:
            out.append({
                "game_id": r["game_id"], "week": int(r["week"]), "game_date": r.get("gameday"),
                "game_time": r.get("gametime"),
                "home_team": r["home_team"], "away_team": r["away_team"],
                "home_score": r.get("home_score"), "away_score": r.get("away_score"),
                "home_rest": r.get("home_rest"), "away_rest": r.get("away_rest"),
                # Game-environment fields (additive; None when a season's data lacks them): the home team's
                # expected margin (positive = home favoured), the closing total, and the roof type. The Position
                # Matchups game log filters on them.
                "spread_line": r.get("spread_line"), "total_line": r.get("total_line"), "roof": r.get("roof"),
                # Nov 22: "Home" or "Neutral" (international games) -- the Game Lab gives no home field at a neutral site
                "location": r.get("location"),
            })
        except (KeyError, ValueError):
            continue
    _diag(f"get_schedule({season}): {len(out)} game(s)")
    return out


_CSV_CACHE: Dict[str, tuple] = {}            # the whole CSV (~2 MB), kept an hour in this process
SCHEDULE_CSV = "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv"


def _schedule_frame(season: int, csv_reader=None):
    """Nov 25 (owner: NFL player cards said "no NFL game" on Thanksgiving week): nflverse's schedules release dropped
    games.parquet (only games.csv is left), so nflreadpy 0.1.5's load_schedules 404s and every NFL page saw an empty
    schedule. nflreadpy first; on failure the release's CSV, filtered to the season. None when both fail."""
    try:
        return nfl.load_schedules([season]).to_pandas()
    except Exception as exc:                                    # noqa: BLE001
        logger.warning("NFL load_schedules failed for season %s (%s); trying the CSV", season, exc)
    try:
        import time
        import pandas as pd
        hit = _CSV_CACHE.get("all")
        if csv_reader is None and hit and time.time() - hit[0] < 3600:
            full = hit[1]
        else:
            full = (csv_reader or pd.read_csv)(SCHEDULE_CSV)
            if csv_reader is None:
                _CSV_CACHE["all"] = (time.time(), full)
        df = full[full["season"] == int(season)].copy()
        for c in ("home_score", "away_score", "spread_line", "total_line", "home_rest", "away_rest"):
            if c in df:
                df[c] = df[c].astype(object).where(df[c].notna(), None)
        return df
    except Exception:                                           # noqa: BLE001
        logger.exception("NFL schedule CSV failed for season %s", season)
        return None


def _resolve_week(schedule: List[Dict], date_str: str) -> Optional[int]:
    """Which NFL week a calendar date belongs to, for build_slate(date_str)'s weekly-slate
    resolution (see module docstring for why this exists at all).

    Rule, in order:
      1. date_str falls within [that week's earliest game, that week's latest game + 1 day] for
         some week -> that week (the +1 day buffer covers a date picked the morning after a
         Monday-night game, still "that week" for grading/browsing purposes).
      2. Otherwise, the NEXT week whose earliest game is still in the future -> that week (picking
         a bye-week Tuesday should show the upcoming week's slate, not nothing).
      3. Otherwise (date is past the whole loaded season) -> the LAST week in the schedule, so an
         off-season date still resolves to something browsable (the most recently completed week)
         rather than silently returning empty.
      4. Empty schedule -> None."""
    if not schedule:
        return None
    by_week: Dict[int, List[str]] = {}
    for g in schedule:
        d = g.get("game_date")
        if d:
            by_week.setdefault(g["week"], []).append(d)

    ranges = {wk: (min(ds), max(ds)) for wk, ds in by_week.items()}
    for wk, (lo, hi) in sorted(ranges.items()):
        hi_buffered = (datetime.strptime(hi, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        if lo <= date_str <= hi_buffered:
            return wk
    upcoming = sorted(wk for wk, (lo, _hi) in ranges.items() if lo > date_str)
    if upcoming:
        return upcoming[0]
    return max(ranges) if ranges else None


def kickoff_utc_iso(game_date: Optional[str], game_time: Optional[str]) -> Optional[str]:
    """A game's real kickoff as an ISO-8601 UTC string ("2026-10-04T17:00:00Z"), built from the
    schedule's bare calendar date plus nflreadpy's own "gametime" (Eastern Time, 24-hour HH:MM, so
    "13:00" is 1:00 PM ET -- see get_schedule's own docstring). Returns None when either piece is
    missing/unparseable (an honest "we don't know the kickoff", never a guessed time).

    A REAL, CONFIRMED BUG THIS CLOSES: every NFL page that buckets games by time (Slip Lab's Time
    slot, Best Bets, the Matchup/Hot Hand/TD labs...) reads a game's start through sports.game_dt,
    which expects a full timestamp like every other sport carries. NFL's `game_date` was only ever
    the bare date ("2026-10-04"), with the kickoff clock sitting unused next to it in the schedule --
    so NFL games had no real start time to bucket by (Time slot showed only "TBD", Game list fell
    back to alphabetical). The schedule's own `game_date` stays a bare date on purpose (week
    resolution and the schedule page compare it as a plain YYYY-MM-DD string)."""
    if not game_date or not isinstance(game_date, str) or not game_time or not isinstance(game_time, str):
        return None
    try:
        import pytz
        hour, minute = (int(x) for x in game_time.split(":")[:2])
        naive = datetime.strptime(game_date[:10], "%Y-%m-%d").replace(hour=hour, minute=minute)
        return pytz.timezone("US/Eastern").localize(naive).astimezone(pytz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError):
        return None


def games_for_week(schedule: List[Dict], week: int) -> List[Dict]:
    return [g for g in schedule if g["week"] == week]


def get_team_recent_scoring(team_abbr: str, schedule: List[Dict], before_week: int,
                            n: int = 4) -> Optional[Dict[str, float]]:
    """This team's own points scored, recent (last n completed games before before_week) vs.
    season-to-date -- built entirely from the already-fetched full-season schedule (get_schedule),
    zero new network calls. n=4 (roughly a quarter-season) is NFL's own natural "recent stretch"
    unit for a 17-18 game season -- not the basketball/MLB "last 15 games" convention borrowed
    wholesale from a sport with 10x as many games, which wouldn't mean the same thing here.

    ADDED DIRECTLY ON REQUEST, closing a real, evidenced gap: NFL had no team-level scoring trend
    signal of any kind before this -- see sports.team_trend_tag's own docstring for the full
    reasoning behind this whole cross-sport effort, prioritized specifically because NFL's own
    season is close.

    Returns None if this team has no completed (real-score) games before before_week at all -- an
    honest "no data yet" (start of season/first few weeks), not a fabricated average. Otherwise
    {"recent_avg": float, "season_avg": float, "recent_games": int, "season_games": int}."""
    played = [g for g in schedule if g["week"] < before_week
             and (g.get("home_team") == team_abbr or g.get("away_team") == team_abbr)]
    scored = []
    for g in sorted(played, key=lambda g: g["week"]):
        is_home = g.get("home_team") == team_abbr
        pts = g.get("home_score") if is_home else g.get("away_score")
        if pts is not None:
            scored.append(float(pts))
    if not scored:
        return None
    recent = scored[-n:]
    return {"recent_avg": sum(recent) / len(recent), "season_avg": sum(scored) / len(scored),
           "recent_games": len(recent), "season_games": len(scored)}


# --------------------------------------------------------------------------- rosters
def get_team_roster(team_abbr: str, season: int) -> List[Dict[str, Any]]:
    """A team's roster for a season: [{id, name, position}, ...]. id is the GSIS id (e.g.
    "00-0033873") — confirmed live to be the SAME id format load_player_stats uses, so the two
    join cleanly with no separate id-mapping step. Empty gsis_id rows (confirmed real: some
    recently-signed/practice-squad players have none yet) are skipped, not guessed at."""
    try:
        raw = nfl.load_rosters([season])
        # Nov 30: one team's rows to pandas, not the whole league's -- this runs once per team on a slate
        team_df = (raw.filter(raw["team"] == team_abbr).to_pandas() if hasattr(raw, "filter") and hasattr(raw, "columns")
                   and not hasattr(raw, "iloc") else raw.to_pandas())
    except Exception:
        logger.exception("NFL load_rosters failed for season %s", season)
        return []
    team_df = team_df[team_df["team"] == team_abbr]
    if team_df.empty:
        _diag(f"get_team_roster({team_abbr}, {season}): 0 players found for this team")
        return []
    out = []
    for _, r in team_df.iterrows():
        gid = r.get("gsis_id")
        if not gid:
            continue
        out.append({"id": gid, "name": r.get("full_name"), "position": r.get("position")})
    return out


# --------------------------------------------------------------------------- weekly stats
# Confirmed directly against a real, live nflreadpy pull (not guessed) -- a real 2025-season
# query showed these columns exist and carry genuine non-zero values for real defensive players.
_IDP_STAT_COLS = ["def_tackles_solo", "def_tackles_with_assist", "def_tackles_for_loss",
                 "def_sacks", "def_qb_hits", "def_interceptions", "def_pass_defended",
                 "def_fumbles_forced", "def_tds", "def_safeties"]


_WEEKLY: Dict = {}                 # Dec 3: season -> (loaded at, DataFrame), see load_season_weekly_stats
WEEKLY_TTL = 6 * 3600


def load_season_weekly_stats(season: int) -> pd.DataFrame:
    """Dec 3 (the members' site climbed from 1.4 to 2.7 GB on a Thursday-night-football evening with one visitor): this
    built a fresh copy of the whole season's table on every call, and position_data keeps a memo keyed by that copy's
    id -- so every football card on the slate held another full season in memory until the memo filled. Now one copy
    per season per process, refreshed every WEEKLY_TTL (the file changes weekly). Callers treat it as read-only.
    """
    import time as _time
    hit = _WEEKLY.get(season)
    if hit is not None and _time.time() - hit[0] < WEEKLY_TTL:
        return hit[1]
    df = _load_season_weekly_stats(season)
    if df is not None and len(df):
        for k in [k for k in _WEEKLY if k not in (season, season - 1)]:
            _WEEKLY.pop(k, None)                                 # two seasons at most
        _WEEKLY[season] = (_time.time(), df)
    return df


def _load_season_weekly_stats(season: int) -> pd.DataFrame:
    """The season's full weekly player-stats table, loaded ONCE — see module docstring for why
    this matters (the performance bug this replaces). Callers (build_slate) load this a single
    time per build and pass the DataFrame around; nothing in this module re-fetches per player.

    PRE-SEASON GUARD: nflreadpy raises 404 before the new season's weekly stats file exists on
    nflverse-data. Confirmed from live log: stats_player_week_2026.parquet 404s before Week 1.
    Capped to nfl.get_current_season() so we never even attempt the 404 -- a clean skip, not a
    failed download. The corresponding before_week adjustment (999 instead of current week) is
    handled in build_slate itself, which is the only caller and the right place to own it."""
    # Cap season to what nflreadpy actually has -- get_current_season() returns 2025 pre-season
    max_available = nfl.get_current_season()
    if season > max_available:
        _diag(f"load_season_weekly_stats({season}): season not yet published by nflreadpy "
             f"(max={max_available}), using {max_available}")
        season = max_available

    try:
        df = nfl.load_player_stats([season], summary_level="week").to_pandas()
    except Exception:
        logger.exception("NFL load_player_stats failed for season %s", season)
        return pd.DataFrame()
    if df.empty:
        _diag(f"load_season_weekly_stats({season}): load_player_stats returned 0 rows")
    # NOT df.get("carries", 0).fillna(0): DataFrame.get() returns the literal default (an int,
    # not a Series) when the column is entirely absent from the response, and .fillna() on an int
    # crashes — a real pandas gotcha, not a hypothetical one (caught by this module's own test
    # suite). Ensuring the columns exist first, defaulting to 0, keeps this correct whether or not
    # a real nflreadpy response happens to include them.
    for col in ("carries", "targets"):
        if col not in df.columns:
            df[col] = 0
    # Columns the newer markets (pass attempts/completions/interceptions, rush attempts, field goals,
    # anytime TD) read. nflverse's own name for interceptions thrown is "passing_interceptions"
    # (older exports called it "interceptions"); a column a given response doesn't carry defaults
    # to 0 and a null becomes 0 (a null is truthy-NaN in the `g.get(col) or 0` reads downstream).
    if "passing_interceptions" not in df.columns:
        df["passing_interceptions"] = df["interceptions"] if "interceptions" in df.columns else 0
    for col in ("completions", "attempts", "passing_interceptions", "fg_made", "fg_att",
                "passing_tds", "rushing_tds", "receiving_tds"):
        if col not in df.columns:
            df[col] = 0
        df[col] = df[col].fillna(0)
    # Anytime TD's stat: a rushing or receiving touchdown (the same definition the Anytime TD
    # Engine board uses; passing TDs are not "scoring a touchdown" for a QB).
    df["scrimmage_tds"] = df["rushing_tds"] + df["receiving_tds"]
    df["_touches"] = df["carries"].fillna(0) + df["targets"].fillna(0)
    for col in _IDP_STAT_COLS:
        if col not in df.columns:
            df[col] = 0
    return df


def player_recent_games(weekly: pd.DataFrame, player_id: str, before_week: int,
                        n: int = CFG.RECENT_GAMES_N) -> List[Dict]:
    """This player's last n games STRICTLY BEFORE before_week this season, most recent first —
    same "strictly before" discipline as every other sport's engine (see basketball_engine.py's
    get_team_recent_game_ids docstring for the full lookahead-bias reasoning; identical concern
    applies here: grading a past week must not leak that week's own result into its own sample).

    HONEST V1 LIMITATION, not silently papered over: before_week=1 has no games before it AT ALL
    within the season, so week 1 of any season returns an empty slate for every player, even once
    real data exists — there's no within-season "recent form" yet at the very start. Deliberately
    NOT reaching into the PRIOR season to fill the gap: roster churn (trades, free agency, the
    draft) matters far more year-over-year in the NFL than within one season, so a player's LAST
    season's numbers on a DIFFERENT team could actively mislead rather than help. Worth a real,
    separate design decision later (e.g. a explicit "early-season, low-confidence" mode), not a
    rushed fix folded in here."""
    if weekly.empty:
        return []
    rows = weekly[(weekly["player_id"] == player_id) & (weekly["week"] < before_week)]
    rows = rows.sort_values("week", ascending=False).head(n)
    return rows.to_dict("records")


# --------------------------------------------------------------------------- IDP (defensive fantasy)
# Raw nflreadpy position codes -> the platform's own existing IDP filter categories (DB/LB/DL/
# DE/CB/S) -- confirmed against a real live pull of players with genuine defensive stat lines,
# not guessed. LB sub-positions (MLB/ILB/OLB) collapse to "LB"; DL sub-positions (DT/NT) collapse
# to "DL"; safety variants (FS/SAF) collapse to "S". CB/DB/DE/S already match the dropdown's own
# category names directly and pass through unchanged.
IDP_POSITION_MAP: Dict[str, str] = {
    "CB": "CB", "DB": "DB", "DE": "DE", "S": "S", "FS": "S", "SAF": "S",
    "LB": "LB", "MLB": "LB", "ILB": "LB", "OLB": "LB",
    "DL": "DL", "DT": "DL", "NT": "DL",
}


def get_idp_candidates(weekly: pd.DataFrame, before_date: str, season: int) -> List[Dict[str, Any]]:
    """Real defensive players with a genuine recent IDP snap footprint, each with their own
    season-to-date recent-game AVERAGE for every real defensive stat column nflreadpy provides
    (def_tackles_solo, def_sacks, def_interceptions, def_pass_defended, etc.) -- the actual
    missing piece behind a long-open item: the fantasy position filter already offered DB/LB/DL/
    DE/CB/S as real options, but nothing in this engine ever computed a real defensive stat for
    any of them, so selecting one silently produced an empty list, not wrong data — there was no
    path from those positions to any real number at all, not a bug in an existing computation.

    POSITION NORMALIZATION, a second real, confirmed gap this closes: nflreadpy's own position
    codes are far more granular than the platform's existing dropdown (MLB/ILB/OLB for
    linebackers, DT/NT for defensive tackles, FS/SAF for safeties) -- IDP_POSITION_MAP collapses
    these to the dropdown's own existing categories, confirmed against a real position-value
    query on real defensive stat rows, not assumed.

    Reuses player_recent_games (already generic over every column in `weekly`, including these
    defensive ones) for the actual per-player averaging — no new fetch, no new caching, the exact
    same mechanism offensive stats already use here, just pointed at different columns.

    Candidate selection: the most recent completed week's own rows, filtered to a raw position
    this module maps to a real IDP category, with at least one genuine defensive stat recorded
    that week — excludes the occasional stray def_fumbles credit an offensive player picks up
    recovering their own fumble (a real player, just not a real IDP-relevant one).

    Returns [{"player", "player_id", "team", "position" (normalized), plus each raw def_* column
    as a PER-GAME AVERAGE, not a total}, ...] for players with at least one real recent game."""
    if weekly.empty:
        return []
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return []

    recent_weeks = weekly[weekly["week"] < week]
    if recent_weeks.empty:
        return []
    latest_week = int(recent_weeks["week"].max())
    latest_rows = recent_weeks[recent_weeks["week"] == latest_week]
    candidates = latest_rows[
        latest_rows["position"].isin(IDP_POSITION_MAP)
        & (latest_rows[_IDP_STAT_COLS].fillna(0).sum(axis=1) > 0)
    ]

    out: List[Dict[str, Any]] = []
    seen_pids = set()
    for _, r in candidates.iterrows():
        pid = r.get("player_id")
        if pid is None or pid in seen_pids:
            continue
        seen_pids.add(pid)
        recent = player_recent_games(weekly, pid, before_week=week)
        if not recent:
            continue
        n = len(recent)
        row = {"player": r.get("player_display_name"), "player_id": pid,
              "team": r.get("team"), "position": IDP_POSITION_MAP[r["position"]]}
        for col in _IDP_STAT_COLS:
            total = sum(float(g.get(col) or 0) for g in recent)
            row[col] = total / n
        out.append(row)
    return out


# Real, standard IDP fantasy scoring — ONE common, clearly-labeled convention (close to
# Sleeper's/ESPN's own defaults: solo tackle 1pt, assist 0.5pt, sack 2pt, INT 3pt, forced fumble
# 2pt, pass defended 1pt, defensive TD 6pt, safety 2pt), NOT asserted as a universal standard —
# IDP scoring varies meaningfully by league (some score assists at a full point, some score INTs
# higher, some don't score pass-defended at all). Shown plainly in the UI as one convention, same
# honesty already established for the PPR/Half PPR/Standard receiving toggle right next to it.
IDP_SCORING: Dict[str, float] = {
    "def_tackles_solo": 1.0, "def_tackles_with_assist": 0.5, "def_sacks": 2.0,
    "def_interceptions": 3.0, "def_pass_defended": 1.0, "def_fumbles_forced": 2.0,
    "def_tds": 6.0, "def_safeties": 2.0,
}


def idp_fantasy_points(row: Dict[str, Any]) -> float:
    """Fantasy points for one IDP candidate row (from get_idp_candidates), using IDP_SCORING's
    own documented, single-convention weights. A missing stat column contributes 0, not a crash
    — a defender genuinely averaging 0 sacks recently is real information, not missing data."""
    return sum(IDP_SCORING[col] * float(row.get(col) or 0) for col in IDP_SCORING)


# --------------------------------------------------------------------------- injuries
def get_team_injuries(team_abbr: str, season: int, week: int) -> List[Dict[str, Any]]:
    """Team injury report for one team/week: [{"player", "status", "position", "return_date",
    "comment"}, ...] — same shape basketball_engine.get_team_injuries returns, so any shared
    display code works unchanged. return_date is always None here, honestly — NFL's real injury
    report data (confirmed live) has no return-date field the way ESPN's basketball injury
    endpoint does; reporting one anyway would mean inventing it. comment combines the primary and
    secondary reported injury (e.g. "Knee" or "Knee, Ankle"), the closest real analog to ESPN's
    shortComment field this data actually has."""
    # SEASON CAP: nflreadpy raises ValueError when season > get_current_season() (confirmed from
    # live log: "Season must be between 2009 and 2025"). Cap to avoid crashing before 2026 data
    # is published. nfl is the module-level nflreadpy import.
    try:
        safe_season = min(season, nfl.get_current_season())
        df = nfl.load_injuries([safe_season]).to_pandas()
    except Exception:
        logger.exception("NFL load_injuries failed for season %s", season)
        return []
    rows = df[(df["team"] == team_abbr) & (df["week"] == week)]
    if rows.empty:
        return []
    out = []
    for _, r in rows.iterrows():
        parts = [p for p in (r.get("report_primary_injury"), r.get("report_secondary_injury")) if p and str(p) != "nan"]
        out.append({
            "player": r.get("full_name"), "status": r.get("report_status"),
            "position": r.get("position"), "return_date": None,
            "comment": ", ".join(parts) if parts else None,
        })
    return out


# --------------------------------------------------------------------------- pure logic (no network)
def player_row(player: Dict, team: str, opp: str, game_label: str, game_date: Optional[str],
              recent_games: List[Dict], opp_id: Optional[str] = None,
              team_id: Optional[str] = None) -> Optional[Dict]:
    """Flat row for one player on the slate. None if the player doesn't clear ANY position-
    relevant rotation floor — filters no-real-role noise off the slate, same purpose as every
    other sport's min-minutes/min-avg-minutes filter, just keyed to opportunity stats instead of
    playing time (see config_nfl.py's own reasoning for why)."""
    position = (player.get("position") or "").upper()
    markets = _MARKETS_FOR_POSITION.get(position)
    if not markets or not recent_games:
        return None

    n = len(recent_games)

    def avg(col: str) -> float:
        return sum(float(g.get(col) or 0) for g in recent_games) / n

    cleared_markets = []
    for mkey in markets:
        floor_col, floor_val = _FLOOR_OVERRIDE.get((position, mkey), _MARKET_SPEC[mkey][2:])
        if avg(floor_col) >= floor_val:
            cleared_markets.append(mkey)
    if not cleared_markets:
        return None   # e.g. a WR who's barely played recently — real player, no real recent role
    if position in _ANYTIME_TD_POSITIONS:
        cleared_markets.append(ANYTIME_TD_MARKET)   # see ANYTIME_TD_MARKET: never changes slate membership

    row = {
        "Player": player.get("name"), "Team": team, "GameLabel": game_label, "Opp": opp,
        "Position": position,
        "PassYds": round(avg("passing_yards"), 1), "RushYds": round(avg("rushing_yards"), 1),
        "Receptions": round(avg("receptions"), 1), "RecYds": round(avg("receiving_yards"), 1),
        # private fields consumed by nfl_projections.py
        "_pid": player.get("id"), "_recent_games": recent_games, "_game_date": game_date,
        "_opp_id": opp_id, "_team_id": team_id, "_markets": cleared_markets,
    }
    return row


# --------------------------------------------------------------------------- orchestration
def _infer_season(date_str: str) -> Optional[int]:
    """Which NFL season a calendar date belongs to — NOT nflreadpy's get_current_season(), which
    (confirmed live during scoping) reports the LAST COMPLETED season during the off-season, not
    "the season currently being browsed." A January 2027 date should resolve to the 2026 season's
    playoff weeks, not have that silently coerced to whatever get_current_season() returns that
    day. Shared by build_slate and get_player_results — both need the identical rule, and having
    it in two places risked them quietly drifting apart."""
    try:
        season = int(date_str[:4])
        # NFL's season "year" runs Sep-Feb; a January/February date belongs to the PRIOR year's
        # season (e.g. "2027-01-16" is a 2026-season playoff game).
        if int(date_str[5:7]) <= 2:
            season -= 1
        return season
    except (ValueError, TypeError):
        return None


def get_player_results(date_str: str) -> Dict[str, Dict[str, float]]:
    """Actual per-player results for date_str's resolved WEEK, keyed by player id — same contract
    as mlb_engine.get_player_results/every basketball engine's own version, so retro.py's grading
    logic (grade_play/grade_slate) works identically for NFL without modification.

    RETURNS A WHOLE WEEK'S RESULTS, DELIBERATELY, NOT JUST GAMES ON THE LITERAL CALENDAR DATE —
    matches build_slate's own weekly resolution exactly, and has to: grading compares this
    function's output against a slate build_slate(date_str) already produced for a WHOLE WEEK, so
    returning only the literal date's games would silently show "no result" for most of that
    week's players whose games happened to fall on a different day within it (Thursday/Monday
    games in particular, which are common and NOT edge cases).

    Empty for weeks that haven't been played yet — the weekly-stats fetch simply won't have those
    rows (nflverse hasn't published them), which reads to grading code as "no results yet", the
    same honest degradation every other sport's get_player_results already has for future dates."""
    season = _infer_season(date_str)
    if season is None:
        _diag(f"get_player_results({date_str}): could not infer season from date_str")
        return {}
    schedule = get_schedule(season)
    week = _resolve_week(schedule, date_str)
    if week is None:
        return {}
    weekly = load_season_weekly_stats(season)
    if weekly.empty:
        return {}

    rows = weekly[weekly["week"] == week]
    out: Dict[str, Dict[str, float]] = {}
    for _, r in rows.iterrows():
        pid = r.get("player_id")
        if not pid:
            continue
        out[pid] = {
            "passing_yards": float(r.get("passing_yards") or 0),
            "rushing_yards": float(r.get("rushing_yards") or 0),
            "receptions": float(r.get("receptions") or 0),
            "receiving_yards": float(r.get("receiving_yards") or 0),
            # newer markets (see _MARKET_SPEC); retro.MARKET_STAT maps display names to these keys
            "attempts": float(r.get("attempts") or 0),
            "completions": float(r.get("completions") or 0),
            "passing_interceptions": float(r.get("passing_interceptions") or 0),
            "carries": float(r.get("carries") or 0),
            "fg_made": float(r.get("fg_made") or 0),
            "fg_att": float(r.get("fg_att") or 0),
            "scrimmage_tds": float((r.get("rushing_tds") or 0) + (r.get("receiving_tds") or 0)),
            "passing_tds": float(r.get("passing_tds") or 0),
            "rushing_tds": float(r.get("rushing_tds") or 0),
            # Nov 5: defenders' markets and the name (bets logged without an ID are matched by it)
            "tkl": sum(float(r.get(c) or 0) for c in ("def_tackles_solo", "def_tackles_with_assist", "def_tackle_assists")),
            "tkl_solo": float(r.get("def_tackles_solo") or 0),
            "sacks": float(r.get("def_sacks") or 0),
            "kick_pts": 3 * float(r.get("fg_made") or 0) + float(r.get("pat_made") or 0),
            "pat_made": float(r.get("pat_made") or 0),
            "name": r.get("player_display_name") or r.get("player_name"),
        }
    _diag(f"get_player_results({date_str}): season {season} week {week}, {len(out)} player result(s)")
    return out


def build_slate(date_str: str, season: Optional[int] = None,
                stats_date_str: Optional[str] = None) -> Tuple[List[Dict], List[Dict]]:
    """Fetch and assemble the full NFL slate for whichever week date_str resolves into (see
    _resolve_week's own docstring for the resolution rule).

    Returns (rows, meta), matching every other sport's engine contract — Edge Board/Best Bets/
    Hot Hand Engine/Matchup Lab don't need to know NFL's slate is weekly under the hood.

    season defaults to _infer_season(date_str) — see that function's own docstring for why this
    is NOT nflreadpy's get_current_season().

    stats_date_str ADDED DIRECTLY ON REQUEST: the same two-dates pattern NCAAF QB Lab/Matchup
    Lab/Player Lines/Game Lab all use. When provided and different from date_str:
    - SCHEDULE (which week, which matchups): still comes from date_str
    - PLAYER DATA (weekly stats, roster): comes from stats_date_str's own resolved season
    This is what makes "today's real 2026 matchups + 2025 player data" work before any 2026
    games have been played -- the confirmed, real reason NFL's own pre-season week showed
    nothing on every deep research page."""
    if season is None:
        season = _infer_season(date_str)
        if season is None:
            _diag(f"build_slate({date_str}): could not infer season from date_str, aborting")
            return [], []

    # Stats season: from stats_date_str when provided, else same as schedule season
    stats_season = (_infer_season(stats_date_str) if stats_date_str else None) or season

    schedule = get_schedule(season)
    week = _resolve_week(schedule, date_str)
    if week is None:
        _diag(f"build_slate({date_str}): no schedule data for season {season} -> nothing to build")
        return [], []

    # EARLY-SEASON GUARD: the old approach capped stats_season when it exceeded
    # nfl.get_current_season() -- this worked before Week 1 games were played, but once
    # nflreadpy updates get_current_season() to the new season (which it does when Week 1 starts),
    # the cap silently stops firing even though Week 1 has no prior-game data yet.
    #
    # CORRECT CHECK: does the weekly data for stats_season have ANY games before `week`?
    # If stats_season == season and week == 1, the answer is always NO. Fall back to prior season
    # automatically -- same as the baseline toggle explicitly does. After Week 2+ real games
    # accumulate and this guard stops firing.
    if stats_season == season and week <= 2:
        _probe = load_season_weekly_stats(stats_season)
        has_prior = (not _probe.empty and "week" in _probe.columns
                     and not _probe[_probe["week"] < week].empty)
        if not has_prior:
            _diag(f"build_slate({date_str}): stats_season={stats_season} week {week} has no "
                 f"prior-game data (early season) -- auto-using {stats_season - 1}")
            stats_season = stats_season - 1

    games = games_for_week(schedule, week)
    if not games:
        _diag(f"build_slate({date_str}): resolved to week {week} but 0 games found")
        return [], []

    weekly = load_season_weekly_stats(stats_season)
    if weekly.empty:
        _diag(f"build_slate({date_str}): weekly stats for stats_season={stats_season} empty")
        return [], []

    meta: List[Dict] = []
    rows: List[Dict] = []
    roster_cache: Dict[str, List[Dict]] = {}
    for g in games:
        label = f"{g['away_team']} @ {g['home_team']}"
        # Real kickoff (UTC ISO) when the schedule has it, else the bare date -- which sports.game_dt
        # treats as "time unknown" (TBD) rather than guessing midnight. See kickoff_utc_iso.
        game_start = kickoff_utc_iso(g.get("game_date"), g.get("game_time")) or g.get("game_date")
        meta.append({"label": label, "away_name": g["away_team"], "home_name": g["home_team"],
                    "game_date": game_start, "week": week,
                    "home_id": g["home_team"], "away_id": g["away_team"],
                    "home_rest": g.get("home_rest"), "away_rest": g.get("away_rest")})
        for team, opp in ((g["home_team"], g["away_team"]), (g["away_team"], g["home_team"])):
            if team not in roster_cache:
                roster_cache[team] = get_team_roster(team, stats_season)
            for player in roster_cache[team]:
                # CRITICAL FIX, found directly from live log output: when stats_season != season
                # (prior-season baseline mode), `week` is from the CURRENT season (e.g. week 1
                # of 2026), but `weekly` contains PRIOR season data (e.g. 2025). Passing
                # before_week=1 to a 2025 dataset means "games before week 1 of 2025" -- an
                # empty result by definition. Use 999 instead to include ALL prior-season games;
                # player_recent_games is already capped by n=CFG.RECENT_GAMES_N, so this
                # correctly returns the last N games of the prior season, not the whole year.
                stats_before_week = 999 if stats_season != season else week
                recent = player_recent_games(weekly, player["id"], stats_before_week)
                row = player_row(player, team, opp, label, game_start, recent,
                                 opp_id=opp, team_id=team)
                if row is not None:
                    rows.append(row)

    if stats_season != season:
        _diag(f"build_slate({date_str}): season {season} week {week}, {len(games)} game(s) -> "
             f"{len(rows)} player(s) cleared rotation floor (using {stats_season} stats as baseline)")
    else:
        _diag(f"build_slate({date_str}): season {season} week {week}, {len(games)} game(s) -> "
             f"{len(rows)} player(s) cleared a rotation floor")
    return rows, meta


# --------------------------------------------------------------------------- Matchup Lab support
def team_abbrs_from_meta(meta: List[Dict]) -> Dict[str, str]:
    """{team_id: abbreviation} for every team on the slate — trivial for NFL, since the team_id
    build_slate already uses IS the ESPN/nflverse abbreviation ("KC", "LAC", ...), unlike ESPN
    basketball's numeric team ids needing a real lookup. Kept as its own function anyway, not
    inlined at call sites — same interface every sport-dispatching page expects
    (basketball_engine.py's own team_abbrs_from_meta plays the identical role there)."""
    out: Dict[str, str] = {}
    for g in meta:
        out[g["home_id"]] = g["home_id"]
        out[g["away_id"]] = g["away_id"]
    return out


def get_player_season_games(player_id: str, before_date: str, max_games: int = 25) -> List[Dict]:
    """This player's full game log for the season so far (any opponent), most recent first —
    the baseline Matchup Lab compares a head-to-head sample against. max_games=25 comfortably
    covers a full 17-game regular season plus a playoff run, without needing basketball's
    days_back windowing (NFL has no equivalent "how far back to scan" concern — weeks are
    globally sequential within a season, see _resolve_week's own docstring)."""
    season = _infer_season(before_date)
    if season is None:
        return []
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return []
    weekly = load_season_weekly_stats(season)
    return player_recent_games(weekly, player_id, before_week=week, n=max_games)


def get_season_logs(date_str: str, player_ids: List[str], max_games: int = 25) -> Dict[str, List[Dict]]:
    """{player id: this season's games before the slate's week, most recent first} for many players from ONE read of the
    season's weekly stats (get_player_season_games reads it once per player). A player with no games yet is simply
    absent from the result. Empty when the schedule or the stats aren't available."""
    wanted = set(player_ids or [])
    season = _infer_season(date_str)
    if not wanted or season is None:
        return {}
    schedule = get_schedule(season)
    week = _resolve_week(schedule, date_str)
    if week is None:
        return {}
    weekly = load_season_weekly_stats(season)
    if weekly.empty:
        return {}
    sub = weekly[(weekly["player_id"].isin(wanted)) & (weekly["week"] < week)].sort_values("week", ascending=False)
    out: Dict[str, List[Dict]] = {}
    for rec in sub.to_dict("records"):
        games = out.setdefault(rec["player_id"], [])
        if len(games) < max_games:
            games.append(rec)
    return out


def get_team_injuries_for_date(team_abbr: str, date_str: str) -> List[Dict[str, Any]]:
    """get_team_injuries for the week the slate date falls in. [] when the season or week can't be resolved."""
    season = _infer_season(date_str)
    if season is None:
        return []
    week = _resolve_week(get_schedule(season), date_str)
    if week is None:
        return []
    return get_team_injuries(team_abbr, season, week)


def get_player_history_vs_opponent(player_id: str, opp_abbr: str, before_date: str,
                                   max_games: int = 10) -> List[Dict]:
    """This player's stats in every game THIS SEASON their team has played against one specific
    opponent, most recent first. Genuinely likely to come back EMPTY more often than not — most
    NFL opponents meet exactly once a season (division rivals meet twice, home and away), unlike
    a sport with a balanced round-robin schedule. That's the honest, common case here, not the
    exception — reported honestly rather than padded with a guess or reaching into a prior
    season (a team's roster the year before tells you less than nothing reliable about how a
    reshuffled roster plays this year)."""
    season = _infer_season(before_date)
    if season is None:
        return []
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return []
    weekly = load_season_weekly_stats(season)
    if weekly.empty:
        return []
    rows = weekly[(weekly["player_id"] == player_id) & (weekly["week"] < week) &
                 (weekly["opponent_team"] == opp_abbr)]
    rows = rows.sort_values("week", ascending=False).head(max_games)
    return rows.to_dict("records")


def get_team_allowed_stats(team_abbr: str, before_date: str, n: Optional[int] = None) -> Dict[str, float]:
    """Average PassYds/RushYds/Receptions/RecYds ALLOWED by this team's defense — n=None for the
    whole season so far, n=int for just their last n games. Computed by grouping the league-wide
    weekly-stats table (already loaded once per Matchup Lab pageview, not re-fetched per call) by
    week, summing every opposing player's stat line for games against this team (equivalent to
    that game's TEAM total against them), then averaging across games. The recent/season split
    lets Matchup Lab show whether a defense has been trending looser or tighter lately than their
    own season norm — same signal WNBA/NBA/NCAAMB's Matchup Lab already surfaces, built on NFL's
    own real data shape rather than a basketball-style pace/possession normalization (NFL doesn't
    have an equivalent "possessions" concept the way basketball's per-100 adjustment needs)."""
    season = _infer_season(before_date)
    if season is None:
        return {}
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return {}
    weekly = load_season_weekly_stats(season)
    if weekly.empty:
        return {}
    rows = weekly[(weekly["opponent_team"] == team_abbr) & (weekly["week"] < week)]
    if rows.empty:
        return {}
    stat_cols = ["passing_yards", "rushing_yards", "receptions", "receiving_yards"]
    by_week = rows.groupby("week")[stat_cols].sum()
    if n is not None:
        by_week = by_week.sort_index(ascending=False).head(n)
    if by_week.empty:
        return {}
    avg = by_week.mean()
    return {col: float(avg[col]) for col in stat_cols}


def _get_team_stat_sum_allowed(team_abbr: str, before_date: str, stat_cols: List[str],
                               n: Optional[int] = None) -> float:
    """Shared helper: average of stat_cols SUMMED per game then averaged across games, allowed by
    this team's defense — the same grouped-by-game-then-averaged construction get_team_allowed_
    stats uses, generalized to an arbitrary set of columns so get_team_tds_allowed/get_team_
    passing_tds_allowed/get_team_rushing_tds_allowed don't each duplicate this logic separately.
    Private — not part of this module's public contract, just the shared implementation the three
    public *_allowed functions above call."""
    season = _infer_season(before_date)
    if season is None:
        return 0.0
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return 0.0
    weekly = load_season_weekly_stats(season)
    if weekly.empty:
        return 0.0
    rows = weekly[(weekly["opponent_team"] == team_abbr) & (weekly["week"] < week)].copy()
    if rows.empty:
        return 0.0
    # Same pandas gotcha fixed in load_season_weekly_stats's _touches computation: DataFrame.get()
    # returns the literal default (an int) when a column is entirely absent, not a Series of that
    # default, and .fillna() on an int crashes. Ensuring every needed column exists first.
    for col in stat_cols:
        if col not in rows.columns:
            rows[col] = 0
    rows["_sum"] = sum(rows[col].fillna(0) for col in stat_cols)
    by_week = rows.groupby("week")["_sum"].sum()
    if n is not None:
        by_week = by_week.sort_index(ascending=False).head(n)
    if by_week.empty:
        return 0.0
    return float(by_week.mean())


def get_team_tds_allowed(team_abbr: str, before_date: str, n: Optional[int] = None) -> float:
    """Average TOTAL touchdowns (rushing + receiving combined) ALLOWED by this team's defense per
    game — n=None for the whole season so far, n=int for just their last n games. Kept as its OWN
    function rather than folded into get_team_allowed_stats's return dict: touchdowns is a
    fundamentally different kind of stat from the four yardage markets there (a low, often
    zero-inflated count, not a continuous yardage total), and Matchup Lab's Touchdowns row needs a
    single number, not a dict of four unrelated stats a caller would have to reach into."""
    return _get_team_stat_sum_allowed(team_abbr, before_date, ["rushing_tds", "receiving_tds"], n)


def get_team_passing_tds_allowed(team_abbr: str, before_date: str, n: Optional[int] = None) -> float:
    """Average PASSING touchdowns ALLOWED by this team's PASS defense per game — the opponent
    context for QB Lab's/Matchup Lab's Passing TDs row, kept separate from get_team_tds_allowed
    (rushing + receiving) since a QB's passing TDs and a defense's pass-defense performance are a
    genuinely different signal than how many rushing/receiving TDs that same defense allows."""
    return _get_team_stat_sum_allowed(team_abbr, before_date, ["passing_tds"], n)


def get_team_rushing_tds_allowed(team_abbr: str, before_date: str, n: Optional[int] = None) -> float:
    """Average RUSHING touchdowns ALLOWED by this team's run defense per game — the opponent
    context for Matchup Lab's QB-specific Rushing TDs row. Kept separate from get_team_tds_
    allowed (which combines rushing + receiving) since a QB's rushing TDs specifically compares
    most honestly against rushing TDs allowed, not a number that's partly about receiving TDs
    allowed to totally different positions."""
    return _get_team_stat_sum_allowed(team_abbr, before_date, ["rushing_tds"], n)


def get_team_rest_info(team_abbr: str, before_date: str) -> Dict[str, Any]:
    """Rest context for a team heading into before_date: days since their last completed game,
    and whether they're on a short week (a real NFL concept, unlike basketball's back-to-back —
    no NFL team plays on consecutive days; a "short week" is a Thursday game after a Sunday one,
    ~4 days rest instead of the standard 7). Sourced directly from the schedule's own home_rest/
    away_rest fields (confirmed live during scoping — nflreadpy computes these already), not
    derived by scanning games the way every basketball engine in this platform has to."""
    empty = {"rest_days": None, "is_short_week": False, "last_game_date": None, "last_opp_name": None}
    season = _infer_season(before_date)
    if season is None:
        return empty
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return empty
    team_games = [g for g in schedule if g["week"] < week and
                 (g["home_team"] == team_abbr or g["away_team"] == team_abbr)]
    if not team_games:
        return empty
    last = max(team_games, key=lambda g: g["week"])
    is_home = last["home_team"] == team_abbr
    rest = last["home_rest"] if is_home else last["away_rest"]
    opp = last["away_team"] if is_home else last["home_team"]
    try:
        rest_val = int(rest) if rest is not None else None
    except (TypeError, ValueError):
        rest_val = None
    return {"rest_days": rest_val, "is_short_week": rest_val is not None and rest_val <= 4,
           "last_game_date": last.get("game_date"), "last_opp_name": opp}


# --------------------------------------------------------------------------- QB Lab support
def _get_league_average_allowed(before_date: str, stat_col: str) -> float:
    """Shared helper: league-wide average of stat_col allowed per team-game, SEASON-WIDE ONLY (no
    recent-N-games version, deliberately) — the baseline QB Lab's matchup-adjusted projections
    compare one opponent's own allowed rate against. A "recent league average" doesn't translate
    as cleanly as a single team's own recent-vs-season split does: different teams have played a
    different number of games by any given week, so "the league's last N games" is genuinely
    ambiguous in a way "this ONE team's last N games" isn't. Season-wide is also the more
    defensible choice for a matchup BASELINE specifically — a stable comparison point, not a
    moving target that would make the same opponent look tougher or easier depending only on when
    you happened to check, the same reasoning Pitching Lab's own matchup adjustment leans on a
    full-season opposing-lineup sample rather than that lineup's own last-10-games form. Private —
    get_league_average_pass_yards_allowed/get_league_average_rush_yards_allowed both call this
    rather than duplicating the same grouped-by-real-game construction separately."""
    season = _infer_season(before_date)
    if season is None:
        return 0.0
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return 0.0
    weekly = load_season_weekly_stats(season)
    if weekly.empty:
        return 0.0
    rows = weekly[weekly["week"] < week]
    if rows.empty:
        return 0.0
    # Group by (opponent_team, week) = one row per real game, from the DEFENSE's perspective —
    # same "sum per game, then average across games" construction as get_team_allowed_stats,
    # just not restricted to one team first.
    by_game = rows.groupby(["opponent_team", "week"])[stat_col].sum()
    if by_game.empty:
        return 0.0
    return float(by_game.mean())


def get_league_average_pass_yards_allowed(before_date: str) -> float:
    """League-wide average pass yards allowed per team-game — see _get_league_average_allowed's
    own docstring for the full reasoning (season-wide only, not a recent-N-games version)."""
    return _get_league_average_allowed(before_date, "passing_yards")


def get_league_average_rush_yards_allowed(before_date: str) -> float:
    """League-wide average rush yards allowed per team-game — the baseline QB Lab's matchup-
    adjusted Rush Yards projection compares one opponent's own allowed rate against, same role
    get_league_average_pass_yards_allowed plays for the Pass Yards projection."""
    return _get_league_average_allowed(before_date, "rushing_yards")


# ============================================================================ Game Lab
# BUILT DIRECTLY ON REQUEST: game-level modeling for NFL Game Lab (moneyline/spread/total).
# Deliberately mirrors ncaaf_engine.py's own get_team_points_allowed and
# get_league_average_scoring -- same logic, NFL's own confirmed field names (home_score/
# away_score, from get_schedule's own confirmed output at line ~150) instead of NCAAF's
# home_points/away_points.

def get_team_points_allowed(team_abbr: str, before_date: str,
                            n: Optional[int] = None) -> Optional[Dict[str, float]]:
    """This team's own points ALLOWED per game -- defensive counterpart to get_team_recent_scoring,
    built the same way (schedule home_score/away_score, zero new network calls). n=None -> whole
    season; n=int -> last n games only. Returns None when no completed games exist yet."""
    season = _infer_season(before_date)
    if season is None:
        return None
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return None
    played = sorted([g for g in schedule if g["week"] < week
                    and (g.get("home_team") == team_abbr or g.get("away_team") == team_abbr)],
                   key=lambda g: g["week"])
    allowed: List[float] = []
    for g in played:
        is_home = g.get("home_team") == team_abbr
        opp_pts = g.get("away_score") if is_home else g.get("home_score")
        if opp_pts is not None:
            allowed.append(float(opp_pts))
    if not allowed:
        return None
    window = allowed[-n:] if n is not None else allowed
    return {"recent_avg": sum(window) / len(window), "season_avg": sum(allowed) / len(allowed),
           "recent_games": len(window), "season_games": len(allowed)}


def get_league_average_scoring(before_date: str) -> Optional[float]:
    """League-wide average points scored per team-game -- the odds-ratio normalization baseline
    NFL Game Lab's score projection needs. Computed from the full cached schedule, zero new calls.
    Returns None before any games have been completed."""
    season = _infer_season(before_date)
    if season is None:
        return None
    schedule = get_schedule(season)
    week = _resolve_week(schedule, before_date)
    if week is None:
        return None
    completed = [g for g in schedule if g.get("week", 999) < week]
    scores: List[float] = []
    for g in completed:
        for field in ("home_score", "away_score"):
            v = g.get(field)
            if v is not None:
                scores.append(float(v))
    return sum(scores) / len(scores) if scores else None


# Nov 4: a built slate is saved and reused (slate_store.py) -- a restart no longer rebuilds it from hundreds of requests.
import slate_store as _SS  # noqa: E402
build_slate = _SS.persisted("NFL")(build_slate)
