"""
line_history.py — storage for REAL LINE MOVEMENT HISTORY (every slate line over time, not just
your own logged bets).

DIFFERENT JOB FROM betlog.py's close_odds tracking: betlog answers "did I beat the closing line on
MY bet?" — one number, captured once, per bet. This module answers "how did this specific
player-prop line move today?" — a genuine time series, for every player/market/book on the slate,
whether or not anyone bet it. That's the data a future line-movement chart (Matchup Lab's own
stock-candlestick analog, distinct from its existing recent-form trend chart) needs and doesn't
have yet — the recent-form chart plots the model's own trailing average against a single CURRENT
line; this is about the LINE ITSELF moving, which needs its own accumulated history to exist
before it can be drawn at all.

STORAGE: same dual-backend pattern as betlog.py, deliberately — SQLite at data/line_history.db for
local/dev, Postgres (Supabase) when DATABASE_URL is configured, so this survives Streamlit Cloud
reboots the same way bets do. A SEPARATE table and file from bets.db, not reusing betlog.py's
schema — this is market data (many rows per slate, not tied to a person's decisions), a different
shape and a different growth rate than a personal bet log.

DE-DUPLICATED ON WRITE: record_snapshot only inserts a new row when the (line, price) for a given
(sport, player, market, side, book) combination actually CHANGED since the last snapshot recorded
for that exact combination — an unchanged line at the next capture doesn't add a redundant row.
Without this, a script running several times a day would mostly write identical repeats; with it,
every stored row represents a real, meaningful movement, which is also what keeps a future chart
readable (points where the line moved) instead of noisy (points every time someone happened to run
the capture).
"""

from __future__ import annotations

import sys
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "line_history.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS line_snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at   TEXT NOT NULL,
    sport         TEXT NOT NULL,
    game          TEXT,
    player        TEXT NOT NULL,
    market        TEXT NOT NULL,
    side          TEXT NOT NULL,
    line          REAL,
    price         INTEGER,
    book          TEXT NOT NULL,
    commence_time TEXT
);
CREATE INDEX IF NOT EXISTS line_snapshots_sport_captured ON line_snapshots (sport, captured_at);
CREATE INDEX IF NOT EXISTS line_snapshots_player ON line_snapshots (sport, player, market);
"""

DEDUPE_DAYS = 8                 # an NFL game's lines are saved all week; 8 days covers it

_FIELDS = ["captured_at", "sport", "game", "player", "market", "side", "line",
           "price", "book", "commence_time"]


# ===========================================================================
# STORAGE — SQLite for local/dev, Postgres (Supabase) for durable cloud storage.
# Same auto-selection and identical-signatures-across-backends pattern as betlog.py; see that
# module's own comment for the full reasoning. Kept as its own small implementation here (not a
# shared helper) so this file has zero import-time dependency on betlog.py — line history is
# conceptually independent of the bet log and should stay swappable/removable on its own.
# ===========================================================================
def _database_url() -> Optional[str]:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url.strip()
    try:                                    # avoid importing streamlit during offline tests
        import streamlit as st
        val = st.secrets.get("DATABASE_URL")            # type: ignore[attr-defined]
        return str(val).strip() if val else None
    except Exception:
        return None


_DATABASE_URL = _database_url()
USING_POSTGRES = bool(_DATABASE_URL)


# ---- SQLite backend (local development and the test suite) -----------------
@contextmanager
def _sqlite_conn(db_path: str = DB_PATH):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(_SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


def _sqlite_latest(db_path, sport, player, market, side, book) -> Optional[Dict]:
    with _sqlite_conn(db_path) as con:
        row = con.execute(
            "SELECT * FROM line_snapshots WHERE sport=? AND player=? AND market=? AND side=? "
            "AND book=? ORDER BY id DESC LIMIT 1",
            (sport, player, market, side, book)).fetchone()
        return dict(row) if row else None


def _sqlite_insert(db_path, fields) -> int:
    vals = [fields.get(c) for c in _FIELDS]
    with _sqlite_conn(db_path) as con:
        cur = con.execute(
            f"INSERT INTO line_snapshots ({','.join(_FIELDS)}) VALUES ({','.join('?' * len(_FIELDS))})",
            vals)
        return int(cur.lastrowid)


def _sqlite_series(db_path, sport, player, market, side=None, book=None) -> List[Dict]:
    q = "SELECT * FROM line_snapshots WHERE sport=? AND player=? AND market=?"
    params: List = [sport, player, market]
    if side is not None:
        q += " AND side=?"
        params.append(side)
    if book is not None:
        q += " AND book=?"
        params.append(book)
    q += " ORDER BY id ASC"
    with _sqlite_conn(db_path) as con:
        return [dict(r) for r in con.execute(q, params).fetchall()]


# ---- Postgres / Supabase backend (durable cloud storage) -------------------
_PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS line_snapshots (
    id            BIGSERIAL PRIMARY KEY,
    captured_at   TEXT NOT NULL,
    sport         TEXT NOT NULL,
    game          TEXT, player TEXT NOT NULL, market TEXT NOT NULL, side TEXT NOT NULL,
    line REAL, price INTEGER, book TEXT NOT NULL, commence_time TEXT
);
-- Nov 17: Today / Home read one sport's captures since this morning; without this index that read scanned the whole
-- table (12 s for NBA's 2,774 rows today).
CREATE INDEX IF NOT EXISTS line_snapshots_sport_captured ON line_snapshots (sport, captured_at);
"""
# Nov 29: the (sport, player, market) index the player cards' lookups need is built once, concurrently, by
# tools/db_index.py (db-index.yml) -- never here, where every process would wait on the 386 MB table's lock.


SERIES_TIMEOUT = "8s"
_PG_READY = False                            # the table is created once per process, not once per query


@contextmanager
def _pg_conn():
    """Nov 17: through the Bet Log's connection pool (betlog._pg_checkout) instead of a fresh SSL connection per read."""
    global _PG_READY
    import betlog as B
    con = B._pg_checkout()
    ok = False
    try:
        if not _PG_READY:
            with con.cursor() as cur:
                # Nov 29 (owner: the site stalled): only when the table is missing -- CREATE INDEX IF NOT EXISTS
                # still locks a 1.8M-row table against writes, and every new process ran it
                cur.execute("SELECT to_regclass('public.line_snapshots')")
                if cur.fetchone()[0] is None:
                    cur.execute(_PG_SCHEMA)
            con.commit()
            _PG_READY = True
        yield con
        con.commit()
        ok = True
    finally:
        B._pg_checkin(con, ok)


def _pg_latest(sport, player, market, side, book) -> Optional[Dict]:
    from psycopg2.extras import RealDictCursor
    with _pg_conn() as con, con.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            "SELECT * FROM line_snapshots WHERE sport=%s AND player=%s AND market=%s AND side=%s "
            "AND book=%s ORDER BY id DESC LIMIT 1",
            (sport, player, market, side, book))
        row = cur.fetchone()
        return dict(row) if row else None


def _pg_insert(fields) -> int:
    vals = [fields.get(c) for c in _FIELDS]
    ph = ",".join(["%s"] * len(_FIELDS))
    with _pg_conn() as con, con.cursor() as cur:
        cur.execute(f"INSERT INTO line_snapshots ({','.join(_FIELDS)}) VALUES ({ph}) RETURNING id", vals)
        return int(cur.fetchone()[0])


def _pg_series(sport, player, market, side=None, book=None) -> List[Dict]:
    from psycopg2.extras import RealDictCursor
    q = "SELECT * FROM line_snapshots WHERE sport=%s AND player=%s AND market=%s"
    params: List = [sport, player, market]
    if side is not None:
        q += " AND side=%s"
        params.append(side)
    if book is not None:
        q += " AND book=%s"
        params.append(book)
    q += " ORDER BY id ASC"
    # Nov 29 (owner: the site slowed while the player index was built): one player's history is capped at
    # SERIES_TIMEOUT -- with the index it takes milliseconds; without it, a full scan of 1.8M rows took 30-100 s and
    # every card opened started another. A card that hits the cap shows no line history instead of stalling the site.
    try:
        with _pg_conn() as con, con.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"SET LOCAL statement_timeout = '{SERIES_TIMEOUT}'")
            cur.execute(q, params)
            return [dict(r) for r in cur.fetchall()]
    except Exception as exc:                                    # noqa: BLE001
        if "statement timeout" in str(exc) or "canceling statement" in str(exc):
            return []
        raise


_SHARED_TEXT = ("captured_at", "commence_time", "game", "player", "market", "side", "book")


def _compact(r: Dict) -> Dict:
    """Dec 4 (members' site 1.35 -> 2.2 GB in a day): a day's snapshots repeat the same few hundred names, games and
    capture times tens of thousands of times -- one shared copy of each text instead of one per row."""
    for k in _SHARED_TEXT:
        v = r.get(k)
        if type(v) is str:
            r[k] = sys.intern(v)
    return r


def _pg_index(sport, since=None, after_id=None) -> List[Dict]:
    """Rows with their `id` (the caller drops it): every snapshot for the sport since `since`, or only those added
    after `after_id` (Dec 4: the memo tops itself up instead of re-reading the whole day every 5 minutes)."""
    from psycopg2.extras import RealDictCursor
    # Nov 21: the columns readers use, not every column (the page audit's biggest memory line)
    # Nov 30: + commence_time -- prop_moves needs each game's start; without it every move was skipped (the Today
    # page's market watch was empty from Nov 21 on)
    q, params = ("SELECT id, captured_at, commence_time, game, player, market, side, line, price, book "
                 "FROM line_snapshots WHERE sport=%s"), [sport]
    if since:
        q += " AND captured_at>=%s"
        params.append(since)
    if after_id is not None:
        q += " AND id>%s"
        params.append(after_id)
    with _pg_conn() as con, con.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(q + " ORDER BY id ASC", params)
        return [_compact(dict(r)) for r in cur.fetchall()]


def _sqlite_index(db_path, sport, since=None) -> List[Dict]:
    q, params = "SELECT * FROM line_snapshots WHERE sport=?", [sport]
    if since:
        q += " AND captured_at>=?"
        params.append(since)
    with _sqlite_conn(db_path) as con:
        return [dict(r) for r in con.execute(q + " ORDER BY id ASC", params).fetchall()]


def stats(db_path: Optional[str] = None) -> List[Dict]:
    """Dec 1 (owner: the data moat): [{"group": sport, "rows", "first", "last"}] of the saved line snapshots."""
    q = "SELECT sport, COUNT(*), MIN(captured_at), MAX(captured_at) FROM line_snapshots GROUP BY sport"
    try:
        if USING_POSTGRES and db_path is None:
            with _pg_conn() as con, con.cursor() as cur:
                cur.execute(q)
                got = cur.fetchall()
        else:
            with _sqlite_conn(db_path or DB_PATH) as con:
                got = con.execute(q).fetchall()
        return [{"group": r[0], "rows": int(r[1] or 0), "first": str(r[2] or "")[:10], "last": str(r[3] or "")[:10]}
                for r in got]
    except Exception:                                           # noqa: BLE001
        return []


# ---- public API — identical signatures, dispatches to the active backend ---
def record_snapshot(sport: str, player: str, market: str, side: str, line: Optional[float],
                    price: Optional[int], book: str, game: Optional[str] = None,
                    commence_time: Optional[str] = None, db_path: Optional[str] = None,
                    captured_at: Optional[str] = None) -> bool:
    """Insert a new snapshot row ONLY IF (line, price) differ from the most recently stored
    snapshot for this exact (sport, player, market, side, book) — the de-duplication described in
    this module's docstring. Returns True if a new row was written (a real line movement, or the
    first time this combination was ever seen), False if skipped (unchanged since last capture).

    db_path defaults to None, resolved to the module-level DB_PATH INSIDE this function body
    (not as an early-bound default parameter) — a deliberate choice, not an oversight: a default
    of `db_path: str = DB_PATH` binds DB_PATH's value once, at function-definition time, so a
    caller that later monkeypatches LH.DB_PATH (every test in this codebase's own suite does
    exactly this) would silently keep writing to the ORIGINAL path. Resolving it here instead
    means callers that never pass db_path explicitly — like capture_line_snapshots.py's runner —
    still pick up whatever LH.DB_PATH currently is, in both production and tests."""
    db_path = db_path if db_path is not None else DB_PATH
    captured_at = captured_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    prior = (_pg_latest(sport, player, market, side, book) if USING_POSTGRES
            else _sqlite_latest(db_path, sport, player, market, side, book))
    if prior is not None and prior.get("line") == line and prior.get("price") == price:
        return False   # unchanged since the last capture — nothing new to record

    fields = {"captured_at": captured_at, "sport": sport, "game": game, "player": player,
              "market": market, "side": side, "line": line, "price": price, "book": book,
              "commence_time": commence_time}
    if USING_POSTGRES:
        _pg_insert(fields)
    else:
        _sqlite_insert(db_path, fields)
    return True


def record_snapshots_bulk(sport: str, records: List[Dict], db_path: Optional[str] = None,
                          captured_at: Optional[str] = None) -> int:
    """record_snapshot for many prices at once (Nov 5). The capture job saved each price with two fresh database
    connections (look up the last price, then insert): tens of thousands per run, so every run hit its 45-minute limit
    and was cancelled. Now: ONE read of the latest price per (player, market, side, book) for these games, the
    comparison in memory, and one batched insert of the prices that moved. Same rule as record_snapshot: a row is
    written only when the line or price differs from the last one stored for this game. Returns rows written."""
    db_path = db_path if db_path is not None else DB_PATH
    captured_at = captured_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    recs = [r for r in records or [] if r.get("player") and r.get("market") and r.get("side") and r.get("book")]
    if not recs:
        return 0
    if not USING_POSTGRES:
        return sum(1 for r in recs if record_snapshot(sport, r["player"], r["market"], r["side"], r.get("line"),
                                                      r.get("price"), r["book"], r.get("game"), r.get("commence_time"),
                                                      db_path=db_path, captured_at=captured_at))
    from psycopg2.extras import execute_values
    games = sorted({r.get("game") for r in recs if r.get("game")})
    # Nov 30 (3 AM audit): this lookup ran on every capture (hourly lines, closing lines) and, with no index on game,
    # read most of the 400 MB table each time -- 2-5 s a call and the week's disk budget. A game's last saved line is
    # always recent, so look back DEDUPE_DAYS on the (sport, captured_at) index. Missing an older one only means one
    # extra (identical) row is saved, never a lost one.
    since = (datetime.now(timezone.utc) - timedelta(days=DEDUPE_DAYS)).isoformat(timespec="seconds")
    with _pg_conn() as con, con.cursor() as cur:
        cur.execute("SELECT DISTINCT ON (player, market, side, book) player, market, side, book, line, price "
                    "FROM line_snapshots WHERE sport=%s AND captured_at >= %s AND game = ANY(%s) "
                    "ORDER BY player, market, side, book, id DESC", (sport, since, games))
        last = {(a, b, c, d): (e, f) for a, b, c, d, e, f in cur.fetchall()}
        new, seen = [], set()
        for r in recs:
            k = (r["player"], r["market"], r["side"], r["book"])
            if k in seen:
                continue
            seen.add(k)
            prev = last.get(k)
            line = None if r.get("line") is None else float(r["line"])
            if prev is not None and prev[0] == line and prev[1] == r.get("price"):
                continue
            new.append([{**r, "captured_at": captured_at, "sport": sport, "line": line}.get(c) for c in _FIELDS])
        if new:
            execute_values(cur, f"INSERT INTO line_snapshots ({','.join(_FIELDS)}) VALUES %s", new, page_size=1000)
    return len(new)


def line_series(sport: str, player: str, market: str, side: Optional[str] = None,
                book: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict]:
    """Every recorded snapshot for (sport, player, market), oldest first — the actual time series
    a line-movement chart plots. Optionally narrowed to one side and/or one book (a line can move
    differently at different books; without narrowing, rows from every book/side are interleaved
    in capture order, not per-series order — narrow to one book for a single clean line).

    Same dynamic db_path resolution as record_snapshot, for the same reason — see that
    function's docstring."""
    db_path = db_path if db_path is not None else DB_PATH
    if USING_POSTGRES:
        return _pg_series(sport, player, market, side, book)
    return _sqlite_series(db_path, sport, player, market, side, book)


def sport_index(sport: str, since: Optional[str] = None, db_path: Optional[str] = None) -> Dict[Tuple[str, str], List[Dict]]:
    """Every recorded snapshot for one sport in ONE query, grouped as {(player, market): rows oldest first}. The Analyst
    Desk looks up the line movement of dozens of plays per page; asking the database once instead of once per play is
    the difference between one round trip and sixty on the cloud backend. `since` (an ISO date or time) leaves out
    snapshots captured before it."""
    if USING_POSTGRES and db_path is None:
        # Nov 30 (first visits after a restart: the Daily write-up and Pick'em each read the day's snapshots, ~1 s on
        # the runner and 3-4 s live): one copy per (sport, since) for INDEX_TTL seconds, shared by every page and
        # loaded ahead of time by card_warm. Callers get their own dict; the rows inside are shared read-only.
        # Dec 4 (members' site: the Pick'em board re-read a whole day of snapshots -- tens of thousands of rows --
        # every 5 minutes for each sport, and the churn left the server ~800 MB bigger by night): an expired copy is
        # topped up with only the rows added since (snapshots arrive hourly), keeping the rows it already holds.
        import time as _t
        key = (sport, since)
        hit = _INDEX_MEMO.get(key)
        now = _t.time()
        if hit and now - hit[0] < INDEX_TTL:
            return dict(hit[1])
        if hit:
            try:
                out, top = _grow(dict(hit[1]), _pg_index(sport, since, after_id=hit[2]), hit[2])
                _INDEX_MEMO[key] = (now, out, top)
                return dict(out)
            except Exception:                                   # noqa: BLE001 -- fall back to a full read
                pass
        out, top = _grow({}, _pg_index(sport, since), -1)
        if key not in _INDEX_MEMO and len(_INDEX_MEMO) >= INDEX_MAX:
            _INDEX_MEMO.pop(min(_INDEX_MEMO, key=lambda k: _INDEX_MEMO[k][0]))
        _INDEX_MEMO[key] = (now, out, top)
        return dict(out)
    return _index(sport, since, db_path)


INDEX_TTL = 300.0
INDEX_MAX = 8
_INDEX_MEMO: Dict[tuple, tuple] = {}


def _grow(out: Dict, rows: List[Dict], top: int) -> tuple:
    """Adds rows (oldest first, each with its `id`, dropped here) to an index; a key that gains rows gets a new list,
    so a copy a caller already holds never changes under it. -> (index, highest id seen)."""
    fresh = set()
    for r in rows:
        rid = r.pop("id", None)
        if rid is not None and rid > top:
            top = rid
        k = (r["player"], r["market"])
        if k not in fresh:                                      # once per key: a new list (a copy if it had rows)
            out[k] = list(out.get(k, ()))
            fresh.add(k)
        out[k].append(r)
    return out, top


def _index(sport: str, since: Optional[str], db_path: Optional[str]) -> Dict[Tuple[str, str], List[Dict]]:
    db_path = db_path if db_path is not None else DB_PATH
    rows = _pg_index(sport, since) if USING_POSTGRES else _sqlite_index(db_path, sport, since)
    out: Dict[Tuple[str, str], List[Dict]] = {}
    for r in rows:
        out.setdefault((r["player"], r["market"]), []).append(r)
    return out
