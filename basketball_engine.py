"""
basketball_engine.py — league-agnostic basketball logic shared across ESPN-basketball-API sports
(WNBA today, NBA whenever that build starts).

SCOPE, DELIBERATELY NARROW: this holds exactly the pieces named as real duplication risk when this
extraction was scoped — pace/possession math, rest/back-to-back calc, and injury-report parsing —
plus their minimal direct plumbing (game-ids lookup, team-totals parsing, the stat-value helpers).
It does NOT hold schedule/roster fetching, player game-log assembly, or build_slate's orchestration.
Those are also basketball-generic in principle, but which parts of them need to diverge for NBA
isn't actually known yet — real endpoint quirks in wnba_engine.py (the CDN-vs-site-API boxscore
split, the made-attempted combo-key naming, the flat-vs-grouped roster shape) were only discovered
by building WNBA the hard way, not predictable in advance. Extracting those now would mean guessing
NBA's needs before NBA exists. The plan: write nba_engine.py as a copy-adapt of wnba_engine.py when
that build starts, and pull out whatever turns out to be genuinely identical then, with real
evidence instead of a guess — not speculatively now.

DEPENDENCY INJECTION, ON PURPOSE: every function here takes `fetch` (a _get_json-shaped callable)
and often `diag` (a _diag-shaped callable) as explicit parameters, rather than owning its own HTTP
client or print-logger. This is NOT abstraction for its own sake — it's what lets wnba_engine.py's
existing test suite (255 tests, many of which do `monkeypatch.setattr(E, "_get_json", ...)` or
`E._response_cache.clear()` directly against wnba_engine's own module state) keep working completely
unchanged. wnba_engine.py keeps owning its `_get_json`/`_get_json_cached`/`_diag`/`_response_cache`
exactly as before; its public functions become thin wrappers that pass those same objects in here.
A future nba_engine.py does the same with its own fetch/cache/diag — each sport module keeps an
independent cache lifecycle (cleared once per build_slate call), which also sidesteps any
cross-sport cache-collision question that a single shared cache dict would raise.
"""

from __future__ import annotations

import basketball_markets as BM

import threading
import weakref
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

FetchFn = Callable[..., Optional[Dict]]
DiagFn = Callable[[str], None]


def _noop_diag(msg: str) -> None:
    pass


# --------------------------------------------------------------------------- pure stat parsing
def parse_stat_value(raw, side: str = "left") -> float:
    """ESPN's boxscore stats are strings. Combo fields report made-attempted ('12-24'). Default
    side="left" returns the makes. side="right" returns the attempts instead — needed for the
    possession estimate (FGA/FTA), which cares about attempts, not makes. Plain numeric fields
    (PTS, REB, AST, MIN, TOV) have no '-' and pass through the same regardless of side. Anything
    unparseable becomes 0.0 — the safe default for a missed/DNP game or an unmatched field."""
    if raw is None:
        return 0.0
    s = str(raw).strip()
    if "-" in s and not s.startswith("-"):
        parts = s.split("-", 1)
        s = parts[1] if side == "right" and len(parts) > 1 else parts[0]
    try:
        return float(s)
    except (TypeError, ValueError):
        return 0.0


def find_team_stat(stats_by_name: Dict[str, str], *candidates: str, side: str = "left") -> float:
    """Look up a team stat by trying each candidate name, exact match first, falling back to a
    prefix match. The prefix fallback exists because real CDN boxscore data can carry made-count
    stats under COMBO names ("threePointFieldGoalsMade-threePointFieldGoalsAttempted", not a bare
    "threePointFieldGoalsMade" key). parse_stat_value's "X-Y -> take X" logic handles the combo
    correctly once the right key is found; the fix here is finding it. side is forwarded to
    parse_stat_value unchanged. Returns 0.0 if nothing matches any candidate."""
    for c in candidates:
        if c in stats_by_name:
            return parse_stat_value(stats_by_name[c], side=side)
    for name, raw in stats_by_name.items():
        if any(name.startswith(c) for c in candidates):
            return parse_stat_value(raw, side=side)
    return 0.0


# --------------------------------------------------------------------------- schedule scanning

# --------------------------------------------------------------------------- scoreboard windows
# A REAL, CONFIRMED BREAKAGE (2026-09-19, checked live in a real browser against every basketball
# scoreboard this platform reads -- WNBA, NBA and men's college): ESPN's `dates=START-END` range
# syntax now answers HTTP 400 ("Failed to get events endpoint") for EVERY range, however short
# (even a two-day one), with or without `limit`. That range query is exactly what this module's
# trailing-window scan used, so every player's recent-game lookup came back empty, zero players
# cleared the rotation-minutes bar, and Matchup Lab / Hot Hand Engine / Best Bets showed "No
# projectable players" on a night with real games. What DOES still work, confirmed live:
#   - a single day:   dates=YYYYMMDD
#   - a whole month:  dates=YYYYMM  (WNBA ~40-100 events, NBA ~240 -- comfortably under the limit)
# Month queries are the cheap fallback (a 45-day window is 2 requests, a whole season ~7). A month
# that comes back at or near the request limit is TRUNCATED, not complete (confirmed: men's
# college basketball's March returns exactly `limit` events ending mid-month), so that month is
# re-fetched one day at a time instead of trusted -- slower, but never silently short.
_RANGE_BROKEN = weakref.WeakSet()    # fetch callables whose range query has already failed once
# Nov 29: still a 400 for every range (NBA, NHL and college basketball, seen in today's runs) -- don't even try it; each
# new process paid one failed request and a logged traceback before falling back. True re-enables the attempt.
# Nov 30 (members' site over its memory limit: Hot Hand Engine held 237 MB of raw ESPN game packages): an engine's
# response cache keeps only a game package's boxscore and header -- every reader here uses only those -- and at most
# RESPONSE_CACHE_CAP responses (oldest dropped first), so it can't grow day after day.
RESPONSE_CACHE_CAP = 600


def slim_response(data):
    """A game package down to its boxscore and header; anything else unchanged."""
    if isinstance(data, dict) and "gamepackageJSON" in data:
        gp = data.get("gamepackageJSON") or {}
        return {"gamepackageJSON": {"boxscore": gp.get("boxscore"), "header": gp.get("header")}}
    return data


def cache_put(cache: dict, key, value, cap: int = None):
    """Store `value` (slimmed) in an engine's response cache, dropping the oldest entries past the cap."""
    cap = RESPONSE_CACHE_CAP if cap is None else cap
    value = slim_response(value)
    cache[key] = value
    while len(cache) > cap:
        try:
            cache.pop(next(iter(cache)))
        except (StopIteration, KeyError, RuntimeError):
            break
    return value

RANGE_QUERY = False
_WINDOW_LOCK = threading.RLock()      # one thread assembles a window; the rest then hit fetch's cache
_MONTH_LIMIT = 1000
_TRUNCATION_SUSPECT = 400            # a month this large may have been cut off -> go day by day
_DAY_LIMIT = 500


def _month_starts(start: date, end: date) -> List[date]:
    out, cur = [], date(start.year, start.month, 1)
    while cur <= end:
        out.append(cur)
        cur = date(cur.year + (cur.month == 12), (cur.month % 12) + 1, 1)
    return out


def scoreboard_events_in_window(site_api: str, fetch: FetchFn, start: date, end: date,
                                diag: DiagFn = _noop_diag,
                                extra_params: Optional[Dict[str, Any]] = None) -> Optional[List[Dict]]:
    """Every scoreboard event from `start` through `end` (inclusive, UTC calendar days), deduped by
    event id, or None if the scoreboard could not be read at all. Callers still filter by the
    event's own date/status -- this only guarantees the window is COVERED, however ESPN is willing
    to serve it (see the block comment above for why the range query is only tried first)."""
    url = f"{site_api}/scoreboard"
    extra = dict(extra_params or {})

    def _range_known_broken() -> bool:
        try:
            return fetch in _RANGE_BROKEN
        except TypeError:      # a callable that can't be weakly referenced -> just always retry it
            return False

    if RANGE_QUERY and not _range_known_broken():
        rng = {"dates": f"{start.strftime('%Y%m%d')}-{end.strftime('%Y%m%d')}", "limit": 500, **extra}
        data = fetch(url, params=rng)
        if data is not None:
            return list(data.get("events") or [])
        try:
            _RANGE_BROKEN.add(fetch)
        except TypeError:
            pass
        diag("scoreboard date-range query failed; using month/day queries for trailing windows instead")

    # ESPN files each game under its EASTERN calendar day, but callers compare the event's UTC
    # date -- a late-evening game on the window's first Eastern day carries the NEXT UTC date, so
    # the fallback reaches back one extra day to be sure that game is fetched.
    start = start - timedelta(days=1)
    with _WINDOW_LOCK:
        events: Dict[Any, Dict] = {}
        any_ok = False

        def take(data: Optional[Dict]) -> None:
            nonlocal any_ok
            if data is None:
                return
            any_ok = True
            for ev in data.get("events") or []:
                key = ev.get("id") if ev.get("id") is not None else id(ev)
                events.setdefault(key, ev)

        def days_in(first: date, last: date) -> List[date]:
            return [first + timedelta(days=i) for i in range((last - first).days + 1)]

        def fetch_days(days: List[date]) -> None:
            with ThreadPoolExecutor(max_workers=8) as ex:
                for data in ex.map(lambda d: fetch(url, params={"dates": d.strftime("%Y%m%d"),
                                                                "limit": _DAY_LIMIT, **extra}), days):
                    take(data)

        for month_first in _month_starts(start, end):
            nxt = date(month_first.year + (month_first.month == 12), (month_first.month % 12) + 1, 1)
            month_last = nxt - timedelta(days=1)
            data = fetch(url, params={"dates": month_first.strftime("%Y%m"), "limit": _MONTH_LIMIT, **extra})
            n = len((data or {}).get("events") or [])
            if data is not None and n < _TRUNCATION_SUSPECT:
                take(data)
                continue
            # Month failed outright, or came back big enough that it may be cut off -> day by day,
            # only for the days of this month the window actually needs.
            fetch_days(days_in(max(start, month_first), min(end, month_last)))
        return list(events.values()) if any_ok else None


def eastern_date(iso) -> str:
    """'2026-10-24T00:00Z' (a 8 PM ET Oct 23 tip) -> '2026-10-23'. A bare 'YYYY-MM-DD' passes through; junk -> ''."""
    s = str(iso or "").strip()
    if len(s) <= 10:
        return s[:10]
    try:
        import pytz
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return s[:10]
        return dt.astimezone(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return s[:10]


def get_team_recent_game_ids(team_id: int, before_date: str, site_api: str,
                             fetch: FetchFn, diag: DiagFn = _noop_diag,
                             n: int = 10, days_back: int = 45,
                             diag_seen: Optional[set] = None,
                             extra_params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """A team's last n COMPLETED games STRICTLY BEFORE before_date (YYYY-MM-DD), most recent
    first: [{"gameId", "date", "opp_id", "opp_name"}, ...]. Found by scanning the scoreboard
    across a trailing window and filtering to games where this team appears as a competitor.

    days_back defaults to 45 (comfortably covers n=10 games at a several-games/week pace — the
    "recent form" use case). Callers needing head-to-head or season-wide history pass a much
    wider days_back (~200) and a large n, then filter the result themselves.

    "Strictly before" (not "at or before") matters beyond a live board: called for tonight's date,
    the game being projected is still STATUS_SCHEDULED anyway, but this function is also reused
    for retrospective grading of a PAST date, called AFTER that date's games have finished — at
    that point they're "completed" too, and without an explicit date cutoff they'd leak into their
    own pre-game sample (a real lookahead-bias bug, not just a hypothetical one).

    extra_params: merged into the scoreboard request, defaulting to None (no change from before)
    — added specifically for NCAAMB, whose scoreboard endpoint silently TRUNCATES to a partial
    slate unless a `groups=50` (all Division I) param is included, confirmed live: the same date
    returned 12 events without it vs. 36 with it. WNBA/NBA never needed this (far fewer teams per
    day), so rather than risk changing their already-live behavior, this stays opt-in per caller."""
    end = datetime.strptime(before_date, "%Y-%m-%d")
    start = end - timedelta(days=days_back)
    # limit=500 on the range query: a full-season window can hold hundreds of league games across
    # every team, and a truncated result here would silently under-count a head-to-head history
    # rather than error. (ESPN's range syntax itself is currently rejected outright -- see
    # scoreboard_events_in_window for the month/day fallback that actually serves these windows.)
    events = scoreboard_events_in_window(site_api, fetch, start.date(), end.date(), diag, extra_params)
    seen = diag_seen if diag_seen is not None else set()
    diag_key = (team_id, before_date, days_back)
    if events is None:
        if diag_key not in seen:
            diag(f"get_team_recent_game_ids(team={team_id}): trailing-window scoreboard fetch returned nothing")
            seen.add(diag_key)
        return []
    start_str = start.strftime("%Y-%m-%d")

    found: List[Dict[str, Any]] = []
    for event in events:
        status = ((event.get("status") or {}).get("type") or {})
        if not status.get("completed"):
            continue
        # The game's EASTERN calendar date, not the UTC timestamp's: a 7:30 PM ET tip is already "tomorrow"
        # in UTC, which used to (a) list two games on one day in a player's log and (b) drop last night's
        # late game from "strictly before today" -- so a back-to-back could read as a day of rest.
        ev_date = eastern_date(event.get("date"))
        if not ev_date or ev_date >= before_date:   # strictly before, not at-or-before
            continue
        if ev_date < start_str:   # month/day queries can reach back past the requested window
            continue
        comps = event.get("competitions") or []
        if not comps:
            continue
        competitors = comps[0].get("competitors") or []
        this_team, opp_team = None, None
        for c in competitors:
            try:
                cid = int(c["team"]["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if cid == team_id:
                this_team = c
            else:
                opp_team = c
        if this_team is not None and event.get("id"):
            opp_info = (opp_team or {}).get("team") or {}
            found.append({
                "gameId": event["id"], "date": ev_date, "date_utc": event.get("date") or "",
                "opp_id": opp_info.get("id"), "opp_name": opp_info.get("displayName", "Unknown"),
                # Final scores straight off the scoreboard event (strings as ESPN sends them, or
                # None) — additive fields, free because the events are already in hand. Lets a
                # caller build a team's scoring trend without downloading a single boxscore (NHL's
                # team-trend tag does exactly this: its boxscores are ~400 KB each).
                "score": this_team.get("score"), "opp_score": (opp_team or {}).get("score"),
                # ESPN's own season type for the event (1 preseason, 2 regular season, 3 postseason,
                # None when the scoreboard didn't say). Additive: lets a caller leave exhibition games
                # out of "recent form" (see nba_engine.get_player_recent_games).
                "season_type": (event.get("season") or {}).get("type"),
                # "home" / "away" for THIS team (None when the scoreboard didn't say) — lets a
                # head-to-head table say where each meeting was played.
                "home_away": this_team.get("homeAway"),
            })

    found.sort(key=lambda g: g["date"], reverse=True)
    result = found[:n]
    if diag_key not in seen:
        diag(f"get_team_recent_game_ids(team={team_id}, before={before_date}, days_back={days_back}): "
            f"{len(result)} completed game(s) found ({len(events)} raw events scanned)")
        seen.add(diag_key)
    return result


# --------------------------------------------------------------------------- pace / possessions
def get_game_team_totals(game_id: str, cdn_api: str, fetch: FetchFn,
                         diag: DiagFn = _noop_diag,
                         diag_seen: Optional[set] = None) -> Dict[int, Dict[str, float]]:
    """{team_id: {pts, reb, ast, fg3m, poss}} TEAM-level totals for a game, from a CDN boxscore
    response's `boxscore.teams[]`. This is the foundation for "stats allowed" (an opponent-
    adjustment signal): a team's defensive profile is just the OTHER team's totals in each of
    their recent games.

    poss is an ESTIMATED POSSESSION count for that team's own box score in this game, using the
    standard formula FGA - OREB + TOV + 0.44*FTA (the same estimate used throughout basketball
    analytics for games without official play-by-play possession tracking). This exists to fix a
    real conflation in the "allowed" signal: "this team allows a lot" and "this team just plays
    fast, so everyone accumulates more against them" look identical in raw per-game allowed
    totals. Dividing an allowed stat by poss turns it into a per-possession rate, which isn't
    fooled by pace.

    Field-name matching is defensive (see find_team_stat) because the exact naming convention for
    team-level boxscore stats isn't guaranteed identical across every ESPN basketball property —
    pts/reb/ast/fg3m names were confirmed live for WNBA; FGA/FTA/OREB/TOV field names are an
    educated guess based on ESPN's other documented naming conventions. The diagnostic dump below
    fires if poss comes back 0 despite the team block being present — the safety net for a wrong
    guess to surface loudly instead of silently reverting to neutral factors everywhere."""
    data = fetch(cdn_api, params={"xhr": "1", "gameId": game_id})
    if not data:
        return {}
    gp = data.get("gamepackageJSON") or {}
    box = gp.get("boxscore") or {}
    teams = box.get("teams") or []

    # "pts" fallback data: CONFIRMED LIVE (twice — a 2016 NBA Finals game and a real 2026 Nets/
    # Clippers game, both pasted back during verification) that "points" does NOT exist anywhere
    # in boxscore.teams[].statistics[] for NBA. The team's final score instead lives in a
    # completely different part of the response: gamepackageJSON.header.competitions[0].
    # competitors[], each with its own "score" (string) and "id" (team id) — NOT a sibling field
    # on the boxscore.teams[] block itself, which was wrong in an earlier version of this fix.
    score_by_team: Dict[int, float] = {}
    header = gp.get("header") or {}
    comps = header.get("competitions") or []
    if comps:
        for c in comps[0].get("competitors", []):
            try:
                score_by_team[int(c.get("id"))] = float(c.get("score", 0) or 0)
            except (TypeError, ValueError):
                continue

    out: Dict[int, Dict[str, float]] = {}
    for team_block in teams:
        team_info = team_block.get("team") or {}
        try:
            tid = int(team_info.get("id"))
        except (TypeError, ValueError):
            continue
        stats_by_name = {}
        for s in team_block.get("statistics", []):
            name = s.get("name")
            if name:
                stats_by_name[name] = s.get("displayValue")
        fga = find_team_stat(stats_by_name, "fieldGoalsMade-fieldGoalsAttempted",
                             "fieldGoalsAttempted", side="right")
        fta = find_team_stat(stats_by_name, "freeThrowsMade-freeThrowsAttempted",
                             "freeThrowsAttempted", side="right")
        oreb = find_team_stat(stats_by_name, "offensiveRebounds")
        tov = find_team_stat(stats_by_name, "totalTurnovers", "turnovers")
        poss = fga - oreb + tov + 0.44 * fta
        # "points" isn't in statistics[] for NBA (see above) — fall back to the header-derived
        # score map rather than silently reporting 0.0. Tried second, not first, since a stats-
        # based "points" entry IS confirmed live for WNBA — this keeps that path working exactly
        # as before for the sport where it's real, and only falls through where it genuinely isn't.
        # EXACT name only for points. The prefix fallback used to match "pointsInPaint" (NBA box scores carry
        # pointsInPaint / fastBreakPoints but no plain "points"), so a team's "points allowed" was really its
        # paint points allowed (~50 a game) -- found Oct 28 when Matchup Lab showed Atlanta allowing 52.4.
        pts = parse_stat_value(stats_by_name["points"]) if "points" in stats_by_name else 0.0
        if pts == 0.0:
            pts = score_by_team.get(tid, 0.0)
        out[tid] = {
            "pts": pts,
            "reb": find_team_stat(stats_by_name, "totalRebounds", "rebounds"),
            "ast": find_team_stat(stats_by_name, "assists"),
            "fg3m": find_team_stat(stats_by_name, "threePointFieldGoalsMade"),
            "poss": poss if poss > 0 else 0.0,
        }
        BM.extend_team_totals(stats_by_name, out[tid], find_team_stat)   # steals/blocks/turnovers/3PA/combos, when reported

    seen = diag_seen if diag_seen is not None else set()
    dump_key = f"_team_totals_shape_dump:{game_id}"
    all_core_zero = teams and all(
        v["pts"] == 0.0 and v["reb"] == 0.0 and v["ast"] == 0.0 and v["fg3m"] == 0.0
        for v in out.values()
    )
    # Catches a PARTIAL failure too — e.g. only "pts" silently wrong while reb/ast/fg3m parse
    # fine — not just the case where every field fails at once. A single bad field name would
    # otherwise produce a wrong number with zero diagnostic signal, the exact gap a live NBA
    # sample surfaced during verification (points wasn't found in statistics[] there, but the
    # other three fields were) — this fires the same safety net for that case, not just total
    # failure.
    any_core_zero = teams and any(
        v["pts"] == 0.0 or v["reb"] == 0.0 or v["ast"] == 0.0 or v["fg3m"] == 0.0
        for v in out.values()
    )
    any_poss_zero = teams and any(v["poss"] == 0.0 for v in out.values())
    if (all_core_zero or any_core_zero or any_poss_zero) and dump_key not in seen:
        seen.add(dump_key)
        tb0 = teams[0]
        diag(f"get_game_team_totals({game_id}) shape dump: team_block keys = {list(tb0.keys())}")
        stat_names = [s.get("name") for s in tb0.get("statistics", [])]
        diag(f"get_game_team_totals({game_id}) shape dump: statistics[].name values = {stat_names}")
        if any_core_zero and not all_core_zero:
            zero_fields = sorted({k for v in out.values() for k in ("pts", "reb", "ast", "fg3m") if v[k] == 0.0})
            diag(f"get_game_team_totals({game_id}): PARTIAL failure — {zero_fields} came back 0 while "
                f"other core fields parsed fine — those specific candidate field names are likely wrong")
        if any_poss_zero and not all_core_zero:
            diag(f"get_game_team_totals({game_id}): poss=0 while pts/reb/ast/fg3m parsed fine — "
                f"FGA/FTA/OREB/TOV candidate field names likely wrong, see values above")
    return out


def get_game_player_lines(game_id: str, cdn_api: str, fetch: FetchFn) -> Dict[int, List[Dict[str, Any]]]:
    """{team_id: [{"id","name","pos","starter","min","pts","reb","ast","fg3m","stl","blk","tov"}]} for every player who
    played, from a CDN boxscore response — the TEAM-attributed counterpart of each engine's
    get_game_boxscore (which flattens both teams into one {player_id: line} dict and so can't say which
    side a player was on). Position comes from the athlete's own `position.abbreviation` when ESPN
    sends it, else None (the caller fills it in from a roster). Same defensive parsing as the engines'
    boxscore readers: any missing piece skips that player/team instead of raising; an unreadable
    response is {}."""
    data = fetch(cdn_api, params={"xhr": "1", "gameId": game_id})
    if not data:
        return {}
    box = ((data.get("gamepackageJSON") or {}).get("boxscore") or {})
    out: Dict[int, List[Dict[str, Any]]] = {}
    for group in box.get("players") or []:
        try:
            tid = int((group.get("team") or {}).get("id"))
        except (TypeError, ValueError):
            continue
        for stat_group in group.get("statistics") or []:
            names = stat_group.get("names") or []
            for a in stat_group.get("athletes") or []:
                if a.get("didNotPlay") or not names:
                    continue
                athlete = a.get("athlete") or {}
                stats = a.get("stats") or []
                try:
                    pid = int(athlete.get("id"))
                except (TypeError, ValueError):
                    continue
                if not stats:
                    continue
                row = {n: parse_stat_value(v) for n, v in zip(names, stats)}
                out.setdefault(tid, []).append({
                    "id": pid, "name": athlete.get("displayName") or athlete.get("shortName") or "Unknown",
                    "pos": (athlete.get("position") or {}).get("abbreviation"),
                    "starter": bool(a.get("starter")),
                    "min": row.get("MIN", 0.0), "pts": row.get("PTS", 0.0), "reb": row.get("REB", 0.0),
                    "ast": row.get("AST", 0.0), "fg3m": row.get("3PT", 0.0),
                    # Steals / blocks / turnovers ride along in the same box score (ESPN labels STL / BLK / TO),
                    # so the Player props view can price those markets and the combos built on them (PB, etc.).
                    "stl": row.get("STL", 0.0), "blk": row.get("BLK", 0.0), "tov": row.get("TO", 0.0)})
    return out


def game_margin_from_totals(team_totals: Dict[int, Dict[str, float]]) -> Optional[float]:
    """The real, final point margin between two teams, from get_game_team_totals' own already-
    fetched output -- ADDED DIRECTLY ON REQUEST, part of a real, two-part fix for a real,
    repeated community pain point: "blowouts causing failed parlays" / "the fact that the
    players seem to forget how to play after halftime," both real descriptions of garbage time
    (once a game is decided, the favorite rests its stars, the underdog's bench gets extended
    run). This is the real, retroactive half of that fix: The Odds API's own real spread data is
    only ever available for a live/upcoming game, never a real, already-completed one -- there
    is no way to backfill a real, historical pre-game spread for validation. A completed game's
    own real, FINAL margin is the honest, retroactively-computable substitute: it answers a
    genuinely related real question ("was this game actually lopsided") using data that already
    exists for every real, past game, rather than a number that can never be recovered for one.

    DELIBERATELY A PURE COMPUTATION on an already-fetched result, not a new fetch of its own --
    get_game_team_totals already does the one real network call (or cache hit) this needs;
    duplicating that here would be a real, needless second implementation of the same real
    fetch/parse logic, with its own real chance to drift out of sync with the original.

    Returns None (an honest "no real data," never a fabricated 0.0) when team_totals doesn't
    have real data for exactly two real teams -- a genuinely malformed or partial fetch, not a
    real game with a real, computable margin. A real 0.0 margin (an exact tie at the final buzzer,
    which does happen before overtime) is returned as a real, valid 0.0, not silently confused
    with "no data" -- the None/0.0 distinction is checked directly, not conflated."""
    if len(team_totals) != 2:
        return None
    pts = [v.get("pts") for v in team_totals.values()]
    if any(p is None for p in pts):
        return None
    return abs(pts[0] - pts[1])


def team_margins_from_totals(team_totals: Dict[int, Dict[str, float]]) -> Dict[int, float]:
    """The real, SIGNED final margin for each real team in a game -- EXTENDED DIRECTLY ON
    REQUEST, splitting the real blowout-validation work by which side of a real blowout a
    player was actually on. game_margin_from_totals (above) only ever returns the real,
    unsigned magnitude ("was this game a blowout"), deliberately losing which real team won or
    lost -- correct for that real, narrower question, but not enough to separate two genuinely
    different real phenomena a real, live example named directly: a losing team's own real
    stars fading in real garbage time versus a winning team's own real stars getting real,
    deliberate rest once the outcome is safe. Those are different real mechanisms with likely
    different real timing, and one combined real bucket can't tell them apart.

    Returns {team_id: signed_margin} for BOTH real teams from the SAME real fetch -- e.g. a real
    99-66 final returns {winning_team_id: +33.0, losing_team_id: -33.0}. A real, honest empty
    dict {} (never a partial or fabricated one) when team_totals doesn't have real data for
    exactly two real teams -- the same real "exactly two or nothing" discipline game_margin_
    from_totals already establishes, just returning both real signed values instead of one
    real unsigned one."""
    if len(team_totals) != 2:
        return {}
    items = list(team_totals.items())
    (tid_a, stats_a), (tid_b, stats_b) = items
    pts_a, pts_b = stats_a.get("pts"), stats_b.get("pts")
    if pts_a is None or pts_b is None:
        return {}
    return {tid_a: pts_a - pts_b, tid_b: pts_b - pts_a}


def get_team_recent_allowed_stats(team_id: int, before_date: str, site_api: str, cdn_api: str,
                                  fetch: FetchFn, diag: DiagFn = _noop_diag,
                                  n: int = 10, days_back: int = 45,
                                  diag_seen: Optional[set] = None) -> Dict[str, float]:
    """Average PTS/REB/AST/FG3M this team has ALLOWED over their last n completed games — i.e.,
    their opponents' team totals in those same games. Also averages "poss" — the opponent's own
    estimated possessions in each of those same games. This is what turns a raw "allowed" total
    into a pace-adjusted rate downstream — without it, a fast-paced team looks like a bad defense
    simply because there were more possessions to allow stats in."""
    games = get_team_recent_game_ids(team_id, before_date, site_api, fetch, diag, n,
                                     days_back=days_back, diag_seen=diag_seen)
    totals = BM.empty_team_totals()
    for g in games:
        opp_id = g.get("opp_id")
        if opp_id is None:
            continue
        try:
            opp_id = int(opp_id)
        except (TypeError, ValueError):
            continue
        game_totals = get_game_team_totals(g["gameId"], cdn_api, fetch, diag, diag_seen=diag_seen)
        opp_totals = game_totals.get(opp_id)
        if opp_totals:
            BM.accumulate_team_totals(totals, opp_totals)
    return {k: (sum(v) / len(v) if v else 0.0) for k, v in totals.items()}


# --------------------------------------------------------------------------- rest / back-to-back
def get_team_rest_info(team_id: int, before_date: str, site_api: str,
                       fetch: FetchFn, diag: DiagFn = _noop_diag,
                       days_back: int = 10, diag_seen: Optional[set] = None) -> Dict[str, Any]:
    """Rest context for a team heading into `before_date`: how many days since their last
    completed game, and whether tonight is the second night of a back-to-back. days_back defaults
    to a short 10 days (not the 45-day "recent form" window) — rest only cares about the
    IMMEDIATELY prior game, so a short scan is both cheap and sufficient. A team with no completed
    game in the last 10 days (start of season, All-Star break) reports rest_days=None rather than
    a fabricated "well-rested" guess — an honest unknown, not a default.

    Returns {"rest_days": int|None, "is_back_to_back": bool, "last_game_date": str|None,
    "last_opp_name": str|None}. is_back_to_back is True when rest_days <= 1."""
    games = get_team_recent_game_ids(team_id, before_date, site_api, fetch, diag, n=1,
                                     days_back=days_back, diag_seen=diag_seen)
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


# --------------------------------------------------------------------------- depth chart (Oct 29)
DEPTH_POSITIONS = ("pg", "sg", "sf", "pf", "c")


def get_team_depth_chart(team_id, site_api: str, fetch: FetchFn) -> Dict[Any, Dict[str, Any]]:
    """Tonight's depth chart for one team (ESPN, maintained by RotoWire): {athlete id: {"pos": "SF", "rank": 0,
    "name"}}. rank 0 = the starter at that spot. A player listed at several spots (Watson: SF starter, PF backup) keeps
    his HIGHEST listing (lowest rank; ties go to the earlier position, PG first). {} when the feed has nothing --
    callers then fall back to roster positions."""
    if team_id is None:
        return {}
    data = fetch(f"{site_api}/teams/{team_id}/depthcharts")
    out: Dict[Any, Dict[str, Any]] = {}
    for chart in (data or {}).get("depthchart") or []:
        positions = (chart or {}).get("positions") or {}
        for key in DEPTH_POSITIONS:
            pos = positions.get(key) or {}
            abbr = ((pos.get("position") or {}).get("abbreviation") or key).upper()
            for rank, a in enumerate(pos.get("athletes") or []):
                aid = a.get("id")
                if aid is None:
                    continue
                try:
                    aid = int(aid)
                except (TypeError, ValueError):
                    pass
                if aid not in out or rank < out[aid]["rank"]:
                    out[aid] = {"pos": abbr, "rank": rank, "name": a.get("displayName")}
        if out:
            break
    return out


# --------------------------------------------------------------------------- injuries
def get_team_injuries(team_abbr: str, site_api: str, fetch: FetchFn,
                      diag: DiagFn = _noop_diag, diag_seen: Optional[set] = None) -> List[Dict[str, Any]]:
    """Team injury report for one team, by ESPN abbreviation (e.g. "ATL") — NOT team_id, since
    this endpoint keys by abbreviation. Confirmed live: site.api.espn.com/apis/site/v2/sports/
    basketball/nba/injuries?team=ATL returns real, current per-player injury records, sourced from
    Rotowire; espn.com/wnba/injuries confirmed live and current for the 2026 WNBA season the same
    scoping pass. Both NBA and WNBA follow the identical site.api.espn.com/apis/site/v2/sports/
    basketball/{league} pattern this module relies on — just the league slug differs.

    Returns [{"player", "status", "position", "return_date", "comment"}, ...] — one entry per
    currently-listed injury. An empty list is a team with no news reported, treated as healthy —
    there's no reliable way to distinguish "confirmed healthy" from "fetch problem" from this
    endpoint alone, and treating silence as good news is the honest default here.

    "status" (e.g. "Out", "Day-To-Day", "Questionable") is intentionally left as the raw text
    ESPN/Rotowire assigned, not translated into a boolean playing/not-playing call — collapsing
    "Day-To-Day" into a hard out wouldn't be honest. Informational display only — does NOT feed
    into any computed signal; quantifying an "opportunity boost" for teammates when a key player
    sits is a genuinely separate, harder modeling decision, deferred rather than guessed at here."""
    if not team_abbr:
        return []
    data = fetch(f"{site_api}/injuries", params={"team": team_abbr})
    if not data:
        return []
    out = []
    for inj in data.get("injuries", []):
        athlete = inj.get("athlete") or {}
        details = inj.get("details") or {}
        out.append({
            "player": athlete.get("displayName"),
            "status": inj.get("status"),
            "position": (athlete.get("position") or {}).get("abbreviation"),
            "return_date": details.get("returnDate"),
            "comment": inj.get("shortComment"),
        })

    seen = diag_seen if diag_seen is not None else set()
    dump_key = f"_injuries_shape_dump:{team_abbr}"
    if data.get("injuries") and not any(o["player"] for o in out) and dump_key not in seen:
        seen.add(dump_key)
        diag(f"get_team_injuries({team_abbr}) shape dump: first injury item keys = "
            f"{list(data['injuries'][0].keys())}")
    return out
