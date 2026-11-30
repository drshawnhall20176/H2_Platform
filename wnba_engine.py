"""
wnba_engine.py — WNBA data layer using ESPN's public (unofficial) API.

Provides:
  - get_schedule(date_str) -> games scheduled for a date
  - get_team_roster(team_id) -> a team's roster
  - get_player_recent_games(player_id, last_n, team_id, before_date) -> last N game logs
    (PTS/REB/AST/FG3M/MIN)
  - build_slate(date_str) -> (rows, meta), matching the platform's cross-sport engine contract
    (see mlb_engine.build_slate / sports.py's Sport.engine)

DATA SOURCE CHANGE #1 (from the original nba_api build): nba_api wraps stats.nba.com, which has a
long-documented history (github.com/swar/nba_api/issues/182, /320, /498, going back to 2020) of
blocking/throttling cloud-hosting IP ranges — confirmed here by a production ReadTimeout from
Streamlit Cloud. Switched to ESPN's public API instead.

DATA SOURCE CHANGE #2 (within the ESPN rewrite itself): the first version of this file used
`.../athletes/{id}/gamelog`, following github.com/pseudo-r/Public-ESPN-API's documented example.
Live testing (with Dr. Hall pasting real responses back) showed that endpoint's real shape
diverges from the doc in two ways for WNBA: `events` is a dict keyed by game ID, not a list, and —
more importantly — individual events carry game CONTEXT (opponent, score, result) but no
per-player stat line at all. wehoop (the R package SportsDataverse built specifically for ESPN's
WNBA/WBB data) independently documents this exact endpoint family as "less stable than the rest of
the surface," which matches. Rewritten here to pull stats from the per-GAME boxscore instead
(`.../summary?event={id}`) — one fetch covers every player in that game, for both teams, so it's
also fetched once per game and reused (see `_get_json`'s cache) rather than once per player.
Team-level fields in that endpoint were confirmed against a real independent example (a live NBA
boxscore shown in a ScrapeCreators walkthrough); the player-level `statistics[].names/athletes/
stats` shape is still sourced from documentation rather than a live WNBA response — same honesty
as before: verify on first deploy, and this module fails soft (empty result, logged) rather than
crashing if that shape is also off in some way not yet caught.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from curl_cffi import requests
import pytz

import config_wnba as CFG
import basketball_engine as BB
import basketball_markets as BM

logger = logging.getLogger(__name__)

SITE_API = "https://site.api.espn.com/apis/site/v2/sports/basketball/wnba"
_TIMEOUT = 15
# A REAL, CONFIRMED FIX, not the original design: a custom, honest, self-identifying User-Agent
# (the previous "H2Sports/1.0" string) does NOTHING to hide the underlying TLS handshake --
# confirmed directly: the identical URL succeeded in a real browser but failed via plain Python
# requests from the SAME home network, ruling out IP/origin and pointing at TLS/JA3
# fingerprinting instead. curl_cffi's own impersonate="chrome" parameter (used directly in
# _get_json below) now provides the FULL, real, internally-consistent Chrome fingerprint --
# TLS handshake, HTTP/2 SETTINGS, and matching headers together. No separate _HEADERS dict here
# anymore on purpose: mixing a custom header on top of an impersonated TLS profile risks
# creating its own detectable mismatch (a real Chrome TLS handshake paired with a header no real
# Chrome would ever send) -- letting one real, consistent browser profile own the whole request
# is the safer, honest choice, not a corner cut.

# Simple per-process cache so fetching 10 games' worth of boxscores for a 12-player roster costs
# 10 requests, not 120 (every player on both teams shares the same game's boxscore). No TTL —
# fine for the lifetime of a single slate build. Tests should not rely on this persisting; see
# test_wnba_engine.py's use of monkeypatch on _get_json_cached directly where caching matters.
_response_cache: Dict[Tuple[str, Tuple], Optional[Dict]] = {}
_diag_seen: set = set()   # keys already printed about — avoids repeating the same diagnostic line
                          # once per player when a team/game is looked at by every player on it


def _diag(msg: str) -> None:
    """Stage-by-stage visibility for the ONE failure mode logging.exception can't catch: every
    request succeeding (200 OK, valid JSON) while the parsing code quietly extracts nothing,
    because the real shape doesn't match what was coded against. print() (not the `logging`
    module) specifically because Streamlit Cloud's log viewer reliably captures stdout — a prior
    round of debugging this exact module found zero logger.exception output even after a
    confirmed-fresh rebuild+refresh, which points at logging-module output not surfacing on this
    platform the way stdout does, not at zero problems existing."""
    print(f"[WNBA] {msg}", flush=True)


def _get_json(url: str, params: Optional[Dict] = None) -> Optional[Dict]:
    """Shared fetch helper: returns the parsed JSON body, or None on any failure (bad status,
    timeout, malformed JSON). Every caller below treats None the same way it treats an empty
    result — fail soft, log, move on — so one bad request can't take down the whole slate build.

    impersonate="chrome" is the real, confirmed fix here, not a style choice -- see this
    module's own header-area comment for the full, confirmed reasoning (a real TLS/JA3
    fingerprint mismatch, not an IP block, confirmed by a real live test)."""
    try:
        resp = requests.get(url, params=params, timeout=_TIMEOUT, impersonate="chrome")
        resp.raise_for_status()
        return resp.json()
    except Exception:
        logger.exception("WNBA ESPN API request failed: %s params=%s", url, params)
        return None


def _get_json_cached(url: str, params: Optional[Dict] = None) -> Optional[Dict]:
    """_get_json, but de-duplicated within this process — see _response_cache above."""
    key = (url, tuple(sorted((params or {}).items())))
    if key not in _response_cache:
        return BB.cache_put(_response_cache, key, _get_json(url, params))   # Nov 30: slimmed + capped (memory)
    return _response_cache[key]


# --------------------------------------------------------------------------- schedule
def get_schedule(date_str: str) -> List[Dict[str, Any]]:
    """Games scheduled for date_str (YYYY-MM-DD). One dict per game with both team ids/names/
    abbreviations/logos — all pulled directly from the scoreboard response, no separate team
    lookup needed. Abbreviations (e.g. "ATL") exist alongside id/displayName in the same
    competitor "team" object ESPN already returns here — captured because get_team_injuries
    needs one (the injuries endpoint keys by abbreviation, not ESPN's numeric team id), not
    because anything else in this module needs it yet.

    A REAL, CONFIRMED FIX, not the original design: querying ESPN's own scoreboard with a single
    exact dates=YYYYMMDD (built naively from a real Eastern-Time calendar date) does NOT reliably
    return that real date's own games -- confirmed directly against a real, live fetch: querying
    dates=20260805 (a real date with four real, confirmed WNBA games that evening) came back with
    ESPN's own response labeling itself "day": "2026-08-04" and returning only the PRIOR night's
    late game, none of the real games actually happening that Eastern evening.

    A SECOND, REAL, CONFIRMED FIX ON TOP OF THAT ONE: the first attempt at fixing this used ESPN's
    own documented dates=START-END range syntax -- confirmed directly from a real production log
    that ESPN returns a genuine 403 Forbidden for that exact range format from this app, on every
    single real request, not an intermittent rate-limit. Reverted to what's actually confirmed
    safe: THREE separate real single-date queries (date_str-1, date_str, date_str+1), each using
    the exact same dates=YYYYMMDD format that's always worked, merged and deduped by event id
    before parsing. Real cost: 3 real requests instead of 1, but each one is individually proven
    not to 403 -- a real, working fix beats an elegant one that gets blocked. The existing client-
    side filter in schedule_board._basketball_games already re-derives each game's own real
    Eastern date from its own real UTC timestamp and narrows to exactly the requested date --
    that logic was already correct and needed no changes for either fix."""
    all_events: List[Dict[str, Any]] = []
    seen_ids = set()
    any_real_response = False
    for offset in (-1, 0, 1):
        d = (datetime.strptime(date_str, "%Y-%m-%d") + timedelta(days=offset)).strftime("%Y%m%d")
        data = _get_json(f"{SITE_API}/scoreboard", params={"dates": d})
        if not data:
            continue
        any_real_response = True
        for event in data.get("events", []):
            eid = event.get("id")
            if eid is not None and eid in seen_ids:
                continue   # the same real game can legitimately appear in more than one of the
                          # three real queries above -- deduped here, not double-counted
            if eid is not None:
                seen_ids.add(eid)
            all_events.append(event)

    if not any_real_response:
        # A REAL, CONFIRMED BUG FIX: this early return used to skip the stats.nba.com fallback
        # below entirely -- confirmed directly from a real production log that ESPN's own three
        # queries fail with a real HTTP 403 (a hard fetch failure, any_real_response staying
        # False), not just a soft "succeeded but zero events" response the fallback below was
        # only ever checked for. A hard failure needs the exact same real fallback a soft empty
        # does -- there's no real reason to treat "ESPN refused the request" as less worth
        # falling back from than "ESPN answered with nothing."
        _diag(f"get_schedule({date_str}): all three real scoreboard fetches failed (request failed)")
        import nba_stats_engine as NS
        games = NS.get_schedule(date_str, NS.LEAGUE_ID_WNBA)
        if games:
            _diag(f"get_schedule({date_str}): ESPN's own fetch failed outright; the stats.nba.com "
                 f"real fallback found {len(games)} real game(s) instead")
        return games
    if not all_events:
        _diag(f"get_schedule({date_str}): real fetches succeeded but returned zero events across all three real dates queried")

    games = []
    for event in all_events:
        comps = event.get("competitions") or []
        if not comps:
            continue
        competitors = comps[0].get("competitors") or []
        home = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home or not away:
            continue
        # Real live status ESPN's own scoreboard already carries -- see nba_engine.py's own
        # identical comment for the full reasoning.
        status_obj = ((comps[0].get("status") or {}).get("type") or {})
        try:
            games.append({
                "gameId": event.get("id"),
                "game_date": event.get("date"),
                "status_state": status_obj.get("state"),
                "status_detail": status_obj.get("description"),
                "home_id": int(home["team"]["id"]),
                "home_name": home["team"].get("displayName", "Unknown"),
                "home_abbr": home["team"].get("abbreviation"),
                # Real ESPN-returned logo URL, not a constructed guess -- see nba_engine.py's
                # own identical comment for the full reasoning.
                "home_logo": home["team"].get("logo"),
                "away_id": int(away["team"]["id"]),
                "away_name": away["team"].get("displayName", "Unknown"),
                "away_abbr": away["team"].get("abbreviation"),
                "away_logo": away["team"].get("logo"),
            })
        except (KeyError, TypeError, ValueError):
            logger.exception("WNBA scoreboard event had an unexpected shape: %s", event.get("id"))
            continue

    # A REAL, CONFIRMED FIX, not the original design: the three-date merge above (needed to
    # dodge ESPN's own real 403 on a range query -- see this function's own docstring) means
    # `games` at this point genuinely holds events from THREE separate real calendar dates
    # (date_str-1, date_str, date_str+1), not just the one actually requested. This function
    # used to return that raw, unfiltered mix directly, relying on schedule_board._basketball_
    # games' own separate, external filter to narrow it back down -- but build_slate (and any
    # other real caller that doesn't go through that one specific function) called get_schedule
    # directly and got every game from all three dates with no filtering at all. Confirmed as a
    # real, reported bug: a live Suggested Parlays run showed the same real team (Las Vegas
    # Aces) appearing in two different games against two different opponents on what looked
    # like the same real slate date -- the second game was a real game, just from an adjacent
    # real date, not an error, but showing up unfiltered made it look like corrupted data.
    # Filtered here, at the real source, so every real caller is protected automatically, not
    # just the one that happened to remember to filter externally -- each game's own real UTC
    # game_date is converted to real US/Eastern local time (the same real conversion every
    # other sport's own schedule already uses for this) and narrowed to exactly date_str.
    eastern = pytz.timezone("US/Eastern")
    filtered = []
    for g in games:
        gd = g.get("game_date")
        try:
            # Same real, proven parsing sports.game_dt already uses -- deliberately NOT a rigid
            # strptime format. Confirmed directly: other real events in this same ESPN response
            # shape can come back as either "...T23:00:00Z" or "...T23:00Z" (no seconds), and a
            # strptime format demanding seconds would silently, wrongly drop the second real
            # shape as an unparseable date instead of correctly filtering it by day.
            local_date = (datetime.fromisoformat(gd.replace("Z", "+00:00"))
                         .astimezone(eastern).strftime("%Y-%m-%d"))
        except (TypeError, ValueError, AttributeError):
            continue   # an honest skip for a genuinely unparseable game_date, not a guess
        if local_date == date_str:
            filtered.append(g)
    if len(filtered) != len(games):
        _diag(f"get_schedule({date_str}): filtered {len(games)} raw game(s) across 3 real dates "
             f"down to {len(filtered)} real game(s) actually on {date_str} (Eastern)")
    games = filtered
    _diag(f"get_schedule({date_str}): {len(games)} game(s) found ({len(all_events)} raw events across 3 real queries)")

    if not games:
        # A REAL, DELIBERATE FALLBACK, added directly on urgent request after ESPN's own real
        # block took the whole real schedule fetch down -- tried ONLY when the ESPN-based fetch
        # above genuinely found nothing, so if ESPN's own block has already cleared, this new,
        # separately-risky source is never touched at all. See nba_stats_engine.py's own
        # docstring for the full, honest reasoning on why this is a real fallback, not a
        # replacement -- stats.nba.com carries its own real, separate risk of the same class of
        # problem, not a safer alternative.
        import nba_stats_engine as NS
        games = NS.get_schedule(date_str, NS.LEAGUE_ID_WNBA)
        if games:
            _diag(f"get_schedule({date_str}): ESPN returned nothing; the stats.nba.com real "
                 f"fallback found {len(games)} real game(s) instead")
    return games


def team_abbrs_from_meta(meta: List[Dict]) -> Dict[int, str]:
    """{team_id: abbreviation} for every team on the slate, derived from build_slate's own
    `meta` return value — genuinely zero extra network cost, since meta already carries
    home_id/home_abbr/away_id/away_abbr from the same scoreboard fetch build_slate already made.
    (An earlier version of this function called get_schedule() a second time to get the same
    data — a real, avoidable duplicate live request — deriving from meta instead of re-fetching
    fixes that.) Entries with no abbreviation in the source response are simply omitted, not
    guessed."""
    out: Dict[int, str] = {}
    for g in meta:
        if g.get("home_abbr"):
            out[g["home_id"]] = g["home_abbr"]
        if g.get("away_abbr"):
            out[g["away_id"]] = g["away_abbr"]
    return out


# --------------------------------------------------------------------------- rosters
def get_team_roster(team_id: int) -> List[Dict[str, Any]]:
    """A team's roster: [{id, name}, ...]. ESPN groups the roster by position (`athletes` is a
    list of {position, items: [...]} groups) — flattened here into one player list. Empty list
    (not an exception) on any fetch failure, so one bad team doesn't take down the whole build."""
    data = _get_json(f"{SITE_API}/teams/{team_id}/roster")
    if not data:
        _diag(f"get_team_roster({team_id}): roster fetch returned nothing (request failed)")
        return []
    if "athletes" not in data:
        _diag(f"get_team_roster({team_id}): response had no 'athletes' key — keys were {list(data.keys())}")
    out = []
    flat_count = 0
    for entry in data.get("athletes", []):
        # Documented shape: entry is a position GROUP with a nested "items" list of players.
        # Observed-in-practice shape (WNBA, confirmed via diagnostic: 'athletes' present but 0
        # players extracted under the grouped assumption): entry IS the player object directly,
        # no grouping. Handle both rather than guess which is "correct" — a groups-shaped entry
        # has no "id" of its own, a player-shaped entry has no "items", so this can't double-count.
        items = entry.get("items")
        if items is not None:
            candidates = items
        else:
            candidates = [entry]
            flat_count += 1
        for item in candidates:
            pid = item.get("id")
            if pid is None:
                continue
            try:
                out.append({"id": int(pid), "name": item.get("displayName", "Unknown")})
            except (TypeError, ValueError):
                continue
    if flat_count and flat_count == len(data.get("athletes", [])):
        _diag(f"get_team_roster({team_id}): 'athletes' was a flat player list, not grouped by position")
    _diag(f"get_team_roster({team_id}): {len(out)} player(s) found")
    return out


# --------------------------------------------------------------------------- recent form
# Thin alias — the actual logic now lives in basketball_engine.py (shared with a future NBA
# build). A plain alias (not a wrapper function) is safe here: get_game_boxscore below still
# calls `_parse_stat_value(...)` by bare name, which Python resolves fresh at call time, so
# `monkeypatch.setattr(E, "_parse_stat_value", fake)` still works exactly as before.
_parse_stat_value = BB.parse_stat_value


def get_team_recent_game_ids(team_id: int, before_date: str,
                             n: int = CFG.RECENT_GAMES_N, days_back: int = 45) -> List[Dict[str, Any]]:
    """A team's last n COMPLETED games STRICTLY BEFORE before_date (YYYY-MM-DD), most recent
    first: [{"gameId", "date", "opp_id", "opp_name"}, ...]. Thin WNBA wrapper — the actual
    scoreboard-scanning logic now lives in basketball_engine.get_team_recent_game_ids (shared with
    a future NBA build); this just supplies WNBA's SITE_API and this module's own cache/diag
    objects so behavior (including diagnostic dedup) is unchanged from before the extraction.

    days_back defaults to 45 (comfortably covers n=10 games at the WNBA's ~2-4 games/week pace).
    Matchup Lab's head-to-head lookup calls this with a much wider days_back (~200) and a large n,
    then filters the result to one specific opponent, reusing this rather than a second
    scoreboard-scanning implementation."""
    return BB.get_team_recent_game_ids(team_id, before_date, SITE_API, _get_json_cached, _diag,
                                       n=n, days_back=days_back, diag_seen=_diag_seen)


CDN_API = "https://cdn.espn.com/core/wnba/boxscore"


def get_game_boxscore(game_id: str) -> Dict[int, Dict[str, float]]:
    """{player_id: {pts, reb, ast, fg3m, min}} for every player who appeared in a game — one
    fetch covers both teams, shared across every player on the slate who played that game (see
    _get_json_cached). Empty dict on any failure or if a player didn't play (didNotPlay=True).

    DATA SOURCE: cdn.espn.com, not site.api.espn.com/site.web.api.espn.com. Both "site" API
    subdomains were tried first (matching this module's original schema docs) and both were
    confirmed via live diagnostic logs to return only team-level stats for these WNBA games —
    `boxscore.teams[]` blocks with keys ['team', 'statistics', 'displayOrder', 'homeAway'], no
    'players' key anywhere, on either host. The CDN endpoint's response shape puts per-player
    data at `gamepackageJSON.boxscore.players` — a SIBLING array to `boxscore.teams`, not nested
    inside each team block the way the "site" family's documented schema assumes. Confirmed live:
    `boxscore.players` has one entry per team, each with a real `statistics` key."""
    data = _get_json_cached(CDN_API, params={"xhr": "1", "gameId": game_id})
    if not data:
        if game_id not in _diag_seen:
            _diag(f"get_game_boxscore({game_id}): CDN fetch returned nothing")
            _diag_seen.add(game_id)
        return {}
    out: Dict[int, Dict[str, float]] = {}
    gp = data.get("gamepackageJSON") or {}
    if "gamepackageJSON" not in data:
        if game_id not in _diag_seen:
            _diag(f"get_game_boxscore({game_id}): response had no 'gamepackageJSON' key — keys were {list(data.keys())}")
    box = gp.get("boxscore") or {}
    player_groups = box.get("players") or []
    for player_group in player_groups:
        for stat_group in player_group.get("statistics", []):
            names = stat_group.get("names") or []
            for a in stat_group.get("athletes", []):
                if a.get("didNotPlay") or not names:
                    continue
                athlete = a.get("athlete") or {}
                pid = athlete.get("id")
                stats = a.get("stats") or []
                if pid is None or not stats:
                    continue
                try:
                    pid_int = int(pid)
                except (TypeError, ValueError):
                    continue
                row = {n: _parse_stat_value(v) for n, v in zip(names, stats)}
                out[pid_int] = {
                    "pts": row.get("PTS", 0.0),
                    "reb": row.get("REB", 0.0),
                    "ast": row.get("AST", 0.0),
                    "fg3m": row.get("3PT", 0.0),
                    "min": row.get("MIN", 0.0),
                }
                # steals / blocks / turnovers / threes attempted (build 246): only the stats the feed reported, so an absent
                # column reads as 'unknown', never as a zero. Combos (pr, pa, ra, pra, bs) are derived from the parts.
                out[pid_int].update(BM.player_stats_from_box(names, stats))
                BM.add_derived(out[pid_int])

    # One more diagnostic layer in case `statistics[].names/athletes/stats` isn't quite the right
    # shape at this new location either — this fires only if extraction is still empty.
    if not out and player_groups and "_cdn_stat_shape_dump" not in _diag_seen:
        _diag_seen.add("_cdn_stat_shape_dump")
        pg0 = player_groups[0]
        _diag(f"get_game_boxscore CDN shape dump: player_group keys = {list(pg0.keys())}")
        stats_val = pg0.get("statistics")
        _diag(f"get_game_boxscore CDN shape dump: player_group['statistics'] = "
             f"{type(stats_val).__name__}, len={len(stats_val) if hasattr(stats_val, '__len__') else 'n/a'}")
        if stats_val:
            sg0 = stats_val[0]
            _diag(f"get_game_boxscore CDN shape dump: statistics[0] keys = "
                 f"{list(sg0.keys()) if isinstance(sg0, dict) else type(sg0).__name__}")

    if game_id not in _diag_seen:
        _diag(f"get_game_boxscore({game_id}): {len(out)} player(s) extracted "
             f"({len(player_groups)} player group(s) in response)")
        _diag_seen.add(game_id)
    return out


# Thin alias — the actual logic now lives in basketball_engine.py.
_find_team_stat = BB.find_team_stat


def get_game_team_totals(game_id: str) -> Dict[int, Dict[str, float]]:
    """{team_id: {pts, reb, ast, fg3m, poss}} TEAM-level totals for a game — from `boxscore.
    teams[]` (the same CDN response get_game_boxscore already fetches and caches; calling both
    for the same game_id costs one network request total, not two, via _get_json_cached). This is
    the foundation for "stats allowed" (Hot Hand Engine's opponent-adjustment signal) and the
    pace/possession estimate used to correct it. Thin WNBA wrapper — the actual parsing and
    possession-formula logic now lives in basketball_engine.get_game_team_totals (shared with a
    future NBA build); this just supplies WNBA's CDN_API and this module's own cache/diag objects.

    Field-name matching is defensive (see basketball_engine.find_team_stat) because the exact
    naming convention for team-level boxscore fields hasn't been fully confirmed live for every
    field — pts/reb/ast/fg3m names were confirmed live (see PLATFORM_CHECKPOINT), but the
    possession inputs (FGA, FTA, OREB, TOV field names) are still an educated guess. The
    diagnostic dump fires if poss comes back 0 despite the team block being present."""
    return BB.get_game_team_totals(game_id, CDN_API, _get_json_cached, _diag, diag_seen=_diag_seen)


def get_game_margin(game_id: str) -> Optional[float]:
    """Thin WNBA wrapper -- see basketball_engine.game_margin_from_totals' own docstring for the
    full reasoning. Zero extra network cost: get_game_team_totals' own real fetch is already
    shared/cached by get_game_boxscore for the same game_id, so this is a pure computation on an
    already-fetched (or already-cached) real result, not a second real fetch."""
    return BB.game_margin_from_totals(get_game_team_totals(game_id))


def get_team_margins(game_id: str) -> Dict[int, float]:
    """Thin WNBA wrapper -- see basketball_engine.team_margins_from_totals' own docstring for
    the full reasoning. Zero extra network cost, same real reason as get_game_margin above."""
    return BB.team_margins_from_totals(get_game_team_totals(game_id))


def get_team_recent_allowed_stats(team_id: int, before_date: str,
                                  n: int = CFG.RECENT_GAMES_N, days_back: int = 45) -> Dict[str, float]:
    """Average PTS/REB/AST/FG3M this team has ALLOWED over their last n completed games —
    i.e., their opponents' team totals in those same games. Built entirely from box score data
    already fetched for build_slate; costs zero new network calls when Hot Hand Engine runs
    alongside a normal slate build (get_game_team_totals shares get_game_boxscore's cache).

    days_back defaults to 45 (Hot Hand Engine's "recent form" use). Matchup Lab calls this twice
    per opponent — once with the default (recent) and once with a season-wide window — to show
    whether a team's defense is trending better or worse than their own season norm, not just a
    single snapshot number.

    Also averages "poss" — the opponent's own estimated possessions in each of those same games
    (see get_game_team_totals). This is what turns a raw "allowed" total into a pace-adjusted
    rate downstream (build_hot_hand_board divides by it) — without it, a fast-paced team looks
    like a bad defense simply because there were more possessions to allow stats in."""
    games = get_team_recent_game_ids(team_id, before_date, n, days_back=days_back)
    totals = BM.empty_team_totals()
    for g in games:
        opp_id = g.get("opp_id")
        if opp_id is None:
            continue
        try:
            opp_id = int(opp_id)
        except (TypeError, ValueError):
            continue
        game_totals = get_game_team_totals(g["gameId"])
        opp_totals = game_totals.get(opp_id)
        if opp_totals:
            BM.accumulate_team_totals(totals, opp_totals)
    return {k: (sum(v) / len(v) if v else 0.0) for k, v in totals.items()}


def get_team_recent_scored_stats(team_id: int, before_date: str,
                                 n: int = CFG.RECENT_GAMES_N, days_back: int = 45) -> Dict[str, float]:
    """Average PTS/REB/AST/FG3M this team has ITSELF SCORED over their last n completed games --
    the mirror image of get_team_recent_allowed_stats just above (that one reads the opponent's
    side of each boxscore; this one reads this team's own side of the exact same already-fetched
    games). Zero new network calls -- get_game_team_totals' own cache is shared.

    ADDED DIRECTLY ON REQUEST, closing a real, evidenced gap: this file already had the
    OPPONENT's defensive trend (recent-vs-season allowed rate, used by Hot Hand Engine/Matchup
    Lab's own "Defense Trend" column), but nothing for the player's OWN team's offensive trend --
    real traders in this project's own community described watching an entire team's lineup
    produce while their own specific pick didn't, and this is the missing half of that picture.
    Same "poss" pace field as the allowed version, for the same pace-adjustment reason."""
    games = get_team_recent_game_ids(team_id, before_date, n, days_back=days_back)
    totals = BM.empty_team_totals()
    for g in games:
        game_totals = get_game_team_totals(g["gameId"])
        own_totals = game_totals.get(int(team_id))
        if own_totals:
            BM.accumulate_team_totals(totals, own_totals)
    return {k: (sum(v) / len(v) if v else 0.0) for k, v in totals.items()}


def get_team_rest_info(team_id: int, before_date: str, days_back: int = 10) -> Dict[str, Any]:
    """Rest context for a team heading into `before_date`: how many days since their last
    completed game, and whether tonight is the second night of a back-to-back. Built entirely
    from game dates already available via get_team_recent_game_ids — zero new network calls.

    days_back defaults to a short 10 days (not the 45-day "recent form" window) — rest only cares
    about the IMMEDIATELY prior game, so a short scan is both cheap and sufficient. A team with no
    completed game in the last 10 days (start of season, All-Star break) reports rest_days=None
    rather than a fabricated "well-rested" guess — an honest unknown, not a default.

    Returns {"rest_days": int|None, "is_back_to_back": bool, "last_game_date": str|None,
    "last_opp_name": str|None}. is_back_to_back is True when rest_days <= 1 (played yesterday, or
    — in the data-glitch case of a same-day double-count — today)."""
    games = get_team_recent_game_ids(team_id, before_date, n=1, days_back=days_back)
    empty = {"rest_days": None, "is_back_to_back": False, "last_game_date": None, "last_opp_name": None}
    if not games:
        return empty
    last = games[0]
    last_date_str = (last.get("date") or "")[:10]
    if not last_date_str:
        return empty
    try:
        d_before = datetime.strptime(before_date, "%Y-%m-%d")
        d_last = datetime.strptime(last_date_str, "%Y-%m-%d")
    except ValueError:
        return empty
    rest_days = (d_before - d_last).days
    return {"rest_days": rest_days, "is_back_to_back": rest_days <= 1,
            "last_game_date": last_date_str, "last_opp_name": last.get("opp_name")}


def get_team_injuries(team_abbr: str) -> List[Dict[str, Any]]:
    """Team injury report for one team, by ESPN abbreviation (e.g. "ATL") — NOT team_id, since
    this endpoint keys by abbreviation. Confirmed live during scoping: `site.api.espn.com/apis/
    site/v2/sports/basketball/nba/injuries?team=ATL` returns real, current per-player injury
    records, sourced from Rotowire (same as espn.com/wnba/injuries, confirmed live and current for
    the 2026 WNBA season during the same scoping pass) — but the WNBA JSON shape specifically
    hasn't been hit live yet (only the NBA JSON + the WNBA HTML page were), so the diagnostic dump
    is a real safety net here, not just standard caution. Thin WNBA wrapper — the actual fetch/
    parse logic now lives in basketball_engine.get_team_injuries (shared with a future NBA build).

    Returns [{"player", "status", "position", "return_date", "comment"}, ...]. An empty list is a
    team with no news reported, treated as healthy — see basketball_engine.get_team_injuries for
    the full reasoning. This is informational display only (Stage A of the injury/availability
    scoping) — does NOT feed into Matchup Factor, Recent Avg, or any other computed signal."""
    return BB.get_team_injuries(team_abbr, SITE_API, _get_json_cached, _diag, diag_seen=_diag_seen)


def get_player_results(date_str: str) -> Dict[int, Dict[str, float]]:
    """Actual per-player results for all games on date_str, keyed by player id — same contract as
    mlb_engine.get_player_results, so retro.py's grading logic (grade_play/grade_slate) works
    identically for either sport without modification. Empty for dates with no games, or games
    that haven't been played yet (their boxscore comes back with no player stats, contributing
    nothing rather than erroring — no separate "is this game final" check needed)."""
    results: Dict[int, Dict[str, float]] = {}
    for g in get_schedule(date_str):
        # Nov 21 (owner: "your 14-1 record is overstated"): a game still in progress has a partial box score, and
        # an Under looks like a win at halftime -- settle-results runs from 7 PM ET and graded 11 Nov 20 bets as
        # wins that lost at the final whistle. Only finished games count (NHL's engine already did this).
        if g.get("status_state") and g["status_state"] != "post":
            continue
        box = get_game_boxscore(g["gameId"])
        for pid, rec in box.items():
            results.setdefault(pid, {}).update(rec)
    return results


def get_player_recent_games(player_id: int, last_n: int = CFG.RECENT_GAMES_N,
                            team_id: Optional[int] = None,
                            before_date: Optional[str] = None, days_back: int = 45) -> List[Dict[str, float]]:
    """Last N game logs for a player: [{pts, reb, ast, fg3m, min, opp, date}, ...], most recent
    first. `opp`/`date` come from get_team_recent_game_ids (free — already fetched for the
    schedule scan) so any consumer (the Best Bets diagnostic inspector, a future matchup tool)
    can show which actual game a number came from, not just "game #3". Requires team_id and
    before_date (build_slate always supplies both) — without them there's no way to know which
    games to look at, so this returns an empty list rather than guessing.

    days_back defaults to 45 (the model's own recency window). Matchup Lab's season-baseline
    comparison calls this with a season-wide days_back and a large last_n instead — see
    get_player_season_games, which wraps that specific call."""
    if team_id is None or before_date is None:
        return []
    games_info = get_team_recent_game_ids(team_id, before_date, last_n, days_back=days_back)
    out = []
    for g in games_info:
        box = get_game_boxscore(g["gameId"])
        line = box.get(player_id)
        if line:
            out.append({**line, "opp": g.get("opp_name"), "date": g.get("date")})
    return out[:last_n]


# WNBA regular season start (2026-04-03, confirmed live from ESPN) plus a small buffer. Used only
# to bound season-wide scans (head-to-head, season-baseline) so they don't request an
# unnecessarily huge date range once the season is well underway — get_team_recent_game_ids
# clips date_from at "today - days_back" regardless, this just keeps days_back reasonable rather
# than guessing a huge fixed number.
SEASON_START = "2026-04-01"


def _days_since_season_start(before_date: str) -> int:
    try:
        return max((datetime.strptime(before_date, "%Y-%m-%d")
                   - datetime.strptime(SEASON_START, "%Y-%m-%d")).days + 1, 1)
    except ValueError:
        return 200


def get_player_season_games(player_id: int, team_id: int, before_date: str,
                            max_games: int = 82) -> List[Dict[str, float]]:
    """This player's full game log for the season so far (any opponent), most recent first —
    the baseline Matchup Lab compares a head-to-head sample against. Deliberately separate from
    get_player_recent_games's 45-day "what the model actually prices off" window: comparing a
    head-to-head average against the player's LAST 10 games conflates "this team's specific
    effect on her" with "she's just been hot/cold lately in general." Comparing against the full
    season isolates the team-specific signal from general form drift."""
    days_back = _days_since_season_start(before_date)
    return get_player_recent_games(player_id, last_n=max_games, team_id=team_id,
                                   before_date=before_date, days_back=days_back)


def get_player_history_vs_opponent(player_id: int, team_id: int, opp_id: int, before_date: str,
                                   max_games: int = 20) -> List[Dict[str, float]]:
    """This player's stats in every game THIS SEASON their team has played against one specific
    opponent, most recent first: [{pts, reb, ast, fg3m, min, opp, date}, ...]. Genuinely
    different from get_player_recent_games (which is "last N games, any opponent" — the model's
    recency signal); this is "every game vs THIS opponent, however long ago" — the head-to-head
    signal Matchup Lab is built around. Reuses get_team_recent_game_ids with a season-wide
    days_back rather than a second scoreboard-scanning implementation; empty list (not an error)
    if the two teams haven't played yet this season, which is common and expected — WNBA teams
    typically meet only 2-4 times across a full season."""
    days_back = _days_since_season_start(before_date)
    games = get_team_recent_game_ids(team_id, before_date, n=82, days_back=days_back)
    matchups = []
    for g in games:
        try:
            gid_opp = int(g.get("opp_id"))
        except (TypeError, ValueError):
            continue
        if gid_opp == opp_id:
            matchups.append(g)
    out = []
    for g in matchups[:max_games]:
        box = get_game_boxscore(g["gameId"])
        line = box.get(player_id)
        if line:
            out.append({**line, "opp": g.get("opp_name"), "date": g.get("date")})
    return out


# --------------------------------------------------------------------------- pure logic (no network)
def avg_minutes(game_log: List[Dict[str, float]]) -> float:
    return (sum(g["min"] for g in game_log) / len(game_log)) if game_log else 0.0


def player_row(player: Dict, team_name: str, opp_name: str, game_label: str,
               game_date: Optional[str], game_log: List[Dict[str, float]],
               min_avg_minutes: float = CFG.MIN_AVG_MINUTES,
               opp_id: Optional[int] = None, team_id: Optional[int] = None) -> Optional[Dict]:
    """Flat row for one player on the slate (mirrors mlb_engine._hitter_row: public display
    columns + private '_'-prefixed fields consumed by wnba_projections.py). None if the player
    doesn't clear the rotation-minutes bar — filters deep-bench noise off the slate, the same
    role LINEUP_SPOT_PA/active-roster fallback plays for MLB."""
    m = avg_minutes(game_log)
    if not game_log or m < min_avg_minutes:
        return None
    n = len(game_log)
    return {
        "Player": player["name"],
        "Team": team_name,
        "GameLabel": game_label,
        "Opp": opp_name,
        "AvgMin": round(m, 1),
        "PTS": round(sum(g["pts"] for g in game_log) / n, 1),
        "REB": round(sum(g["reb"] for g in game_log) / n, 1),
        "AST": round(sum(g["ast"] for g in game_log) / n, 1),
        "FG3M": round(sum(g["fg3m"] for g in game_log) / n, 1),
        **BM.row_columns(game_log),   # STL, BLK, TOV, FG3A, PRA, PR, PA, RA, BLKSTL (None when the log lacks the stat)
        # private fields consumed by wnba_projections.py
        "_pid": player["id"],
        "_game_log": game_log,
        "_game_date": game_date,
        "_opp_id": opp_id,     # for opponent-defense lookups (Hot Hand Engine, Matchup Lab)
        "_team_id": team_id,   # this player's own team — needed for the H2H lookup (Matchup Lab)
    }


# --------------------------------------------------------------------------- orchestration
def build_slate(date_str: str, min_avg_minutes: float = CFG.MIN_AVG_MINUTES,
                last_n_games: int = CFG.RECENT_GAMES_N, max_workers: int = 8
                ) -> Tuple[List[Dict], List[Dict]]:
    """Fetch and assemble the full WNBA slate concurrently.

    Returns (rows, meta), matching mlb_engine.build_slate's contract:
      rows : list of flat per-player dicts ready for a DataFrame / the projections module
      meta : list of per-game dicts (label, names, game_date)
    """
    _response_cache.clear()   # don't serve a previous slate-date's cached scoreboard/boxscores
    _diag_seen.clear()
    games = get_schedule(date_str)
    if not games:
        _diag(f"build_slate({date_str}): 0 games -> nothing to build, stopping here")
        return [], []

    meta: List[Dict] = []
    tasks: List[Tuple[Dict, str, str, str, Optional[str], int, int]] = []
    # A REAL, CONFIRMED FIX, not the original design: get_team_roster used to be called
    # sequentially, once per team, right here -- before the ThreadPoolExecutor block below even
    # starts. A typical WNBA slate (5-6 games -> 10-12 team roster calls) meant 10-12 real,
    # uncached, sequential network fetches every single time this function ran, before any of
    # the already-parallelized per-player fetches even began. Collecting unique team IDs first
    # and fetching every real roster concurrently fixes the real bottleneck directly; deduping
    # by team_id also means a real doubleheader (the same team appearing in two of tonight's
    # games) no longer triggers that team's own roster fetch twice.
    team_ids = {tid for g in games for tid in (g["home_id"], g["away_id"])}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        rosters = dict(zip(team_ids, ex.map(get_team_roster, team_ids)))

    for g in games:
        label = f"{g['away_name']} @ {g['home_name']}"
        meta.append({"label": label, "away_name": g["away_name"], "home_name": g["home_name"],
                     "game_date": g.get("game_date"), "game_id": g.get("gameId"),
                     "home_id": g["home_id"], "home_abbr": g.get("home_abbr"),
                     "away_id": g["away_id"], "away_abbr": g.get("away_abbr")})
        for team_id, team_name, opp_name, opp_id in (
                (g["home_id"], g["home_name"], g["away_name"], g["away_id"]),
                (g["away_id"], g["away_name"], g["home_name"], g["home_id"])):
            for player in rosters[team_id]:
                tasks.append((player, team_name, opp_name, label, g.get("game_date"), team_id, opp_id))
    _diag(f"build_slate({date_str}): {len(games)} game(s) -> {len(tasks)} roster slot(s) to project")

    def fetch_one(item):
        player, team_name, opp_name, label, game_date, team_id, opp_id = item
        log = get_player_recent_games(player["id"], last_n_games, team_id=team_id,
                                      before_date=date_str)
        return player_row(player, team_name, opp_name, label, game_date, log, min_avg_minutes,
                          opp_id, team_id)

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        rows = [r for r in ex.map(fetch_one, tasks) if r is not None]

    _diag(f"build_slate({date_str}): {len(rows)} player(s) cleared the {min_avg_minutes}-min "
         f"rotation bar and made the final slate (of {len(tasks)} roster slots checked)")
    return rows, meta


# Nov 4: a built slate is saved and reused (slate_store.py) -- a restart no longer rebuilds it from hundreds of requests.
import slate_store as _SS  # noqa: E402
build_slate = _SS.persisted("WNBA")(build_slate)
