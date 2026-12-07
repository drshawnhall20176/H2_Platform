"""
betlog.py — the proof layer's data store and analytics.
 
Records every bet, tracks Closing Line Value (CLV), settles results, and computes
calibration. This is what turns "I have a model" into "here's documented evidence it
beats the market."
 
STORAGE: SQLite at data/bets.db. Persists locally (where you'll log bets). On Streamlit
Community Cloud the filesystem is ephemeral, so for durable cloud storage swap the four
functions below the SCHEMA for a Postgres/Supabase backend — all SQL is isolated here,
so nothing else in the app changes.
 
CLV is the headline metric: did you get a better price than the line's CLOSE? It's the
best-known early predictor of long-term winning and shows up in weeks, not seasons.
"""
 
from __future__ import annotations
 
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
 
from odds_api import american_to_decimal
 
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "bets.db")
 
_SCHEMA = """
CREATE TABLE IF NOT EXISTS bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_placed  TEXT NOT NULL,
    slate_date TEXT,
    game       TEXT,
    player     TEXT,
    player_id  INTEGER,
    market     TEXT,
    side       TEXT,
    line       REAL,
    entry_odds INTEGER,
    model_prob REAL,
    stake      REAL,
    book       TEXT,
    close_odds INTEGER,
    result     TEXT,
    notes      TEXT,
    ticket     TEXT,
    sport      TEXT,
    trader     TEXT,
    is_real_bet INTEGER DEFAULT 1,
    cashed_out_amount REAL,
    entry_odds_source TEXT,
    suggested_stake REAL,
    category TEXT
);
"""
# is_real_bet: added directly on request, to distinguish real, placed wagers from tracking-only
# predictions logged purely to validate the model's own stated probabilities (e.g. "the model
# said this basket had a 42% average hit rate -- did it?"). Defaults to 1 (real bet) so every
# row logged before this column existed -- all of them genuinely were real, placed bets through
# Quick Log -- stays correctly categorized without a manual backfill. Tracking-only entries set
# this explicitly to 0. summary()/bet_pnl() already treat stake=0/None gracefully (0 profit, ROI
# None), so a tracking-only row with no real stake was already safe to log before this column
# existed -- this just makes the DISTINCTION explicit and queryable, rather than relying on
# "stake happens to be empty" as an implicit, easy-to-misread signal.
# player_id: added directly on request, for automated result settlement -- retro.py's existing,
# already-tested grade_play/get_player_results (the same machinery Retrospective/Media Room/
# Podcast Studio already use to grade the model's own picks against real results) matches by
# numeric player ID, not name, since name matching is genuinely fragile (accents, suffixes,
# nicknames, two players sharing a surname). A bet logged with only a text player name can't be
# reliably auto-matched to its real result; one logged with player_id can. Populated
# automatically by quick_log.py (every play it logs already carries PlayerId from build_best_
# bets), optional everywhere else (older bets, or ones logged manually via the Bet Log page
# itself, simply won't auto-settle until this is backfilled or entered by hand) -- same
# gradual-rollout posture as "trader" below, not a breaking requirement.
#
# trader: a real, deliberate first step toward future multi-user support, not multi-user support
# itself — there's no login system asking "who are you" yet (see sports.require_trading_access,
# a single shared password, not per-person identity), so nothing currently POPULATES this
# reliably. Added now specifically so a future real login system doesn't need a schema migration
# on top of everything else it'll need to build — the column already exists, even though nothing
# meaningfully fills it in yet. Optional on every call (add_bet/update_bet), same as every other
# field here.

_FIELDS = ["ts_placed", "slate_date", "game", "player", "player_id", "market", "side", "line",
           "entry_odds", "model_prob", "stake", "book", "close_odds", "result", "notes",
           "ticket", "sport", "trader", "is_real_bet", "cashed_out_amount", "entry_odds_source",
           "suggested_stake", "category"]

# suggested_stake: the stake the platform's own sizing (Edge Board's shaded quarter-Kelly) recommended
# at log time, stored ALONGSIDE `stake` (what was actually wagered) rather than instead of it -- so the
# record can show both "what the model said to bet" and "what was really bet", and how often the two
# matched (stake_adherence below). None when no sizing ran (manual entries, model-only pages).
#
# category: what KIND of bet this is, so a model-attribution question ("did the H2 model beat the
# close?") can be answered without parsing free-text notes. See CATEGORIES. A bet with no category
# (every row logged before this column existed) reads as uncategorized, never silently as "H2".
CATEGORIES = ["H2", "H2-beta", "OFF", "BOOST", "PARLAY", "LOTTO", "PICK6"]
CATEGORY_HELP = {
    "H2": "Sourced from an H2 model that's fully validated for this sport",
    "H2-beta": "Sourced from an H2 model the platform itself flags as not yet validated (NCAAF today)",
    "OFF": "Not from the model -- unmodeled sport or league (UFC, international hoops) or a gut play",
    "BOOST": "A sportsbook profit boost -- promo value, not model skill",
    "PARLAY": "Parlay or same-game parlay leg",
    "LOTTO": "Long-shot lotto slip",
    "PICK6": "DraftKings Pick6 / pick'em entry",
}
# Sports whose projection model the platform's own registry flags as unvalidated -- a bet sourced from
# one of these defaults to "H2-beta", not "H2" (see sports.py's NCAAF entry for the stated gap).
BETA_MODEL_SPORTS = {"NCAAF"}


def default_category(sport_key: Optional[str], from_model: bool = True) -> str:
    """Default category for a newly logged bet: model-sourced bets are "H2" (or "H2-beta" for a sport
    whose model is flagged unvalidated); anything not from the model is "OFF"."""
    if not from_model:
        return "OFF"
    return "H2-beta" if (sport_key or "").upper() in BETA_MODEL_SPORTS else "H2"
 
 
# ===========================================================================
# STORAGE — SQLite for local/dev, Postgres (Supabase) for durable cloud storage.
#
# Auto-selected: if a DATABASE_URL is configured (Streamlit secret or env var) we use
# Postgres, so bets survive reboots and redeploys. Otherwise SQLite at data/bets.db —
# which persists locally but is EPHEMERAL on Streamlit Cloud (wiped on every reboot).
# All SQL lives in this block; the public functions keep identical signatures, so no
# other file in the app changes regardless of which backend is active.
# ===========================================================================
def _database_url() -> Optional[str]:
    """Postgres/Supabase connection string, or None to use local SQLite. Checked in order:
    the DATABASE_URL environment variable, then a DATABASE_URL entry in Streamlit secrets."""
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
USING_POSTGRES = bool(_DATABASE_URL)        # True on the cloud once DATABASE_URL is set
 
 
# ---- SQLite backend (local development and the test suite) -----------------
@contextmanager
def _sqlite_conn(db_path: str = DB_PATH):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(_SCHEMA)
        cols = [r[1] for r in con.execute("PRAGMA table_info(bets)").fetchall()]
        if "ticket" not in cols:            # migrate DBs that predate the ticket column
            con.execute("ALTER TABLE bets ADD COLUMN ticket TEXT")
        if "sport" not in cols:             # migrate DBs that predate multi-sport
            con.execute("ALTER TABLE bets ADD COLUMN sport TEXT")
        if "trader" not in cols:            # migrate DBs that predate multi-user support
            con.execute("ALTER TABLE bets ADD COLUMN trader TEXT")
        if "player_id" not in cols:         # migrate DBs that predate automated result settlement
            con.execute("ALTER TABLE bets ADD COLUMN player_id INTEGER")
        if "is_real_bet" not in cols:       # migrate DBs that predate tracking-only predictions
            con.execute("ALTER TABLE bets ADD COLUMN is_real_bet INTEGER DEFAULT 1")
        if "cashed_out_amount" not in cols:  # migrate DBs that predate cash-out-vs-held tracking
            con.execute("ALTER TABLE bets ADD COLUMN cashed_out_amount REAL")
        if "entry_odds_source" not in cols:  # migrate DBs that predate real-price-vs-Fair-odds tracking
            con.execute("ALTER TABLE bets ADD COLUMN entry_odds_source TEXT")
        if "suggested_stake" not in cols:   # migrate DBs that predate stake-adherence tracking
            con.execute("ALTER TABLE bets ADD COLUMN suggested_stake REAL")
        if "category" not in cols:          # migrate DBs that predate bet categories
            con.execute("ALTER TABLE bets ADD COLUMN category TEXT")
        yield con
        con.commit()
    finally:
        con.close()
 
 
def _sqlite_add_bet(db_path, fields) -> int:
    vals = [fields.get(c) for c in _FIELDS]
    with _sqlite_conn(db_path) as con:
        cur = con.execute(
            f"INSERT INTO bets ({','.join(_FIELDS)}) VALUES ({','.join('?' * len(_FIELDS))})", vals)
        return int(cur.lastrowid)
 
 
def _sqlite_list(db_path) -> List[Dict]:
    with _sqlite_conn(db_path) as con:
        return [dict(r) for r in con.execute("SELECT * FROM bets ORDER BY id DESC").fetchall()]
 
 
def _sqlite_update(bet_id, db_path, fields) -> None:
    sets = ", ".join(f"{k}=?" for k in fields)
    with _sqlite_conn(db_path) as con:
        con.execute(f"UPDATE bets SET {sets} WHERE id=?", [*fields.values(), bet_id])
 
 
def _sqlite_delete(bet_id, db_path) -> None:
    with _sqlite_conn(db_path) as con:
        con.execute("DELETE FROM bets WHERE id=?", [bet_id])
 
 
# ---- Postgres / Supabase backend (durable cloud storage) ------------------
# Same columns and semantics as SQLite; differences are dialect only: BIGSERIAL id,
# %s placeholders, RETURNING id for the new row, and RealDictCursor for dict rows.
_PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS bets (
    id BIGSERIAL PRIMARY KEY,
    ts_placed  TEXT NOT NULL,
    slate_date TEXT, game TEXT, player TEXT, player_id INTEGER, market TEXT, side TEXT,
    line REAL, entry_odds INTEGER, model_prob REAL, stake REAL, book TEXT,
    close_odds INTEGER, result TEXT, notes TEXT, ticket TEXT, sport TEXT, trader TEXT,
    is_real_bet BOOLEAN DEFAULT TRUE, cashed_out_amount REAL, entry_odds_source TEXT,
    suggested_stake REAL, category TEXT
);
ALTER TABLE bets ADD COLUMN IF NOT EXISTS sport TEXT;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS trader TEXT;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS player_id INTEGER;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS is_real_bet BOOLEAN DEFAULT TRUE;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS cashed_out_amount REAL;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS entry_odds_source TEXT;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS suggested_stake REAL;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS category TEXT;
"""
_PG_COLUMNS = ("id", "ts_placed", "slate_date", "game", "player", "player_id", "market", "side", "line", "entry_odds",
               "model_prob", "stake", "book", "close_odds", "result", "notes", "ticket", "sport", "trader", "is_real_bet",
               "cashed_out_amount", "entry_odds_source", "suggested_stake", "category")
 
 
# Nov 17: every read used to open a fresh SSL connection (~0.4 s to Supabase) AND re-run this whole schema (a dozen
# CREATE / ALTER TABLE statements, each a round trip that also takes a table lock) -- ~10 round trips per read, so
# Today's ~40 reads took 30-60 s. Now the schema runs once per process and connections are kept in a small pool;
# a connection idle for a minute is checked before reuse and replaced if the server dropped it.
import threading as _threading
import time as _time

_PG_POOL: List = []                          # [(connection, last used)]
_PG_POOL_MAX = 6
_PG_POOL_LOCK = _threading.Lock()
_PG_SCHEMA_DONE = False
_PG_IDLE_CHECK = 60.0


def _pg_new_connection():
    import psycopg2                          # imported lazily so offline paths never need it
    dsn = _DATABASE_URL or ""
    try:
        # Try connecting with the full DSN first (works for most URL formats)
        kwargs = {} if "sslmode" in dsn else {"sslmode": "require"}
        return psycopg2.connect(dsn, **kwargs)
    except psycopg2.ProgrammingError:
        # psycopg2's DSN parser rejects special characters (!, @, etc.) in passwords
        # when passed as a URL string. Fall back to parsing the URL manually and
        # passing individual keyword arguments which don't go through the DSN parser.
        from urllib.parse import urlparse, unquote
        p = urlparse(dsn)
        return psycopg2.connect(
            host=p.hostname,
            port=p.port or 5432,
            dbname=(p.path or "/postgres").lstrip("/"),
            user=unquote(p.username or ""),
            password=unquote(p.password or ""),
            sslmode="require",
        )


def _pg_checkout():
    while True:
        with _PG_POOL_LOCK:
            item = _PG_POOL.pop() if _PG_POOL else None
        if item is None:
            return _pg_new_connection()
        con, last = item
        if con.closed:
            continue
        if _time.time() - last > _PG_IDLE_CHECK:
            try:
                with con.cursor() as cur:
                    cur.execute("SELECT 1")
                con.rollback()
            except Exception:                                   # noqa: BLE001 -- dropped by the server: replace it
                try:
                    con.close()
                except Exception:                               # noqa: BLE001
                    pass
                continue
        return con


def _pg_checkin(con, ok: bool) -> None:
    try:
        if con.closed:
            return
        if not ok:
            con.rollback()
        with _PG_POOL_LOCK:
            if len(_PG_POOL) < _PG_POOL_MAX:
                _PG_POOL.append((con, _time.time()))
                return
        con.close()
    except Exception:                                           # noqa: BLE001 -- a broken connection is dropped
        try:
            con.close()
        except Exception:                                       # noqa: BLE001
            pass


@contextmanager
def _pg_conn(read: bool = False):
    """A pooled connection. `read=True` (Nov 30, owner: "each page as fast as possible"): a plain read runs without a
    transaction -- psycopg2 otherwise sends BEGIN, the query and COMMIT as three round trips (~0.2 s for any read from
    the site); autocommit makes it one. Only for single-statement reads: nothing to roll back."""
    global _PG_SCHEMA_DONE
    con = _pg_checkout()
    ok = False
    try:
        if not _PG_SCHEMA_DONE:
            with con.cursor() as cur:
                # Nov 28: look before altering. ALTER TABLE takes the table's strongest lock even when the column is
                # already there, so every new process (each scheduled job) queued behind any open read of the bets
                # table -- the overnight "statement timeout" / dropped-connection failures. Now it alters only when a
                # column is actually missing.
                cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'bets'")
                have = {r[0] for r in cur.fetchall()}
                if not set(_PG_COLUMNS) <= have:
                    cur.execute(_PG_SCHEMA)
                    cur.execute("ALTER TABLE bets ADD COLUMN IF NOT EXISTS ticket TEXT")
            con.commit()
            _PG_SCHEMA_DONE = True
        if read:
            con.autocommit = True
            try:
                yield con
            finally:
                try:
                    con.autocommit = False
                except Exception:                               # noqa: BLE001 -- a broken connection: dropped below
                    con.close()
            ok = True
            return
        yield con
        con.commit()
        ok = True
    finally:
        _pg_checkin(con, ok)
 
 
def _pg_add_bet(fields) -> int:
    vals = [fields.get(c) for c in _FIELDS]
    ph = ",".join(["%s"] * len(_FIELDS))
    with _pg_conn() as con, con.cursor() as cur:
        cur.execute(f"INSERT INTO bets ({','.join(_FIELDS)}) VALUES ({ph}) RETURNING id", vals)
        return int(cur.fetchone()[0])
 
 
def _pg_list() -> List[Dict]:
    from psycopg2.extras import RealDictCursor
    with _pg_conn() as con, con.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT * FROM bets ORDER BY id DESC")
        return [dict(r) for r in cur.fetchall()]
 
 
def _pg_list_retry() -> List[Dict]:
    """Nov 28: a read is safe to retry -- a connection the server dropped (seen overnight: "SSL connection has been
    closed unexpectedly") gets one fresh try after a short pause instead of failing the whole job."""
    try:
        return _pg_list()
    except Exception as exc:                                    # noqa: BLE001
        if type(exc).__name__ not in ("OperationalError", "InterfaceError", "QueryCanceled"):
            raise
        _time.sleep(3)
        return _pg_list()


def _pg_update(bet_id, fields) -> None:
    sets = ", ".join(f"{k}=%s" for k in fields)
    with _pg_conn() as con, con.cursor() as cur:
        cur.execute(f"UPDATE bets SET {sets} WHERE id=%s", [*fields.values(), bet_id])
 
 
def _pg_delete(bet_id) -> None:
    with _pg_conn() as con, con.cursor() as cur:
        cur.execute("DELETE FROM bets WHERE id=%s", [bet_id])
 
 
# ---- public API — identical signatures, dispatches to the active backend ---
def add_bet(db_path: str = DB_PATH, **fields) -> int:
    fields.setdefault("ts_placed", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    # A REAL, CONFIRMED BUG caught by directly testing, not assumed: the INSERT statement below
    # (both backends) explicitly supplies a value for every column in _FIELDS, including None
    # for anything the caller didn't pass -- so the schema's own "DEFAULT TRUE" on is_real_bet
    # NEVER actually applies on insert; a caller (like the existing, unmodified quick_log.py)
    # that doesn't know about this new field would silently log every bet as is_real_bet=None,
    # not True. Defaulting it explicitly here, the same way ts_placed already is, protects every
    # caller -- present and future -- not just the ones updated to know about this field.
    fields.setdefault("is_real_bet", True)
    try:
        return _pg_add_bet(fields) if USING_POSTGRES else _sqlite_add_bet(db_path, fields)
    finally:
        _bets_changed()
 
 
def filter_bets_since(bets: List[Dict], since_date_str: Optional[str]) -> List[Dict]:
    """Bets placed on or after since_date_str (a "YYYY-MM-DD" string), by ts_placed. None (or
    falsy) since_date_str returns bets unchanged -- the explicit "no filter, show everything"
    case, not a special case to handle separately.

    ADDED DIRECTLY ON REQUEST, after a real, serious conversation about real money: without this,
    there was no way to check whether real logged results actually looked different after a
    specific platform change shipped -- every claim about an "improvement" was unverifiable
    against Track Record's own all-time-blended numbers. Extracted as its own testable function
    rather than left as inline view-script logic specifically so this can be covered by a real
    regression test, not just eyeballed on a live page.

    STRING COMPARISON, deliberately, not a datetime parse -- ts_placed is always written as a
    real ISO-8601 string (see the "ts_placed" default above: datetime.now(timezone.utc).
    isoformat()), and ISO-8601's own date-first ordering means simple string comparison sorts
    correctly without needing to parse either side into a datetime object first. A bet with no
    ts_placed at all (an edge case predating this field) is excluded, not incorrectly included --
    "no known placement date" can't honestly be said to be "on or after" anything."""
    if not since_date_str:
        return bets
    return [b for b in bets if (b.get("ts_placed") or "")[:10] >= since_date_str]


def same_team_recent_bets(team: str, bets: List[Dict], before_date: str,
                          lookback_days: int = 3) -> List[Dict]:
    """Every real, already-logged bet involving this same real team, from the real slate_date
    window just before before_date -- ADDED DIRECTLY ON REQUEST, a real, confirmed fix for a
    real, reported pattern: "If onky i put the under on red sox instead.of money line what a
    joke... I officially hate red sox fked me 2 days in a row." A real person took the Red Sox
    moneyline one real day, then their own real under the very next real day, on the same real
    team, with no new real signal driving the switch -- a real, catchable pattern with no way to
    see it coming before the second real bet was already placed.

    DELIBERATELY DOES NOT judge whether two real bets are "opposed" -- a moneyline vs. a game
    total vs. a player prop on the same real team aren't cleanly "for" or "against" each other
    the same way two moneylines on opposite real teams would be, and getting that judgment wrong
    across every real market combination this platform supports would be a worse, more
    misleading real feature than having none at all. Instead, surfaces the real, neutral fact --
    "you've also bet on this team recently" -- with every real detail (market, side, line, date)
    a real person needs to judge consistency themselves, the honest choice over a confident-but-
    possibly-wrong automated verdict.

    Matches by real team NAME appearing anywhere in the bet's own real "game" field (e.g. "New
    York Yankees @ Boston Red Sox") -- deliberately a plain, real substring check, not a fuzzy
    match, so a caller should pass the SAME real, full team name spelling this platform's own
    engines already use elsewhere (Team/home_name/away_name), not an abbreviation, to avoid a
    real false match (e.g. "Sox" alone would wrongly match both the Red Sox and the White Sox).

    before_date: the real slate_date of the NEW pick being considered -- only real bets strictly
    BEFORE this date are ever returned, never the pick itself or a later real one. lookback_days
    (default 3, a real, deliberately short window -- long enough to catch the exact real
    back-to-back pattern reported, short enough that a real bet from three weeks ago on the same
    team isn't treated as if it were still fresh, actionable context).

    Real bets with no real "game" or "slate_date" at all are honestly excluded, never guessed
    into (or out of) the window. Returns real bets sorted most-recent-first, exactly as logged --
    no re-shaping, so every real field (market, side, line, entry_odds, result) is still there
    for a caller to display in full."""
    if not team:
        return []
    try:
        cutoff = (datetime.strptime(before_date, "%Y-%m-%d") - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return []

    matches = [
        b for b in bets
        if team in (b.get("game") or "")
        and b.get("slate_date") and cutoff <= b["slate_date"] < before_date
    ]
    return sorted(matches, key=lambda b: b.get("slate_date") or "", reverse=True)



# Nov 30 (owner's live check: Bet Log 3.3-3.5 s on every visit): the page asked the database for the whole bet list
# six to eight times per load. The Postgres list is kept BETS_TTL seconds per process; every write through this module
# (add_bet / update_bet / delete_bet) empties it at once, so your own edits always show on the next run.
BETS_TTL = 15.0
_BETS_MEMO: Dict[str, tuple] = {}


def _bets_changed() -> None:
    _BETS_MEMO.clear()


def _pg_list_kept() -> List[Dict]:
    import time as _t
    hit = _BETS_MEMO.get("all")
    if hit and _t.time() - hit[0] < BETS_TTL:
        return [dict(r) for r in hit[1]]
    rows = _pg_list_retry()
    _BETS_MEMO["all"] = (_t.time(), rows)
    return [dict(r) for r in rows]


def list_bets(db_path: str = DB_PATH, settled: Optional[bool] = None,
              sport: Optional[str] = None, is_real_bet: Optional[bool] = None) -> List[Dict]:
    rows = _pg_list_kept() if USING_POSTGRES else _sqlite_list(db_path)
    if sport is not None:
        # Match the sport; treat legacy rows with no sport recorded as MLB (the original sport).
        rows = [b for b in rows if (b.get("sport") or "MLB") == sport]
    if settled is True:
        rows = [b for b in rows if b.get("result")]
    elif settled is False:
        rows = [b for b in rows if not b.get("result")]
    if is_real_bet is not None:
        # Handles SQLite's integer (1/0) and Postgres's native boolean representations alike,
        # and treats a genuinely missing value (a row that somehow predates even the migration's
        # own backfill) as a real bet -- the same "every bet logged before this feature existed
        # genuinely was real" reasoning the migration's own DEFAULT already applies.
        rows = [b for b in rows
               if bool(b.get("is_real_bet") if b.get("is_real_bet") is not None else True) == is_real_bet]
    return rows
 
 
def update_bet(bet_id: int, db_path: str = DB_PATH, **fields) -> None:
    fields = {k: v for k, v in fields.items() if k in _FIELDS}
    if not fields:
        return
    _bets_changed()
    try:
        if USING_POSTGRES:
            _pg_update(bet_id, fields)
        else:
            _sqlite_update(bet_id, db_path, fields)
    finally:
        _bets_changed()
 
 
def delete_bet(bet_id: int, db_path: str = DB_PATH) -> None:
    _bets_changed()
    try:
        if USING_POSTGRES:
            _pg_delete(bet_id)
        else:
            _sqlite_delete(bet_id, db_path)
    finally:
        _bets_changed()
 
 
# ===========================================================================
# ANALYTICS (pure functions over lists of bet dicts — fully testable offline)
# ===========================================================================
def bet_label(b: Dict) -> str:
    """One line naming a logged bet, for pickers."""
    line = "" if _missing(b.get("line")) else f" {float(b['line']):g}"
    odds = "" if _missing(b.get("entry_odds")) else f" @ {int(b['entry_odds']):+d}"
    who = b.get("player") or b.get("side") or ""
    return (f"#{b.get('id')} · {b.get('slate_date') or ''} · {who} {b.get('market') or ''}{line}{odds} · "
            f"{b.get('category') or 'uncategorized'}" + (f" · {b['game']}" if b.get("game") else ""))


RESULTS = ("", "win", "loss", "push", "void")     # "" = open (unsettled)


def fix_fields(bet: Dict, **typed) -> Tuple[Dict, List[str]]:
    """Nov 18: the Fix-a-bet box's typed values -> (fields that changed, problems). Blank clears model_prob / line."""
    out, errs = {}, []
    def num(name, s, kind):
        s = str(s or "").replace("$", "").replace("+", "").strip()
        if not s:
            return None
        try:
            return kind(float(s))
        except ValueError:
            errs.append(f"{name} must be a number.")
            return "bad"
    vals = {}
    if "category" in typed:
        vals["category"] = typed["category"] or None
    if "model_prob" in typed:
        mp = num("Model prob", typed["model_prob"], float)
        if mp not in (None, "bad") and not 0 < mp < 1:
            errs.append("Model prob must be between 0 and 1 (e.g. 0.51).")
        vals["model_prob"] = mp
    if "entry_odds" in typed:
        o = num("Entry odds", typed["entry_odds"], int)
        if o is None and _missing(bet.get("entry_odds")):
            pass                                                # Dec 7: a parlay leg carries no price of its own
        elif o is None or (o != "bad" and -100 < o < 100):
            errs.append("Entry odds must be American odds like -110 or +150.")
        else:
            vals["entry_odds"] = o
    if "line" in typed:
        vals["line"] = num("Line", typed["line"], float)
    if "stake" in typed:
        st_ = num("Stake", typed["stake"], float)
        if st_ is None or (st_ != "bad" and st_ < 0):
            errs.append("Stake must be $0 or more.")
        vals["stake"] = st_
    for k in ("side", "notes"):
        if k in typed:
            vals[k] = (typed[k] or "").strip() or None
    if "result" in typed:                                       # Dec 7 (owner): a result the grader got wrong
        r = str(typed["result"] or "").strip().lower()
        if r not in RESULTS:
            errs.append("Result must be win, loss, push, void or open.")
        vals["result"] = r or None
    if errs:
        return {}, errs
    for k, v in vals.items():
        old = bet.get(k)
        old = None if _missing(old) else old
        if isinstance(v, float) and old is not None:
            try:
                if abs(float(old) - v) < 1e-9:
                    continue
            except (TypeError, ValueError):
                pass
        if v != old:
            out[k] = v
    return out, []


def _missing(v) -> bool:
    """True for None or NaN (pandas silently turns None into NaN once it shares a numeric
    DataFrame column with real values -- see Bet Log's `pd.DataFrame(bets)` ledger/export path).
    NaN != NaN is a real, deliberate float property (not a typo) -- the standard NaN-detection
    idiom that doesn't require importing math/numpy just for this one check. Same pattern already
    used by _result() above for the same underlying reason (a DataFrame-passed row's missing
    cells arrive as NaN, not None)."""
    return v is None or (isinstance(v, float) and v != v)


def clv_pct(entry_odds, close_odds) -> Optional[float]:
    """Closing Line Value as a percent: how much better your price was than the close.

    (decimal_entry / decimal_close − 1) × 100. Positive = you beat the close.

    Returns None (not a fabricated number) when either odds value is missing. This used to check
    only `is None`, which a real production bug exposed: when a bet's close_odds hadn't been
    captured yet, the Bet Log Ledger table and CSV export (both of which build `pd.DataFrame
    (bets)` first) got the missing value back as NaN, not None -- `NaN is None` is False, so the
    old guard silently let it through into american_to_decimal(NaN), which hit ITS OWN 'invalid
    odds' safety fallback (decimal 1.0) and produced a wildly wrong, always-positive CLV% (e.g. a
    +252 entry price with no close showed a fabricated \"CLV% = 252.00\" instead of a blank cell)
    for every single bet still waiting on a closing line. Confirmed against a real CSV export
    where every affected row's bogus CLV% exactly equaled (american_to_decimal(entry_odds)-1)*100
    -- i.e. exactly what you get from dividing by the 1.0 sentinel. summary()/clv_series()/
    market_breakdown() were NOT affected -- they're called on the raw dict list from list_bets(),
    where SQL NULL comes back as real Python None (sqlite3 and psycopg2 both do this natively),
    so this specific leak only ever happened on the DataFrame-based Ledger/export path."""
    if _missing(entry_odds) or _missing(close_odds):
        return None
    de, dc = american_to_decimal(entry_odds), american_to_decimal(close_odds)
    if not close_is_same_line(de, dc):
        return None
    return round((de / dc - 1) * 100, 2)


# Nov 21 (owner, on "The proof" chart: "how would you rate the build"): ten bets carried a "closing line" that was a
# different line from the one bet -- an MLB strikeouts Over logged at -791 that "closed" at -123, a -354 at +100, a +195
# that "closed" at -265 (+114% CLV). They made a 40-bet stretch average -12% and put a fake +0.8 jump in the running
# average. A same-line close moves the implied chance a few points, rarely more than ten; a move over CLOSE_MAX_MOVE
# is a mismatched line (an alternate's price against the main line's, or a re-posted market), not closing-line value,
# and is left out of every CLV figure.
CLOSE_MAX_MOVE = 0.20


def close_is_same_line(dec_entry, dec_close) -> bool:
    try:
        return abs(1 / float(dec_entry) - 1 / float(dec_close)) <= CLOSE_MAX_MOVE
    except (TypeError, ValueError, ZeroDivisionError):
        return False

 
def _result(bet) -> str:
    """Normalized result string, robust to None, NaN (which pandas produces for empty cells
    when a DataFrame row is passed in), and non-string types from either backend."""
    r = bet.get("result")
    if r is None or (isinstance(r, float) and r != r):      # None or NaN
        return ""
    return str(r).strip().lower()
 
 
def _ticket(bet) -> str:
    """Normalized ticket tag, NaN/None-safe (empty string means an untagged single)."""
    t = bet.get("ticket")
    if t is None or (isinstance(t, float) and t != t):
        return ""
    return str(t).strip()


def _cashed_out_amount(bet):
    """Normalized cash-out amount, NaN/None-safe (same pattern as _result/_ticket) -- None means
    this bet was never cashed out (held to its natural result), not that the amount was zero."""
    v = bet.get("cashed_out_amount")
    if v is None or (isinstance(v, float) and v != v):       # None or NaN
        return None
    return float(v)


def _pnl_if_held(bet: Dict):
    """P&L this bet WOULD have realized had it been held to its real, graded result, ignoring
    any cash-out -- the counterfactual side of cash_out_vs_held's own comparison. Identical
    win/loss/push math to bet_pnl's own non-cash-out branch, just never short-circuited by a
    cash-out amount, so a cashed-out bet's own real eventual result can still be compared
    against what was actually taken."""
    result = _result(bet)
    stake = bet.get("stake") or 0.0
    odds = bet.get("entry_odds")
    paid = note_value(bet, "paid")                              # Nov 29: a Flex entry's actual payout
    if paid is not None and result in ("win", "loss"):
        return round(paid - stake, 2)
    if result == "win" and odds is not None:
        return round(stake * (american_to_decimal(odds) - 1), 2)
    if result == "loss":
        return round(-stake, 2)
    if result in ("push", "void"):
        return 0.0
    return None  # not yet graded


def bet_pnl(bet: Dict) -> Optional[float]:
    """Realized P&L for this bet. If it was cashed out early, that locked-in amount IS the real
    P&L (cashed_out_amount − stake) -- regardless of how the bet's legs eventually resolve,
    cashing out locks that number in. Otherwise, the normal win/loss/push math."""
    stake = bet.get("stake") or 0.0
    cashed_out = _cashed_out_amount(bet)
    if cashed_out is not None:
        return round(cashed_out - stake, 2)
    return _pnl_if_held(bet)


def cash_out_vs_held(bets):
    """For every bet with a real cash-out logged, compares the ACTUAL realized P&L (the
    cash-out amount) against what P&L WOULD have been had it been held to its real, graded
    result -- an honest, measured answer to something this platform's own community treats as
    a running item of debate ("cash outs are a win too, with some profit" -- is that actually
    true across many bets, or just true often enough to feel that way?), rather than leaving it
    as an unmeasured feeling.

    Only includes cashed-out bets whose underlying legs have SINCE been graded to a real
    win/loss/push (_pnl_if_held returns non-None) -- comparing against a still-pending
    counterfactual isn't a real comparison yet, same "don't compare against ungraded results"
    discipline bet_pnl's own unsettled-bet return already follows.

    Returns {"rows": [...], "n", "total_actual_pnl", "total_held_pnl",
    "net_value_of_cashing_out"} -- the last one POSITIVE means cashing out has net cost money
    versus holding across these bets; NEGATIVE means cashing out has net saved money. Framed
    this way (not "which strategy wins") because the honest answer is almost certainly "it
    depends per bet" -- this gives the real aggregate, not a verdict."""
    rows = []
    for b in bets:
        cashed_out = _cashed_out_amount(b)
        stake = b.get("stake") or 0.0
        if cashed_out is None:
            continue
        held_pnl = _pnl_if_held(b)
        if held_pnl is None:
            continue   # legs not graded yet -- no real comparison possible
        actual_pnl = round(cashed_out - stake, 2)
        rows.append({
            "ts_placed": b.get("ts_placed"), "game": b.get("game"), "player": b.get("player"),
            "market": b.get("market"), "stake": stake, "cashed_out_amount": cashed_out,
            "actual_pnl": actual_pnl, "held_pnl": held_pnl,
            "difference": round(held_pnl - actual_pnl, 2),
            "final_result": _result(b),
        })
    total_actual = round(sum(r["actual_pnl"] for r in rows), 2)
    total_held = round(sum(r["held_pnl"] for r in rows), 2)
    return {
        "rows": rows, "n": len(rows),
        "total_actual_pnl": total_actual, "total_held_pnl": total_held,
        "net_value_of_cashing_out": round(total_actual - total_held, 2),
    }
 
 
# ---------------------------------------------------------------------------
# PARLAY TICKETS (Oct 31) -- a same-game parlay is ONE bet: one stake, one total price, one payout.
# Stored as a ticket "header" row (market PARLAY_MARKET, stake + total odds) plus one row per leg under the
# same ticket name with stake 0 and no price. The legs carry each pick's own result (what the Scorecard,
# calibration and market breakdowns learn from); the header carries the money. Tickets logged before this
# (legs only, each with the full stake) keep their old accounting -- nothing about them changes.
# ---------------------------------------------------------------------------
PARLAY_MARKET = "Parlay"


def is_parlay_header(bet: Dict) -> bool:
    return (bet.get("market") or "") == PARLAY_MARKET and bool(_ticket(bet))


def headed_tickets(bets: List[Dict]) -> set:
    """Ticket names that have a header row (logged as one parlay)."""
    return {_ticket(b) for b in bets if is_parlay_header(b)}


def is_parlay_leg(bet: Dict, headed: Optional[set] = None) -> bool:
    """A leg of a parlay that was logged as one ticket (its money lives on the header row)."""
    return (not is_parlay_header(bet)) and bool(_ticket(bet)) and _ticket(bet) in (headed or set())


def money_bets(bets: List[Dict]) -> List[Dict]:
    """The rows that carry money: singles, parlay headers, and legacy ticket legs. Legs of a headed ticket are
    left out -- counting them too would book a 6-leg parlay as 6 bets."""
    headed = headed_tickets(bets)
    return [b for b in bets if not is_parlay_leg(b, headed)]


def _pick_key(b: Dict):
    return (str(b.get("slate_date") or "")[:10], b.get("player"), b.get("market"), b.get("side"), b.get("line"))


def dedupe_picks(bets: List[Dict]) -> List[Dict]:
    """Nov 15: one pick played as a single AND as a parlay leg is still one pick. Drops a parlay leg when the same
    pick (day, player, market, side, line) is also logged as a single, so hit rates and per-market records count it
    once. Money is unaffected (legs carry none)."""
    singles = {_pick_key(b) for b in bets if not _ticket(b) and not is_parlay_header(b) and b.get("player")}
    return [b for b in bets if not (_ticket(b) and not is_parlay_header(b) and b.get("player")
                                    and _pick_key(b) in singles)]


def pick_bets(bets: List[Dict]) -> List[Dict]:
    """The rows that are picks (for calibration / hit rates): everything except parlay headers, each pick once."""
    return dedupe_picks([b for b in bets if not is_parlay_header(b)])


def payout(stake: float, american: int) -> float:
    """Total returned on a win (stake included): $20 at +1200 -> $260."""
    return round(stake * american_to_decimal(american), 2)


def ticket_result(legs: List[Dict]) -> Optional[str]:
    """A parlay's result from its legs: any loss -> loss; every leg settled with at least one win and the rest
    win/push/void -> win (books reprice a voided leg, so check the payout); all push/void -> void; else None
    (still open)."""
    res = [_result(b) for b in legs]
    if not res:
        return None
    if "loss" in res:
        return "loss"
    if "" in res:
        return None
    return "win" if "win" in res else "void"


def note_value(bet: Dict, key: str) -> Optional[float]:
    """A number stored in a bet's notes as key=value (comma-separated), else None."""
    for part in str(bet.get("notes") or "").split(","):
        k, _, v = part.strip().partition("=")
        if k == key and v:
            try:
                return float(v)
            except ValueError:
                return None
    return None


def flex_table(bet: Dict) -> Optional[Dict[int, float]]:
    """A Flex pick'em header's payout table from its notes ("flex=6:25|5:2|4:0.4"), else None."""
    for part in str(bet.get("notes") or "").split(","):
        k, _, v = part.strip().partition("=")
        if k == "flex" and v:
            try:
                return {int(a): float(m) for a, m in (x.split(":") for x in v.split("|") if x)}
            except ValueError:
                return None
    return None


def flex_note(table: Dict[int, float]) -> str:
    return "flex=" + "|".join(f"{k}:{v:g}" for k, v in sorted(table.items(), reverse=True))


def flex_settlement(header: Dict, legs: List[Dict]) -> Optional[Dict]:
    """Nov 29 (owner: Flex entries): a Flex entry pays by how many picks hit, not all-or-nothing. {"result",
    "paid"} once every leg is settled; None while any is open, or when a leg was voided (the app re-sizes the entry,
    so a person settles it)."""
    table = flex_table(header)
    res = [_result(b) for b in legs]
    if table is None or not res or "" in res:
        return None
    if any(r in ("void", "push") for r in res):
        return None
    hits = sum(r == "win" for r in res)
    paid = round(float(header.get("stake") or 0.0) * float(table.get(hits, 0.0)), 2)
    return {"result": "win" if paid > float(header.get("stake") or 0.0) else "loss", "paid": paid, "hits": hits}


def ticket_settlements(bets: List[Dict]) -> List[Dict]:
    """[{"id", "ticket", "result", "fields"}] for open parlay headers whose legs now decide them. `fields` is what
    to write (result, plus a paid= note for a Flex entry): update_bet(t["id"], **t["fields"])."""
    by = group_tickets(bets)
    out = []
    for b in bets:
        if not is_parlay_header(b) or _result(b):
            continue
        legs = [x for x in by.get(_ticket(b), []) if not is_parlay_header(x)]
        if flex_table(b) is not None:
            f = flex_settlement(b, legs)
            if f:
                notes = ",".join(x for x in (str(b.get("notes") or ""), f"paid={f['paid']:g}") if x)
                out.append({"id": b.get("id"), "ticket": _ticket(b), "result": f["result"],
                            "fields": {"result": f["result"], "notes": notes}})
            continue
        r = ticket_result(legs)
        if r:
            out.append({"id": b.get("id"), "ticket": _ticket(b), "result": r, "fields": {"result": r}})
    return out


def log_parlay_ticket(ticket: str, legs: List[Dict], total_odds: int, stake: float, slate_date: str,
                      sport: str, book: Optional[str] = None, game: Optional[str] = None,
                      notes: Optional[str] = None, existing: Optional[List[Dict]] = None,
                      db_path: str = DB_PATH) -> Dict:
    """Log one parlay: a header row with the stake and total odds, plus each leg (stake 0, no price).
    `legs`: [{"player", "market", "side", "line", "game"?, "model_prob"?}]. `existing`: legs already in the Bet
    Log under this ticket name (logged the old way) -- they're converted to legs (stake 0, no price) instead of
    being logged again. Returns {"header_id", "leg_ids", "converted"}."""
    ticket = (ticket or "").strip()
    if not ticket:
        raise ValueError("A parlay needs a ticket name.")
    games = {(l.get("game") or game) for l in legs if (l.get("game") or game)}
    header_game = game or (next(iter(games)) if len(games) == 1 else "Multiple games")
    n = len(legs) + len(existing or [])
    hid = add_bet(db_path, slate_date=slate_date, game=header_game, player=None, market=PARLAY_MARKET,
                  side=f"{n}-leg parlay", line=None, entry_odds=int(total_odds), model_prob=None,
                  stake=float(stake), book=book, notes=notes, ticket=ticket, sport=sport,
                  entry_odds_source="manual")
    ids = []
    for l in legs:
        # Nov 4: a leg's own price, when known, rides in its notes (leg_price=-219) so a strategy can be judged leg by
        # leg -- the leg still carries no stake or entry price, so it can never be counted as a bet.
        # Nov 8: and its own note (a game link "gl:NCAAF:<id>" from Today's best / log-plays) so the leg can settle itself
        leg_notes = ",".join(x for x in (notes, l.get("note"), None if l.get("price") is None
                                         else f"leg_price={int(float(l['price']))}") if x) or None
        ids.append(add_bet(db_path, slate_date=slate_date, game=l.get("game") or game, player=l.get("player"),
                           market=l.get("market"), side=l.get("side") or "Over", line=l.get("line"),
                           entry_odds=None, model_prob=l.get("model_prob"), stake=0.0, book=book,
                           # Nov 29: a pick'em entry mixes sports -- each leg settles under its own
                           notes=leg_notes, ticket=ticket, sport=l.get("sport") or sport))
    conv = []
    for b in existing or []:
        update_bet(int(b["id"]), db_path, stake=0.0, entry_odds=None)
        conv.append(int(b["id"]))
    return {"header_id": hid, "leg_ids": ids, "converted": conv}


def leg_price(bet: Dict) -> Optional[int]:
    """The price stored on a parlay leg's notes (leg_price=...), else None."""
    for part in str(bet.get("notes") or "").split(","):
        if part.strip().startswith("leg_price="):
            try:
                return int(float(part.strip().split("=", 1)[1]))
            except ValueError:
                return None
    return None


# Nov 18: game-line markets whose side is a team, not Over/Under. A leg in one of these takes the team name as its
# side ("| Spread | Aris | -9.5 | Le Mans @ Aris"); Totals stay Over/Under. A moneyline leg may leave the line blank.
TEAM_SIDE_MARKETS = {"moneyline", "ml", "spread", "alt spread", "alternate spread", "spread alternate", "run line",
                     "puck line", "handicap", "asian handicap", "point spread"}


def parse_leg_lines(text: str, default_game: Optional[str] = None) -> Tuple[List[Dict], List[str]]:
    """One leg per line: "Player | Market | Over | 6.5" (an optional 5th field is the game). Game-line legs leave the
    player blank and name the team as the side: "| Spread | Aris | -9.5 | Le Mans @ Aris", "| Moneyline | Maxima Roma
    | | Maxima Roma @ U-BT Cluj-Napoca". Returns (legs, problems) -- a line that can't be read is reported, never
    guessed."""
    legs, bad = [], []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 4:
            bad.append(f"“{line}” — needs Player | Market | Side | Line")
            continue
        market = parts[1]
        team_market = market.strip().lower() in TEAM_SIDE_MARKETS
        line_txt = parts[3]
        if team_market and market.strip().lower() in ("moneyline", "ml") and line_txt.lower() in ("", "ml", "pk", "pick"):
            val = 0.0
        else:
            try:
                val = float(line_txt.replace("+", ""))
            except ValueError:
                bad.append(f"“{line}” — the line “{line_txt}” isn't a number")
                continue
        if team_market:
            side = parts[2].strip()
            if not side:
                bad.append(f"“{line}” — name the team you took as the side")
                continue
            if side.lower() in ("over", "under"):
                bad.append(f"“{line}” — a {market} leg's side is a team; Over/Under belongs to a Total")
                continue
        else:
            side = parts[2].strip().capitalize()
            if side not in ("Over", "Under", "Yes", "No"):
                bad.append(f"“{line}” — side should be Over or Under (for a moneyline or spread leg, use the market "
                           "name Moneyline or Spread and the team as the side)")
                continue
        legs.append({"player": parts[0] or None, "market": market, "side": side, "line": val,
                     "game": (parts[4] if len(parts) > 4 and parts[4] else default_game)})
    return legs, bad


def _beat_pct(bets: List[Dict]) -> Optional[float]:
    """Dec 2: the one beat-the-close rule (clv.price_mark: the close 1+ point of implied chance past your price), over
    the bets whose price moved -- the same rule and denominator every model page uses. Percent, or None."""
    import clv as CLV
    r = CLV.beat_rate(CLV.price_mark(b.get("entry_odds"), b.get("close_odds")) for b in bets)
    return None if r is None else r * 100


def summary(bets: List[Dict]) -> Dict:
    bets = money_bets(bets)
    settled = [b for b in bets if _result(b) in ("win", "loss")]
    wins = sum(1 for b in settled if _result(b) == "win")
    losses = sum(1 for b in settled if _result(b) == "loss")
    staked = sum(b.get("stake") or 0.0 for b in settled)
    profit = sum(bet_pnl(b) or 0.0 for b in settled)
    roi = (profit / staked * 100) if staked > 0 else None
 
    clvs = [clv_pct(b.get("entry_odds"), b.get("close_odds")) for b in bets]
    clvs = [c for c in clvs if c is not None]
    avg_clv = (sum(clvs) / len(clvs)) if clvs else None
    beat = _beat_pct(bets)
 
    return {
        "n": len(bets), "settled": len(settled), "wins": wins, "losses": losses,
        "open": len(bets) - len(settled),
        "staked": round(staked, 2), "profit": round(profit, 2),
        "roi": round(roi, 2) if roi is not None else None,
        "clv_n": len(clvs),
        "avg_clv": round(avg_clv, 2) if avg_clv is not None else None,
        "beat_close_rate": round(beat, 1) if beat is not None else None,
    }


def model_split(bets: List[Dict]) -> Dict[str, Dict]:
    """Nov 24 (owner: "I am still trying to get my mind in the frame of sticking with what the model called out"):
    the record split by whether the model backed the bet -- a model chance of 50%+ on the side bet ("with") -- or
    not ("own": no model chance, or the model leaned the other way). The discipline scorecard tools like Action
    Network's tracker show; here it answers "did my own calls help or hurt?"."""
    def _p(b):
        try:
            return float(b.get("model_prob"))
        except (TypeError, ValueError):
            return None
    # Nov 24 (owner): three groups. "with": a tested pick (model chance 50%+), a 💰 Money pick, or a 🧪 close-gap test
    # bet; "lean": an Info-only lean ticked from a board (logged with the "lean" note); "own": everything else. A
    # board bet logged before the notes existed (no chance, category H2) counts as with the model.
    groups = {"with": [], "lean": [], "own": []}
    for b in bets:
        groups[model_group(b)].append(b)
    return {k: summary(v) for k, v in groups.items()}


def model_group(b: Dict) -> str:
    """Nov 25 (owner: "why does my coach say 10 out of 10 picks yesterday had no model support"): one bet's group --
    "with" (a tested pick at 50%+, a 💰 Money pick, a 🧪 close-gap test bet, or a board bet logged before the notes
    existed), "lean" (an Info-only lean ticked from a board) or "own". The Bet Log's split and My Coach both use it, so
    they never disagree."""
    try:
        p = float(b.get("model_prob"))
    except (TypeError, ValueError):
        p = None
    t = {x.strip() for x in str(b.get("notes") or "").split(",") if x.strip()}
    # Nov 25 (owner: long shots the model priced as value showed as "no model support"): the model backs a bet when
    # its chance clears what the PRICE needs to break even -- 50% only for an even-money bet
    if p is not None and p >= _break_even(b.get("entry_odds")):
        return "with"
    if t & {"close-gap-test", "money-pick"}:
        return "with"
    if "lean" in t:
        return "lean"
    if p is None and str(b.get("category") or "") in ("H2", "H2-beta"):
        return "with"
    return "own"


# "book" = captured from a sportsbook feed; "manual" = the price the owner typed from the book's own screen (Edge
# Board's Model Board logger, Position Matchups' Player props). Both are real, independently-sourced prices; only
# "model_fair" (the model's own fair price) is excluded from CLV.
REAL_PRICE_SOURCES = ("book", "manual")


def real_price_clv_summary(bets: List[Dict]) -> Dict:
    """CLV computed ONLY on bets with a genuinely captured real book price (entry_odds_source ==
    "book") -- the actual, trustworthy answer to "are we beating the closing line," as opposed
    to summary()'s own all-inclusive avg_clv, which (before entry_odds_source existed) could
    include bets whose entry_odds was really just the model's own Fair price re-derived from
    model_prob -- comparing a bet's own stated belief against where the market closed, not "did
    we get a good price." Confirmed as a real, non-hypothetical gap: a live bet log export
    showed every single tracked bet's "priced edge" under 0.1 percentage points versus its own
    model_prob, a tautology rather than a real edge, because entry_odds and model_prob were
    never independent numbers for any bet logged before this fix.

    Kept as its OWN function rather than a filter flag on summary() specifically because record/
    profit/ROI don't need this same restriction (a real $ result is a real $ result regardless of
    how entry_odds was sourced) -- only CLV does, since CLV's whole meaning depends on entry_odds
    being a real, independently-captured price.

    Returns {"n_real_price", "n_total", "avg_clv", "beat_close_rate"} -- n_real_price will be a
    small fraction of n_total for a while after this fix ships, growing over time as more bets
    get logged with real captured prices going forward. That's expected, not a bug: pre-existing
    bets never had a real price to begin with, and there's no way to retroactively invent one."""
    real_price_bets = [b for b in bets if b.get("entry_odds_source") in REAL_PRICE_SOURCES]
    clvs = [clv_pct(b.get("entry_odds"), b.get("close_odds")) for b in real_price_bets]
    clvs = [c for c in clvs if c is not None]
    avg_clv = (sum(clvs) / len(clvs)) if clvs else None
    beat = _beat_pct(real_price_bets)
    return {
        "n_real_price": len(real_price_bets), "n_total": len(bets), "clv_n": len(clvs),
        "n_book": sum(1 for b in real_price_bets if b.get("entry_odds_source") == "book"),
        "n_manual": sum(1 for b in real_price_bets if b.get("entry_odds_source") == "manual"),
        "avg_clv": round(avg_clv, 2) if avg_clv is not None else None,
        "beat_close_rate": round(beat, 1) if beat is not None else None,
    }


def filter_by_category(bets: List[Dict], categories) -> List[Dict]:
    """Bets whose category is in `categories` (a str or an iterable of str). Uncategorized bets
    (category None/blank -- everything logged before the column existed) match only the
    pseudo-category "Uncategorized", never a real one, so old rows can't leak into an "H2" view."""
    if isinstance(categories, str):
        categories = [categories]
    wanted = set(categories)
    out = []
    for b in bets:
        cat = b.get("category")
        cat = cat if isinstance(cat, str) and cat.strip() else "Uncategorized"
        if cat in wanted:
            out.append(b)
    return out


def stake_adherence(bets: List[Dict], rel_tol: float = 0.10, abs_tol: float = 0.50) -> Dict:
    """How often the stake actually wagered matched the platform's suggested stake.

    A bet "followed sizing" when |stake - suggested_stake| <= max(abs_tol, rel_tol * suggested) --
    i.e. within 10% or 50 cents by default, so rounding $4.37 to $4.50 still counts as following
    it. Only bets with BOTH a real stake and a suggested stake are judged; everything else is
    reported as not measurable rather than guessed at.

    Returns {"n_measured", "n_followed", "rate", "n_over", "n_under"} -- rate in percent or None."""
    measured = followed = over = under = 0
    for b in bets:
        s, sug = b.get("stake"), b.get("suggested_stake")
        if _missing(s) or _missing(sug):
            continue
        s, sug = float(s), float(sug)
        measured += 1
        if abs(s - sug) <= max(abs_tol, rel_tol * sug):
            followed += 1
        elif s > sug:
            over += 1
        else:
            under += 1
    return {"n_measured": measured, "n_followed": followed,
            "rate": round(followed / measured * 100, 1) if measured else None,
            "n_over": over, "n_under": under}


def calibration(bets: List[Dict], n_bins: int = 5) -> List[Dict]:
    """Bucket settled bets by model probability and compare predicted vs actual hit rate.
 
    Returns non-empty buckets: {lo, hi, predicted (mean model prob), actual (win rate), n}.
    Well-calibrated -> predicted ≈ actual in every bucket."""
    settled = [b for b in pick_bets(bets)
               if _result(b) in ("win", "loss") and b.get("model_prob") is not None]
    if not settled:
        return []
    width = 1.0 / n_bins
    out = []
    for i in range(n_bins):
        lo, hi = i * width, (i + 1) * width
        # include 1.0 in the top bucket
        grp = [b for b in settled if (lo <= b["model_prob"] < hi) or (i == n_bins - 1 and b["model_prob"] == 1.0)]
        if not grp:
            continue
        predicted = sum(b["model_prob"] for b in grp) / len(grp)
        actual = sum(1 for b in grp if _result(b) == "win") / len(grp)
        out.append({"lo": round(lo, 2), "hi": round(hi, 2),
                    "predicted": round(predicted, 3), "actual": round(actual, 3), "n": len(grp)})
    return out
 
 
# ===========================================================================
# PARLAYS — group legs by ticket; compare the parlay to the same money bet straight
# ===========================================================================
def market_breakdown(bets: List[Dict]) -> List[Dict]:
    """Per-market performance for the track-record page: sample, record, hit rate, and avg CLV.
    Avg CLV per market is the most honest 'where do we actually have an edge' signal — it's
    forward-looking and doesn't need the settled sample to be large. Sorted best CLV first."""
    from collections import defaultdict
    groups: Dict[str, List[Dict]] = defaultdict(list)
    for b in dedupe_picks(list(bets)):                  # Nov 15: a pick in a single and a parlay counts once
        groups[b.get("market") or "Unknown"].append(b)
 
    out = []
    for market, rows in groups.items():
        settled = [b for b in rows if _result(b) in ("win", "loss")]
        wins = sum(1 for b in settled if _result(b) == "win")
        clvs = [clv_pct(b.get("entry_odds"), b.get("close_odds")) for b in rows]
        clvs = [c for c in clvs if c is not None]
        out.append({
            "market": market,
            "bets": len(rows),
            "settled": len(settled),
            "wins": wins,
            "losses": len(settled) - wins,
            "hit_rate": (wins / len(settled)) if settled else None,
            "avg_clv": (sum(clvs) / len(clvs)) if clvs else None,
            "clv_n": len(clvs),
        })
    out.sort(key=lambda r: (r["avg_clv"] is not None, r["avg_clv"] if r["avg_clv"] is not None else -1e9),
             reverse=True)
    return out
 
 
def money_by_market(bets: List[Dict]) -> List[Dict]:
    """Nov 29 (grades: the Model Dashboard showed hit rates only, and a 60% hit rate at -200 still loses money): staked,
    profit and ROI per market from summary(), biggest profit first, plus an "All markets" total row last."""
    from collections import defaultdict
    groups: Dict[str, List[Dict]] = defaultdict(list)
    for b in bets:
        groups[b.get("market") or "Unknown"].append(b)
    out = []
    for market, rows in groups.items():
        s = summary(rows)
        if s["settled"]:
            out.append({"market": market, **s})
    out.sort(key=lambda r: -r["profit"])
    if out:
        out.append({"market": "All markets", **summary(list(bets))})
    return out


def clv_series(bets: List[Dict]) -> List[Dict]:
    """Chronological cumulative-average CLV — the equity-curve-style proof line. Only bets with
    a closing line count. Returns [{n, clv, cum_avg}] in the order the bets were placed."""
    rows = sorted([b for b in bets if clv_pct(b.get("entry_odds"), b.get("close_odds")) is not None],
                  key=lambda b: b.get("ts_placed") or "")
    series, run = [], 0.0
    for i, b in enumerate(rows, 1):
        c = clv_pct(b.get("entry_odds"), b.get("close_odds"))
        run += c
        series.append({"n": i, "clv": round(c, 2), "cum_avg": round(run / i, 2)})
    return series
 
 
def _dec_to_american(d: Optional[float]) -> Optional[int]:
    if not d or d <= 1:
        return None
    return int(round((d - 1) * 100)) if d >= 2 else int(round(-100 / (d - 1)))
 
 
def parlay_decimal(legs: List[Dict]) -> Optional[float]:
    """Combined decimal odds of a parlay = product of each leg's decimal odds."""
    d = 1.0
    for b in legs:
        if b.get("entry_odds") is None:
            return None
        d *= american_to_decimal(b["entry_odds"])
    return d
 
 
def parlay_status(legs: List[Dict]) -> str:
    """'win' only if every leg won; 'loss' if any leg lost; else 'pending'."""
    res = [_result(b) for b in legs]
    if any(r == "loss" for r in res):
        return "loss"
    if legs and all(r == "win" for r in res):
        return "win"
    return "pending"
 
 
def group_tickets(bets: List[Dict]) -> Dict[str, List[Dict]]:
    """Bucket bets by their ticket tag. Untagged bets (singles) are ignored here."""
    out: Dict[str, List[Dict]] = {}
    for b in bets:
        t = _ticket(b)
        if t:
            out.setdefault(t, []).append(b)
    return out
 
 
def leg_price(b: Dict) -> Optional[float]:
    """A parlay leg's own price: its entry_odds, else the 'leg_price=' the logger saved in its notes (Nov 10). NaN is
    no price."""
    for v in (b.get("entry_odds"),):
        try:
            f = float(v)
            if f == f and f != 0:
                return f
        except (TypeError, ValueError):
            pass
    import re
    m = re.search(r"leg_price=([+-]?\d+(?:\.\d+)?)", str(b.get("notes") or ""))
    return float(m.group(1)) if m else None


def compare_parlay_vs_singles(legs: List[Dict], parlay_stake: float,
                              prices: Optional[Dict] = None) -> Optional[Dict]:
    """The teaching tool: parlay outcome vs the SAME total money bet as straight singles.
 
    Apples-to-apples on risk — parlay_stake on the ticket vs parlay_stake split evenly
    across the legs as singles. Returns P&L for each path and the difference."""
    header = next((b for b in legs if is_parlay_header(b)), None)
    legs = [b for b in legs if not is_parlay_header(b)]
    n = len(legs)
    if header is not None:                       # logged as one ticket: its real price and stake
        parlay_stake = float(header.get("stake") or parlay_stake or 0.0)
    if n == 0 or not parlay_stake or parlay_stake <= 0:
        return None

    if header is not None and header.get("entry_odds") is not None:
        pdec = american_to_decimal(header["entry_odds"])
        status = _result(header) or (ticket_result(legs) or "pending")
        status = "pending" if status not in ("win", "loss", "push", "void") else status
    else:
        pdec = parlay_decimal(legs)
        status = parlay_status(legs)
    if status == "win" and pdec is not None:
        parlay_pnl = round(parlay_stake * (pdec - 1), 2)
    elif status == "loss":
        parlay_pnl = round(-parlay_stake, 2)
    elif status in ("push", "void"):
        parlay_pnl = 0.0
    else:
        parlay_pnl = None  # not fully settled yet
 
    per = parlay_stake / n
    singles_pnl, settled = 0.0, 0
    leg_detail = []
    for b in legs:
        price = (prices or {}).get(b.get("id"))
        price = price if price is not None else leg_price(b)
        # a losing (or pushed) leg needs no price; only a winner does
        pnl = bet_pnl({**b, "stake": per, "entry_odds": price}) \
            if price is not None or _result(b) in ("loss", "push", "void") else None
        if pnl is not None and pnl != pnl:                      # NaN -> unknown, never "$+nan"
            pnl = None
        leg_detail.append({"id": b.get("id"), "player": b.get("player"), "market": b.get("market"),
                           "side": b.get("side"), "line": b.get("line"),
                           "entry_odds": price, "result": b.get("result"),
                           "pnl": pnl})
        if pnl is not None:
            singles_pnl += pnl
            settled += 1
    singles_total = round(singles_pnl, 2) if settled == n else None
 
    return {
        "n": n, "parlay_decimal": round(pdec, 2) if pdec else None,
        "parlay_american": _dec_to_american(pdec), "status": status,
        "parlay_stake": round(parlay_stake, 2), "per_leg_stake": round(per, 2),
        "parlay_pnl": parlay_pnl, "singles_pnl": singles_total,
        "difference": (round(singles_total - parlay_pnl, 2)
                       if (singles_total is not None and parlay_pnl is not None) else None),
        "legs": leg_detail,
    }


def _break_even(odds) -> float:
    """The win rate an American price needs to break even (0.5 when there's no price)."""
    try:
        a = float(odds)
    except (TypeError, ValueError):
        return 0.5
    if a == 0:
        return 0.5
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)
