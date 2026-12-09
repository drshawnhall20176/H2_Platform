"""
model_store.py — what the model said at kickoff, and the adjustments the owner approved (Oct 30).

Two tables, in the same database as the Bet Log (Postgres when DATABASE_URL is set, else SQLite at data/model.db):

  prop_snapshots  every priced props row the platform showed before a game started -- projection, the volume behind
                  it, the line, the side, the chance, cushion, Use tag, price, flags. One row per (sport, date, game,
                  player, market); later views before kickoff overwrite earlier ones, so the snapshot is the LAST read
                  before the game. The Postgame Review grades these against the box score.
  model_tuning    adjustments approved on the Postgame Review page: a multiplier on one market's projections
                  (optionally one slot) for one sport. The props models read them through model_tuning.factor.

Every function fails soft: a database that can't be reached never breaks a page.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "model.db")

SNAP_COLS = ["sport", "slate_date", "game", "team", "opp", "player", "player_id", "market", "slot", "grp",
             "projection", "proj_opp", "line", "side", "chance", "cushion", "use_tag", "price", "book", "ev",
             "lean", "gap", "flags", "kickoff", "ts", "source", "p_model", "p_market", "over_price", "under_price", "projection_raw"]
# Nov 2: p_model / p_market (both P(over)) and both prices are stored so the weekly tuning report can fit how much
# the model should count against the books' line, per market (blend_weights).
_SNAP_ADDED = ("p_model", "p_market", "over_price", "under_price", "projection_raw")
# Dec 9 (owner): the model's projection BEFORE the shrink toward the line (props_engine.shrink_to_line) is saved too --
# without it the Dec 26 refit of the shrink would only see already-shrunk numbers. Same as projection where no shrink.
# Nov 18: a prop's row was overwritten on every save, so only the last pre-game view survived -- what a tag said at
# 10am (when you'd bet it) and the price then were lost, and closing-line value couldn't be measured. Two snapshots
# of the row are now kept beside the latest: the FIRST time the prop was read ("first_") and the first time it
# carried a bet tag ("bet_": Single / Parlay / Watch). Neither is ever overwritten once set.
_ENTRY_FIELDS = ("ts", "line", "side", "use_tag", "chance", "over_price", "under_price", "p_market")
FIRST_COLS = [f"first_{c}" for c in _ENTRY_FIELDS]
BET_COLS = [f"bet_{c}" for c in _ENTRY_FIELDS]
_TEXT_ADDED = {f"{p}_{c}" for p in ("first", "bet") for c in ("ts", "side", "use_tag")}
SNAP_COLS = SNAP_COLS + FIRST_COLS + BET_COLS
_SNAP_SCHEMA = """
CREATE TABLE IF NOT EXISTS prop_snapshots (
    id {pk},
    sport TEXT, slate_date TEXT, game TEXT, team TEXT, opp TEXT, player TEXT, player_id TEXT, market TEXT,
    slot TEXT, grp TEXT, projection REAL, proj_opp REAL, line REAL, side TEXT, chance REAL, cushion REAL,
    use_tag TEXT, price REAL, book TEXT, ev REAL, lean TEXT, gap TEXT, flags TEXT, kickoff TEXT, ts TEXT,
    source TEXT,
    UNIQUE (sport, slate_date, game, player, market)
);
CREATE TABLE IF NOT EXISTS odds_archive (
    id {pk},
    sport TEXT, slate_date TEXT, home TEXT, away TEXT, markets TEXT, payload TEXT, kickoff TEXT, ts TEXT,
    UNIQUE (sport, slate_date, home, away, markets)
);
CREATE TABLE IF NOT EXISTS daily_reviews (
    id {pk},
    sport TEXT, morning TEXT, report TEXT, ts TEXT,
    UNIQUE (sport, morning)
);
CREATE TABLE IF NOT EXISTS ufc_odds (
    id {pk},
    event_id TEXT, card_date TEXT, commence TEXT, payload TEXT, ts TEXT,
    UNIQUE (event_id)
);
CREATE TABLE IF NOT EXISTS game_picks (
    id {pk},
    sport TEXT, game_id TEXT, kickoff TEXT, payload TEXT, open_line REAL, close_line REAL,
    final_home REAL, final_away REAL, result TEXT, ts TEXT,
    UNIQUE (sport, game_id)
);
CREATE TABLE IF NOT EXISTS calibration (
    id {pk},
    sport TEXT, s REAL, details TEXT, approved_ts TEXT, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS model_tuning (
    id {pk},
    sport TEXT, market TEXT, slot TEXT, factor REAL, reason TEXT, approved_ts TEXT, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS results_archive (
    sport TEXT, rid TEXT, date TEXT, payload TEXT, ts TEXT,
    UNIQUE (sport, rid)
);
CREATE TABLE IF NOT EXISTS blob_cache (
    kind TEXT, k TEXT, payload TEXT, ts TEXT,
    UNIQUE (kind, k)
);
CREATE TABLE IF NOT EXISTS slate_snapshots (
    sport TEXT, date TEXT, ts TEXT, payload TEXT,
    UNIQUE (sport, date)
);
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY, value TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS odds_usage (
    id {pk},
    day TEXT, job TEXT, feed TEXT, credits INTEGER, calls INTEGER, remaining INTEGER, ts TEXT
);
CREATE TABLE IF NOT EXISTS blend_weights (
    id {pk},
    sport TEXT, market TEXT, w REAL, details TEXT, approved_ts TEXT, active INTEGER DEFAULT 1
);
"""
SAVE_EVERY_S = 600            # the same game + market is re-saved at most every 10 minutes per process
_last_save: Dict = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _pg() -> bool:
    try:
        import betlog as B
        return bool(B.USING_POSTGRES)
    except Exception:                                           # noqa: BLE001
        return False


def available() -> bool:
    """Is there a store to read (Postgres configured, or the local SQLite file exists)?"""
    if "PYTEST_CURRENT_TEST" in os.environ:
        return False
    return _pg() or os.path.exists(DB_PATH)


_SNAP_SCHEMA_DONE = False


@contextmanager
def _conn(db_path: Optional[str] = None, read: bool = False):
    db_path = db_path or DB_PATH
    """(connection, placeholder). Postgres through the Bet Log's connection; SQLite otherwise. `read=True`: a single
    read, run in one round trip (betlog._pg_conn)."""
    if _pg() and db_path == DB_PATH:
        import betlog as B
        global _SNAP_SCHEMA_DONE
        with B._pg_conn(read=read and _SNAP_SCHEMA_DONE) as con:
            if not _SNAP_SCHEMA_DONE:                           # Nov 17: once per process, not on every read
                # Nov 29 (owner: the site slowed to a stall): ALTER TABLE takes the table's exclusive lock even when
                # the column already exists, and a waiting ALTER queues every read of prop_snapshots behind it. With
                # the live-capture and alert jobs starting new processes all day, each one's ~30 ALTERs kept the
                # site's reads waiting. Only the missing columns are altered now -- usually none, so no lock at all.
                with con.cursor() as cur:
                    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'prop_snapshots'")
                    have = {r[0] for r in cur.fetchall()}
                    cur.execute(_SNAP_SCHEMA.format(pk="SERIAL PRIMARY KEY"))   # CREATE ... IF NOT EXISTS: no lock
                    for c in _SNAP_ADDED + tuple(FIRST_COLS) + tuple(BET_COLS):
                        if c not in have:
                            cur.execute(f"ALTER TABLE prop_snapshots ADD COLUMN IF NOT EXISTS {c} "
                                        f"{'TEXT' if c in _TEXT_ADDED else 'REAL'}")
                con.commit()
                _SNAP_SCHEMA_DONE = True
            yield con, "%s"
        return
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(_SNAP_SCHEMA.format(pk="INTEGER PRIMARY KEY AUTOINCREMENT"))
        have = {r[1] for r in con.execute("PRAGMA table_info(prop_snapshots)")}
        for c in _SNAP_ADDED + tuple(FIRST_COLS) + tuple(BET_COLS):
            if c not in have:
                con.execute(f"ALTER TABLE prop_snapshots ADD COLUMN {c} {'TEXT' if c in _TEXT_ADDED else 'REAL'}")
        yield con, "?"
        con.commit()
    finally:
        con.close()


def _rows(cur) -> List[Dict]:
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


# --------------------------------------------------------------------------- snapshots
def snapshot_record(sport: str, slate_date: str, game: str, row: Dict, market: str, team=None, opp=None,
                    kickoff: Optional[str] = None, source: str = "") -> Optional[Dict]:
    """A props row -> a snapshot record, or None when it has nothing to grade (no line, no projection, ruled out)."""
    import props_engine as PE
    proj, line = row.get("projection"), row.get("line")
    if proj is None or line is None or row.get("out"):
        return None
    side = row.get("side")
    if side not in ("Over", "Under", "Yes"):
        side = "Over" if proj > PE.threshold(line) else "Under"
    if side == "Yes":
        side = "Over"
    pf = row.get("p_final")
    chance = None if pf is None else (pf if side == "Over" else 1 - pf)
    try:
        tag, _why = PE.use_tag(row, side, line, chance)
        import watch as W                                       # Nov 17: 👀 Watch groups (watch.py)
        tag = W.gate_over(W.apply(tag, sport, market, side, proj, line), sport, side)
    except Exception:                                           # noqa: BLE001
        tag = None
    price = row.get("over_price") if side == "Over" else row.get("under_price")
    book = (row.get("book") or {}).get("book") if isinstance(row.get("book"), dict) else row.get("book")
    rec = {"sport": sport, "slate_date": slate_date, "game": game, "team": str(team if team is not None else
                                                                               row.get("team_name") or ""),
            "opp": str(opp if opp is not None else row.get("opp_name") or ""), "player": row.get("player"),
            "player_id": None if row.get("pid") is None else str(row.get("pid")), "market": market,
            "slot": row.get("slot"), "grp": row.get("group") or "", "projection": float(proj),
            "proj_opp": None if row.get("opp") is None else float(row["opp"]), "line": float(line), "side": side,
            "chance": chance, "cushion": PE.cushion(proj, line, side), "use_tag": tag,
            "price": price, "book": book, "ev": row.get("ev") if side == row.get("side") else None,
            "lean": row.get("lean"), "gap": row.get("gap"), "flags": json.dumps(row.get("flags") or []),
            "kickoff": kickoff, "ts": _now(), "source": source,
            "p_model": _f(row.get("p_model")), "p_market": _f(row.get("p_market")),
            "over_price": _f(row.get("over_price")), "under_price": _f(row.get("under_price")),
            "projection_raw": _f(row.get("projection_raw", proj))}
    entry = {"ts": rec["ts"], "line": rec["line"], "side": side, "use_tag": tag, "chance": chance,
             "over_price": rec["over_price"], "under_price": rec["under_price"], "p_market": rec["p_market"]}
    rec.update({f"first_{k}": v for k, v in entry.items()})
    is_bet = tag is not None and (PE.norm_use(tag) in (PE.USE_BOTH, PE.USE_PARLAY, PE.USE_SINGLE, PE.USE_WATCH))
    rec.update({f"bet_{k}": (v if is_bet else None) for k, v in entry.items()})
    return rec


def _f(x) -> Optional[float]:
    try:
        return None if x is None or x != x else float(x)
    except (TypeError, ValueError):
        return None


def started(kickoff: Optional[str]) -> bool:
    """Has the game started (a snapshot taken now would see in-game lines)?"""
    if not kickoff:
        return False
    try:
        k = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
        if k.tzinfo is None:
            k = k.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= k
    except ValueError:
        return False


def _test_run(db_path: Optional[str]) -> bool:
    """The test suite never writes the real store (tests pass their own db_path)."""
    return (db_path or DB_PATH) == DB_PATH and db_path is None and "PYTEST_CURRENT_TEST" in os.environ


def save(records: Iterable[Optional[Dict]], db_path: Optional[str] = None, throttle_key=None) -> int:
    """Upsert snapshot records (the last pre-kickoff view wins). Returns how many were written; 0 on any failure."""
    if _test_run(db_path):
        return 0
    recs = [r for r in records if r and not started(r.get("kickoff"))]
    if not recs:
        return 0
    if throttle_key is not None:
        last = _last_save.get(throttle_key)
        if last is not None and time.time() - last < SAVE_EVERY_S:
            return 0
    try:
        with _conn(db_path) as (con, ph):
            cols = ",".join(SNAP_COLS)
            marks = ",".join([ph] * len(SNAP_COLS))
            keep = set(FIRST_COLS) | set(BET_COLS)
            upd = ",".join((f"{c}=COALESCE(prop_snapshots.{c}, excluded.{c})" if c in keep else f"{c}=excluded.{c}")
                           for c in SNAP_COLS if c not in ("sport", "slate_date", "game", "player", "market"))
            sql = (f"INSERT INTO prop_snapshots ({cols}) VALUES ({marks}) ON CONFLICT (sport, slate_date, game, player, "
                   f"market) DO UPDATE SET {upd}")
            cur = con.cursor()
            if ph == "%s":                                      # Postgres: one round trip per 500 rows (Nov 4)
                from psycopg2.extras import execute_values
                keyed = {}
                for r in recs:                                  # one row per conflict key (last wins), as before
                    k = (r.get("sport"), r.get("slate_date"), r.get("game"), r.get("player"), r.get("market"))
                    if k in keyed:                              # ... but the entry snapshots stay the earliest
                        r = dict(r, **{c: keyed[k].get(c) if keyed[k].get(c) is not None else r.get(c)
                                       for c in FIRST_COLS + BET_COLS})
                    keyed[k] = r
                execute_values(cur, sql.replace(f"VALUES ({marks})", "VALUES %s"),
                               [[r.get(c) for c in SNAP_COLS] for r in keyed.values()], page_size=500)
            else:
                for r in recs:
                    cur.execute(sql, [r.get(c) for c in SNAP_COLS])
        if throttle_key is not None:
            _last_save[throttle_key] = time.time()
        return len(recs)
    except Exception:                                           # noqa: BLE001
        return 0


def save_rows(sport: str, slate_date: str, game: str, rows: Iterable[Dict], market: str, team=None, opp=None,
              kickoff: Optional[str] = None, source: str = "", db_path: Optional[str] = None) -> int:
    recs = [snapshot_record(sport, slate_date, game, r, market, team, opp, kickoff, source) for r in rows or []]
    return save(recs, db_path, throttle_key=(sport, slate_date, game, market, str(team), source))


def save_reads(sport: str, slate_date: str, reads: Dict, kickoffs: Optional[Dict] = None, db_path: Optional[str] = None) -> int:
    """The pick pages' reads ({(pid, market key): row}, slate_props) -> snapshots, at most every 10 minutes."""
    key = (sport, slate_date, "reads")
    last = _last_save.get(key)
    if last is not None and time.time() - last < SAVE_EVERY_S:
        return 0
    kickoffs = kickoffs or {}
    recs = []
    for row in (reads or {}).values():
        recs.append(snapshot_record(sport, slate_date, row.get("game") or "", row, row.get("market") or "",
                                    row.get("team_id"), row.get("opp_id"),
                                    kickoffs.get(row.get("game")) or row.get("game_date"), "slate"))
    n = save(recs, db_path)
    _last_save[key] = time.time()
    return n


def load_snapshots(sport: Optional[str] = None, dates: Optional[List[str]] = None, db_path: Optional[str] = None) -> List[Dict]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            where, args = [], []
            if sport:
                where.append(f"sport={ph}")
                args.append(sport)
            if dates:
                where.append("slate_date IN (" + ",".join([ph] * len(dates)) + ")")
                args += list(dates)
            cur.execute("SELECT * FROM prop_snapshots" + (" WHERE " + " AND ".join(where) if where else "")
                        + " ORDER BY slate_date DESC, game, player, market", args)
            return _rows(cur)
    except Exception:                                           # noqa: BLE001
        return []


def snapshot_dates(sport: str, db_path: Optional[str] = None) -> List[str]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT DISTINCT slate_date FROM prop_snapshots WHERE sport={ph} ORDER BY slate_date DESC",
                        [sport])
            return [r[0] if not isinstance(r, dict) else r["slate_date"] for r in cur.fetchall()]
    except Exception:                                           # noqa: BLE001
        return []


# --------------------------------------------------------------------------- odds archive
# Oct 31: the books' feed drops a game once it's played, so a past date used to come back with no lines at all.
# Every successful pre-kickoff fetch is kept here (the latest pre-kickoff one wins), so an analyst opening an old
# date sees the lines the board had -- and it costs no Odds API credits to look back.
def _odds_key(markets) -> str:
    return ",".join(sorted(m for m in (markets or ()) if m))


def save_odds(sport: str, slate_date: str, home: str, away: str, markets, got: Optional[Dict],
              kickoff: Optional[str] = None, db_path: Optional[str] = None) -> bool:
    """Keep one fetch_game result ({"offers", "lines", ...}). Skips empty/error results and in-game fetches."""
    if _test_run(db_path) or not got or got.get("error") or not (got.get("offers") or got.get("lines")):
        return False
    if started(kickoff):
        return False
    payload = json.dumps({"offers": got.get("offers") or [], "lines": got.get("lines") or {}}, default=str)
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(
                f"INSERT INTO odds_archive (sport, slate_date, home, away, markets, payload, kickoff, ts) "
                f"VALUES ({','.join([ph] * 8)}) ON CONFLICT (sport, slate_date, home, away, markets) DO UPDATE SET "
                f"payload=excluded.payload, kickoff=excluded.kickoff, ts=excluded.ts",
                [sport, slate_date, str(home), str(away), _odds_key(markets), payload, kickoff, _now()])
        return True
    except Exception:                                           # noqa: BLE001
        return False


def load_odds(sport: str, slate_date: str, home: str, away: str, markets,
              db_path: Optional[str] = None) -> Optional[Dict]:
    """The archived {"offers", "lines", "archived_ts", "error": None} for this game + markets, or None."""
    if db_path is None and not available():
        return None
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT payload, ts FROM odds_archive WHERE sport={ph} AND slate_date={ph} AND home={ph} "
                        f"AND away={ph} AND markets={ph}", [sport, slate_date, str(home), str(away), _odds_key(markets)])
            row = cur.fetchone()
    except Exception:                                           # noqa: BLE001
        return None
    if not row:
        return None
    payload, ts = (row["payload"], row["ts"]) if isinstance(row, (dict, sqlite3.Row)) else (row[0], row[1])
    try:
        data = json.loads(payload)
    except (TypeError, ValueError):
        return None
    return {"offers": data.get("offers") or [], "lines": data.get("lines") or {}, "error": None, "archived_ts": ts}


# --------------------------------------------------------------------------- morning reports (daily_review.py)
# --------------------------------------------------------------------------- Nov 30: short-lived kept reads
_READ_MEMO: Dict[tuple, tuple] = {}


def _kept(key: tuple, ttl: float, read):
    """A read kept `ttl` seconds per process (callers get their own copy); an empty answer isn't kept."""
    import copy as _copy
    import time as _t
    hit = _READ_MEMO.get(key)
    if hit and _t.time() - hit[0] < ttl:
        return _copy.deepcopy(hit[1])
    v = read()
    if v:
        if len(_READ_MEMO) > 256:
            _READ_MEMO.clear()
        _READ_MEMO[key] = (_t.time(), v)
    return _copy.deepcopy(v)


def _read_changed() -> None:
    _READ_MEMO.clear()


def save_daily_review(sport: str, morning: str, report: Dict, db_path: Optional[str] = None) -> bool:
    """Keep one sport's 3:30 AM report (re-running a morning replaces it)."""
    _read_changed()
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(
                f"INSERT INTO daily_reviews (sport, morning, report, ts) VALUES ({ph},{ph},{ph},{ph}) "
                f"ON CONFLICT (sport, morning) DO UPDATE SET report=excluded.report, ts=excluded.ts",
                [sport, morning, json.dumps(report, default=str), _now()])
        return True
    except Exception:                                           # noqa: BLE001
        return False


def load_daily_review(sport: str, morning: str, db_path: Optional[str] = None) -> Optional[Dict]:
    """Nov 30 (owner's Office pages): kept 600 s per process; the functions that change it empty the copy."""
    if db_path is not None:
        return _load_daily_review_read(sport=sport, morning=morning, db_path=db_path)
    return _kept(("load_daily_review", sport, morning), 600.0, lambda: _load_daily_review_read(sport=sport, morning=morning, db_path=db_path))


def _load_daily_review_read(sport: str, morning: str, db_path: Optional[str] = None) -> Optional[Dict]:
    if db_path is None and not available():
        return None
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT report FROM daily_reviews WHERE sport={ph} AND morning={ph}", [sport, morning])
            row = cur.fetchone()
    except Exception:                                           # noqa: BLE001
        return None
    if not row:
        return None
    try:
        return json.loads(row["report"] if isinstance(row, (dict, sqlite3.Row)) else row[0])
    except (TypeError, ValueError):
        return None


def daily_review_mornings(sport: str, db_path: Optional[str] = None) -> List[str]:
    """Nov 30 (owner's Office pages): kept 600 s per process; the functions that change it empty the copy."""
    if db_path is not None:
        return _daily_review_mornings_read(sport=sport, db_path=db_path)
    return _kept(("daily_review_mornings", sport,), 600.0, lambda: _daily_review_mornings_read(sport=sport, db_path=db_path))


def _daily_review_mornings_read(sport: str, db_path: Optional[str] = None) -> List[str]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT morning FROM daily_reviews WHERE sport={ph} ORDER BY morning DESC", [sport])
            return [r["morning"] if isinstance(r, (dict, sqlite3.Row)) else r[0] for r in cur.fetchall()]
    except Exception:                                           # noqa: BLE001
        return []


# --------------------------------------------------------------------------- UFC prices (ufc_review.py)
def save_ufc_odds(records: List[Dict], db_path: Optional[str] = None) -> int:
    """Upsert each bout's latest pre-fight prices (ufc_review.record_from_event) by event id."""
    recs = [r for r in records or [] if r and r.get("event_id")]
    if not recs or _test_run(db_path):
        return 0
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            for r in recs:
                cur.execute(
                    f"INSERT INTO ufc_odds (event_id, card_date, commence, payload, ts) VALUES ({ph},{ph},{ph},{ph},{ph}) "
                    f"ON CONFLICT (event_id) DO UPDATE SET card_date=excluded.card_date, commence=excluded.commence, "
                    f"payload=excluded.payload, ts=excluded.ts",
                    [r["event_id"], r.get("card_date"), r.get("commence"), json.dumps(r, default=str), _now()])
        return len(recs)
    except Exception:                                           # noqa: BLE001
        return 0


def load_ufc_odds(card_date: str, db_path: Optional[str] = None) -> List[Dict]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT payload FROM ufc_odds WHERE card_date={ph} ORDER BY commence", [card_date])
            out = []
            for r in cur.fetchall():
                try:
                    out.append(json.loads(r["payload"] if isinstance(r, (dict, sqlite3.Row)) else r[0]))
                except (TypeError, ValueError):
                    pass
            return out
    except Exception:                                           # noqa: BLE001
        return []


def ufc_card_dates(db_path: Optional[str] = None) -> List[str]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute("SELECT DISTINCT card_date FROM ufc_odds WHERE card_date IS NOT NULL ORDER BY card_date")
            return [r["card_date"] if isinstance(r, (dict, sqlite3.Row)) else r[0] for r in cur.fetchall()]
    except Exception:                                           # noqa: BLE001
        return []


# --------------------------------------------------------------------------- game picks (game_picks.py)
def save_game_picks(records: List[Dict], db_path: Optional[str] = None) -> int:
    """Upsert pre-kickoff game projections: the first capture keeps its line as the OPEN; every later one (before
    kickoff) becomes the CLOSE and refreshes the projection and pick. Graded games are never touched."""
    recs = [r for r in records or [] if r and r.get("game_id")]
    if not recs or _test_run(db_path):
        return 0
    n = 0
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            for r in recs:
                cur.execute(f"SELECT payload, open_line, result FROM game_picks WHERE sport={ph} AND game_id={ph}",
                            [r["sport"], r["game_id"]])
                row = cur.fetchone()
                if row is None:
                    rec = dict(r, open_line=r["line"], open_total=r.get("line_total"), open_ts=_now(),
                               close_line=r["line"], close_total=r.get("line_total"), close_edge=r["edge"])
                    cur.execute(f"INSERT INTO game_picks (sport, game_id, kickoff, payload, open_line, close_line, ts) "
                                f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph})",
                                [r["sport"], r["game_id"], r["kickoff"], json.dumps(rec, default=str), r["line"],
                                 r["line"], _now()])
                else:
                    payload = row["payload"] if isinstance(row, (dict, sqlite3.Row)) else row[0]
                    graded = row["result"] if isinstance(row, (dict, sqlite3.Row)) else row[2]
                    if graded:
                        continue
                    old = json.loads(payload or "{}")
                    rec = dict(old, **r)
                    rec.update(open_line=old.get("open_line", r["line"]), open_total=old.get("open_total"),
                               open_ts=old.get("open_ts"), close_line=r["line"], close_total=r.get("line_total"),
                               close_edge=r["edge"], close_ts=_now())
                    cur.execute(f"UPDATE game_picks SET payload={ph}, close_line={ph}, kickoff={ph}, ts={ph} "
                                f"WHERE sport={ph} AND game_id={ph}",
                                [json.dumps(rec, default=str), r["line"], r["kickoff"], _now(), r["sport"], r["game_id"]])
                n += 1
        return n
    except Exception:                                           # noqa: BLE001
        return 0


def rewrite_game_pick_payload(sport: str, game_id: str, payload: Dict, db_path: Optional[str] = None) -> bool:
    """Nov 22: replace one stored game projection's payload (the model rescoring its own history -- the line, the
    score and the result are untouched; the old numbers stay inside the payload under "v1")."""
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(f"UPDATE game_picks SET payload={ph} WHERE sport={ph} AND game_id={ph}",
                                 [json.dumps(payload, default=str), sport, str(game_id)])
        return True
    except Exception:                                           # noqa: BLE001
        return False


def _load_many(sports, ungraded: bool, since: Optional[str] = None,
               until: Optional[str] = None) -> Optional[Dict[str, List[Dict]]]:
    if not available() or not sports:
        return None
    try:
        with _conn(None, read=True) as (con, ph):
            cur = con.cursor()
            q, args = f"SELECT * FROM game_picks WHERE sport IN ({', '.join([ph] * len(sports))})", list(sports)
            if ungraded:
                q += " AND result IS NULL AND final_home IS NULL"
            if since:
                q, args = q + f" AND kickoff >= {ph}", args + [since]
            if until:
                q, args = q + f" AND kickoff < {ph}", args + [until]
            cur.execute(q + " ORDER BY kickoff", args)
            out: Dict[str, List[Dict]] = {}
            for r in _rows(cur):
                p = json.loads(r.get("payload") or "{}")
                p.update(final_home=r.get("final_home"), final_away=r.get("final_away"), result=r.get("result"))
                out.setdefault(r.get("sport"), []).append(p)
            return out
    except Exception:                                           # noqa: BLE001 -- fall back to one league at a time
        return None


def day_window(date_str: str) -> tuple:
    """(since, until) of UTC kickoffs that can fall on the US/Eastern day `date_str` -- a day either side."""
    from datetime import date as _d, timedelta as _td
    d = _d.fromisoformat(str(date_str)[:10])
    return (d - _td(days=1)).isoformat(), (d + _td(days=2)).isoformat()


def game_picks_by_sport(sports, ungraded: bool = False, day: Optional[str] = None) -> Dict[str, List[Dict]]:
    """`day` (Nov 30, live profile: Today spent ~2 s decoding every game pick ever saved to show one day's games):
    only games that can kick off on that US/Eastern day."""
    since, until = day_window(day) if day else (None, None)
    """Nov 26 (owner: speed): every league's game picks in ONE query -- Today's soccer section asked once per league,
    up to 57 connections and ~12 of the page's 15 seconds. Falls back to one league at a time (load_game_picks) when
    the single query can't run."""
    sports = [str(x) for x in sports or []]
    got = _load_many(sports, ungraded, since, until)
    if got is None:
        out = {}
        for sp in sports:
            try:
                try:
                    out[sp] = load_game_picks(sp, ungraded=ungraded, since=since, until=until) if since else \
                        load_game_picks(sp, ungraded=ungraded)
                except TypeError:                               # a stand-in without the window: read all of it
                    out[sp] = load_game_picks(sp, ungraded=ungraded)
            except Exception as exc:                            # noqa: BLE001 -- kept, raised by picks_of
                out[sp] = exc
        return out
    return {sp: got.get(sp, []) for sp in sports}


def picks_of(by_sport: Dict, sport: str) -> List[Dict]:
    """One league's picks from game_picks_by_sport -- re-raising that league's load error, so callers still say which
    league failed."""
    v = by_sport.get(sport)
    if isinstance(v, Exception):
        raise v
    return list(v or [])


def load_game_picks(sport: str, ungraded: bool = False, db_path: Optional[str] = None,
                    since: Optional[str] = None, until: Optional[str] = None) -> List[Dict]:
    """`since`/`until` (ISO dates, Nov 30): only games kicking off in that window -- Today's "does this sport have
    games" check read every game this league ever had (4-5 s cold) to look at one day."""
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            where, args = f"sport={ph}", [sport]
            if ungraded:
                where += " AND result IS NULL AND final_home IS NULL"
            if since:
                where += f" AND kickoff >= {ph}"
                args.append(since)
            if until:
                where += f" AND kickoff < {ph}"
                args.append(until)
            cur.execute(f"SELECT * FROM game_picks WHERE {where} ORDER BY kickoff", args)
            out = []
            for r in _rows(cur):
                p = json.loads(r.get("payload") or "{}")
                p.update(final_home=r.get("final_home"), final_away=r.get("final_away"), result=r.get("result"))
                out.append(p)
            return out
    except Exception:                                           # noqa: BLE001
        return []


def grade_game_pick(sport: str, game_id: str, home_pts: float, away_pts: float, result: Optional[str],
                    db_path: Optional[str] = None) -> bool:
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(f"UPDATE game_picks SET final_home={ph}, final_away={ph}, result={ph}, ts={ph} "
                                 f"WHERE sport={ph} AND game_id={ph}",
                                 [float(home_pts), float(away_pts), result, _now(), sport, str(game_id)])
        return True
    except Exception:                                           # noqa: BLE001
        return False


def ungrade_game_pick(sport: str, game_id: str, db_path: Optional[str] = None) -> bool:
    """Dec 4: clear a wrong grade (a game graded with another game's score) so the right one can land."""
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(f"UPDATE game_picks SET final_home=NULL, final_away=NULL, result=NULL, ts={ph} "
                                 f"WHERE sport={ph} AND game_id={ph}", [_now(), sport, str(game_id)])
        return True
    except Exception:                                           # noqa: BLE001
        return False


# --------------------------------------------------------------------------- calibration (calibration.py)
def approve_calibration(sport: str, s: float, details: Optional[Dict] = None, db_path: Optional[str] = None) -> bool:
    """Turn on an honest-chance factor for a sport (replacing the active one)."""
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"UPDATE calibration SET active=0 WHERE sport={ph}", [sport])
            cur.execute(f"INSERT INTO calibration (sport, s, details, approved_ts, active) VALUES ({ph},{ph},{ph},{ph},1)",
                        [sport, float(s), json.dumps(details or {}, default=str), _now()])
        import calibration as CAL
        CAL.clear_cache()
        return True
    except Exception:                                           # noqa: BLE001
        return False


def list_calibration(active_only: bool = True, db_path: Optional[str] = None) -> List[Dict]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute("SELECT * FROM calibration" + (" WHERE active=1" if active_only else "") + " ORDER BY id")
            return _rows(cur)
    except Exception:                                           # noqa: BLE001
        return []


def retire_calibration(cal_id: int, db_path: Optional[str] = None) -> bool:
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(f"UPDATE calibration SET active=0 WHERE id={ph}", [cal_id])
        import calibration as CAL
        CAL.clear_cache()
        return True
    except Exception:                                           # noqa: BLE001
        return False


# --------------------------------------------------------------------------- tuning (approved adjustments)
def list_tuning(active_only: bool = True, db_path: Optional[str] = None) -> List[Dict]:
    """Nov 30 (owner's Office pages): kept 120 s per process; the functions that change it empty the copy."""
    if db_path is not None:
        return _list_tuning_read(active_only=active_only, db_path=db_path)
    return _kept(("list_tuning", active_only,), 120.0, lambda: _list_tuning_read(active_only=active_only, db_path=db_path))


def _list_tuning_read(active_only: bool = True, db_path: Optional[str] = None) -> List[Dict]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute("SELECT * FROM model_tuning" + (" WHERE active=1" if active_only else "") + " ORDER BY id")
            return _rows(cur)
    except Exception:                                           # noqa: BLE001
        return []


def approve_tuning(sport: str, market: str, factor: float, reason: str, slot: str = "", db_path: Optional[str] = None) -> bool:
    """Turn on a multiplier (replacing any active one for the same sport / market / slot)."""
    _read_changed()
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"UPDATE model_tuning SET active=0 WHERE sport={ph} AND market={ph} AND slot={ph}",
                        [sport, market, slot or ""])
            cur.execute(f"INSERT INTO model_tuning (sport, market, slot, factor, reason, approved_ts, active) "
                        f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph},1)",
                        [sport, market, slot or "", float(factor), reason, _now()])
        import model_tuning as MT
        MT.clear_cache()
        return True
    except Exception:                                           # noqa: BLE001
        return False


def retire_tuning(tuning_id: int, db_path: Optional[str] = None) -> bool:
    _read_changed()
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(f"UPDATE model_tuning SET active=0 WHERE id={ph}", [tuning_id])
        import model_tuning as MT
        MT.clear_cache()
        return True
    except Exception:                                           # noqa: BLE001
        return False


# --------------------------------------------------------------------------- blend weights (Nov 2)
# How much the model counts against the books' no-vig line, per sport + market, fitted by the weekly tuning report
# and turned on only by the owner. props_engine.MODEL_WEIGHT is the default where none is approved.
def approve_blend(sport: str, market: str, w: float, details: Optional[Dict] = None, db_path: Optional[str] = None) -> bool:
    _read_changed()
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"UPDATE blend_weights SET active=0 WHERE sport={ph} AND market={ph}", [sport, market])
            cur.execute(f"INSERT INTO blend_weights (sport, market, w, details, approved_ts, active) "
                        f"VALUES ({ph},{ph},{ph},{ph},{ph},1)", [sport, market, float(w), json.dumps(details or {}), _now()])
        import blend_weights as BW
        BW.clear_cache()
        return True
    except Exception:                                           # noqa: BLE001
        return False


def list_blend(active_only: bool = True, db_path: Optional[str] = None) -> List[Dict]:
    """Nov 30 (owner's Office pages): kept 120 s per process; the functions that change it empty the copy."""
    if db_path is not None:
        return _list_blend_read(active_only=active_only, db_path=db_path)
    return _kept(("list_blend", active_only,), 120.0, lambda: _list_blend_read(active_only=active_only, db_path=db_path))


def _list_blend_read(active_only: bool = True, db_path: Optional[str] = None) -> List[Dict]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute("SELECT * FROM blend_weights" + (" WHERE active=1" if active_only else "") + " ORDER BY id")
            return _rows(cur)
    except Exception:                                           # noqa: BLE001
        return []


def retire_blend(blend_id: int, db_path: Optional[str] = None) -> bool:
    _read_changed()
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(f"UPDATE blend_weights SET active=0 WHERE id={ph}", [blend_id])
        import blend_weights as BW
        BW.clear_cache()
        return True
    except Exception:                                           # noqa: BLE001
        return False


# --------------------------------------------------------------------------- owner settings (Nov 3)
# Nov 29 (audit, plan 2): a page reads the same few settings many times (the coach's limits once per Test-list row,
# each long-shot ticket, each ledger day), and from Streamlit Cloud every read is a round trip to the database. The raw
# JSON is kept SETTING_TTL seconds per process (parsed fresh on every read, so no caller can change another's copy);
# a save in this process replaces it at once, other processes' saves show within SETTING_TTL.
SETTING_TTL = 30.0
_SETTING_MEMO: Dict[str, tuple] = {}
_SETTING_MEMO_MAX = 400


SETTING_MEMO_MAX_BYTES = 256 * 1024


def get_setting(key: str, default=None, db_path: Optional[str] = None):
    """A saved JSON value (e.g. the Progression Plan's bankroll settings), or `default`."""
    if db_path is None and not available():
        return default
    memo = db_path is None and _pg()
    if memo:
        hit = _SETTING_MEMO.get(key)
        if hit and time.time() - hit[0] < SETTING_TTL:
            return default if hit[1] is None else json.loads(hit[1])
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT value FROM app_settings WHERE key={ph}", [key])
            row = cur.fetchone()
        raw = None if not row else row[0]
        if memo and (raw is None or len(raw) <= SETTING_MEMO_MAX_BYTES):   # Nov 29: never hold big values in memory
            if len(_SETTING_MEMO) >= _SETTING_MEMO_MAX:
                _SETTING_MEMO.pop(next(iter(_SETTING_MEMO)))
            _SETTING_MEMO[key] = (time.time(), raw)
        return default if raw is None else json.loads(raw)
    except Exception:                                           # noqa: BLE001
        return default


def get_settings(keys: List[str], db_path: Optional[str] = None) -> Dict[str, Any]:
    """Nov 29 (audit: Long Shots took 17 s reading 61 days of tickets one key at a time): many saved values in ONE
    query. {key: value} for the keys that exist; {} on any failure."""
    keys = list(dict.fromkeys(k for k in keys or [] if k))
    if not keys or (db_path is None and not available()):
        return {}
    try:
        out = {}
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            for i in range(0, len(keys), 200):
                part = keys[i:i + 200]
                cur.execute(f"SELECT key, value FROM app_settings WHERE key IN ({','.join([ph] * len(part))})", part)
                for k, raw in cur.fetchall():
                    if raw is not None:
                        out[k] = json.loads(raw)
        return out
    except Exception:                                           # noqa: BLE001
        return {}


def settings_field(keys: List[str], field: str) -> Dict[str, Any]:
    """Nov 30 (Pick'em's 30-day record downloaded 30 whole saved boards -- megabytes -- to read each day's small
    "graded" summary): {key: value[field]} for the keys that have it, the field picked out by the database. SQLite
    and failures fall back to reading each value."""
    keys = list(dict.fromkeys(k for k in keys or [] if k))
    if not keys:
        return {}
    if _pg():
        try:
            out = {}
            with _conn(None, read=True) as (con, ph):
                cur = con.cursor()
                for i in range(0, len(keys), 200):
                    part = keys[i:i + 200]
                    cur.execute(f"SELECT key, (value::jsonb) -> {ph} FROM app_settings "
                                f"WHERE key IN ({','.join([ph] * len(part))})", [field] + part)
                    for k, v in cur.fetchall():
                        if v is not None:
                            out[k] = json.loads(v) if isinstance(v, str) else v
            return out
        except Exception:                                       # noqa: BLE001
            pass
    out = {}
    for k in keys:
        v = get_setting(k)
        if isinstance(v, dict) and v.get(field) is not None:
            out[k] = v[field]
    return out


def prefetch_settings(keys: List[str]) -> int:
    """Nov 30 (Today made 26 separate ~0.2 s reads): read many settings in ONE query and keep them in the per-process
    memo, so the get_setting calls that follow are instant. Missing keys are remembered as missing; big values (over
    SETTING_MEMO_MAX_BYTES) are left for get_setting to read itself. Returns how many were fetched."""
    if not _pg():
        return 0
    now = time.time()
    keys = [k for k in dict.fromkeys(keys or []) if k and not (
        _SETTING_MEMO.get(k) and now - _SETTING_MEMO[k][0] < SETTING_TTL)]
    if not keys:
        return 0
    try:
        raw = {}
        with _conn(None, read=True) as (con, ph):
            cur = con.cursor()
            for i in range(0, len(keys), 200):
                part = keys[i:i + 200]
                cur.execute(f"SELECT key, value FROM app_settings WHERE key IN ({','.join([ph] * len(part))})", part)
                for k, v in cur.fetchall():
                    raw[k] = v
    except Exception:                                           # noqa: BLE001
        return 0
    n = 0
    for k in keys:
        v = raw.get(k)
        if v is not None and len(v) > SETTING_MEMO_MAX_BYTES:
            continue
        if len(_SETTING_MEMO) >= _SETTING_MEMO_MAX:
            _SETTING_MEMO.pop(next(iter(_SETTING_MEMO)))
        _SETTING_MEMO[k] = (now, v)
        n += 1
    return n


def save_setting(key: str, value, db_path: Optional[str] = None) -> bool:
    _SETTING_MEMO.pop(key, None)
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(
                f"INSERT INTO app_settings (key, value, ts) VALUES ({ph},{ph},{ph}) "
                f"ON CONFLICT (key) DO UPDATE SET value=excluded.value, ts=excluded.ts",
                [key, json.dumps(value, default=str), _now()])
        return True
    except Exception:                                           # noqa: BLE001
        return False


# --------------------------------------------------------------------------- Odds API credit meter (Nov 16)
# odds_meter.py counts what every Odds API call cost; each flush adds rows here (added, never overwritten, so two jobs
# running at once can't lose each other's counts).
def add_odds_usage(rows: List[Dict], db_path: Optional[str] = None) -> bool:
    rows = [r for r in rows or [] if r and r.get("calls")]
    if not rows or _test_run(db_path) or (db_path is None and not available()):
        return False
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            ts = _now()
            for r in rows:
                cur.execute(f"INSERT INTO odds_usage (day, job, feed, credits, calls, remaining, ts) "
                            f"VALUES ({','.join([ph] * 7)})",
                            [str(r.get("day")), str(r.get("job")), str(r.get("feed")), int(r.get("credits") or 0),
                             int(r.get("calls") or 0), r.get("remaining"), ts])
        return True
    except Exception:                                           # noqa: BLE001
        return False


def odds_usage(since_day: str, db_path: Optional[str] = None) -> List[Dict]:
    """[{day, job, feed, credits, calls}] summed per day / job / feed from `since_day` (YYYY-MM-DD) on."""
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT day, job, feed, SUM(credits), SUM(calls) FROM odds_usage WHERE day >= {ph} "
                        f"GROUP BY day, job, feed", [since_day])
            return [{"day": r[0], "job": r[1], "feed": r[2], "credits": int(r[3] or 0), "calls": int(r[4] or 0)}
                    for r in cur.fetchall()]
    except Exception:                                           # noqa: BLE001
        return []


STAT_TABLES = {"prop_snapshots": ("sport", "slate_date"), "game_picks": ("sport", "kickoff"),
               "results_archive": ("sport", "date"), "odds_archive": ("sport", "slate_date"),
               "daily_reviews": ("sport", "morning"), "slate_snapshots": ("sport", "date")}


def table_stats(table: str, db_path: Optional[str] = None) -> List[Dict]:
    """Dec 1 (owner: the data moat): [{"group", "rows", "first", "last"}] per sport for one of STAT_TABLES."""
    if table not in STAT_TABLES or (db_path is None and not available()):
        return []
    grp, day = STAT_TABLES[table]
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT {grp}, COUNT(*), MIN({day}), MAX({day}) FROM {table} GROUP BY {grp}")
            return [{"group": r[0], "rows": int(r[1] or 0), "first": str(r[2] or "")[:10], "last": str(r[3] or "")[:10]}
                    for r in cur.fetchall()]
    except Exception:                                           # noqa: BLE001
        return []


def settings_count(prefix: str, db_path: Optional[str] = None) -> int:
    """How many saved settings start with `prefix` (the ledgers: "LEDGER:")."""
    if db_path is None and not available():
        return 0
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT COUNT(*) FROM app_settings WHERE key LIKE {ph}", [prefix + "%"])
            return int(cur.fetchone()[0] or 0)
    except Exception:                                           # noqa: BLE001
        return 0


def odds_remaining(db_path: Optional[str] = None) -> Optional[Dict]:
    """The newest balance any job saw: {"remaining", "ts"}, or None."""
    if db_path is None and not available():
        return None
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute("SELECT remaining, ts FROM odds_usage WHERE remaining IS NOT NULL ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
        return None if not row else {"remaining": int(row[0]), "ts": row[1]}
    except Exception:                                           # noqa: BLE001
        return None


# --------------------------------------------------------------------------- built slates (Nov 4)
# A sport's built slate (every rostered player's recent games: hundreds of ESPN requests) saved once, so a restarted app
# or another page loads it in one read instead of rebuilding it. slate_store.py decides when a saved one is fresh.
def save_slate(sport: str, date: str, payload: str, db_path: Optional[str] = None) -> bool:
    if _test_run(db_path):
        return False
    try:
        with _conn(db_path) as (con, ph):
            con.cursor().execute(
                f"INSERT INTO slate_snapshots (sport, date, ts, payload) VALUES ({ph},{ph},{ph},{ph}) "
                f"ON CONFLICT (sport, date) DO UPDATE SET ts=excluded.ts, payload=excluded.payload",
                [sport, date, _now(), payload])
        return True
    except Exception:                                           # noqa: BLE001
        return False


def load_slate(sport: str, date: str, db_path: Optional[str] = None) -> Optional[Dict]:
    """{"ts", "payload"} or None."""
    if db_path is None and not available():
        return None
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT ts, payload FROM slate_snapshots WHERE sport={ph} AND date={ph}", [sport, date])
            row = cur.fetchone()
        return None if not row else {"ts": row[0], "payload": row[1]}
    except Exception:                                           # noqa: BLE001
        return None


# --------------------------------------------------------------------------- finished-game data (Nov 4)
# Things that never change once a game is over (a box score's player lines), kept so a restarted app reads them in
# one query instead of re-fetching hundreds of games from ESPN.
def load_blobs(kind: str, keys: List[str], db_path: Optional[str] = None) -> Dict[str, str]:
    keys = [str(k) for k in keys or []]
    if not keys or (db_path is None and not available()):
        return {}
    out: Dict[str, str] = {}
    try:
        with _conn(db_path, read=True) as (con, ph):
            cur = con.cursor()
            for i in range(0, len(keys), 500):
                part = keys[i:i + 500]
                cur.execute(f"SELECT k, payload FROM blob_cache WHERE kind={ph} AND k IN ({','.join([ph] * len(part))})",
                            [kind] + part)
                out.update({str(r[0]): r[1] for r in cur.fetchall()})
    except Exception:                                           # noqa: BLE001
        return out
    return out


def save_blobs(kind: str, items: Dict[str, str], db_path: Optional[str] = None) -> int:
    if not items or _test_run(db_path):
        return 0
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            ts = _now()
            for k, v in items.items():
                cur.execute(f"INSERT INTO blob_cache (kind, k, payload, ts) VALUES ({ph},{ph},{ph},{ph}) "
                            f"ON CONFLICT (kind, k) DO UPDATE SET payload=excluded.payload, ts=excluded.ts",
                            [kind, str(k), v, ts])
        return len(items)
    except Exception:                                           # noqa: BLE001
        return 0


def add_blobs_once(kind: str, items: Dict[str, str], db_path: Optional[str] = None) -> int:
    """Like save_blobs, but a key already saved is left as it was (Nov 27: a live signal keeps its FIRST sighting)."""
    if not items or _test_run(db_path):
        return 0
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            ts = _now()
            for k, v in items.items():
                cur.execute(f"INSERT INTO blob_cache (kind, k, payload, ts) VALUES ({ph},{ph},{ph},{ph}) "
                            f"ON CONFLICT (kind, k) DO NOTHING", [kind, str(k), v, ts])
        return len(items)
    except Exception:                                           # noqa: BLE001
        return 0


def blobs_since(kind: str, since_key: str, db_path: Optional[str] = None) -> Dict[str, str]:
    """{k: payload} for every blob of `kind` whose key sorts at or after `since_key` (keys that start with a date)."""
    if db_path is None and not available():
        return {}
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            cur.execute(f"SELECT k, payload FROM blob_cache WHERE kind={ph} AND k >= {ph}", [kind, str(since_key)])
            return {str(r[0]): r[1] for r in cur.fetchall()}
    except Exception:                                           # noqa: BLE001
        return {}


# --------------------------------------------------------------------------- results archive (Nov 3)
# Completed tennis matches and international basketball games, kept so the models refit daily without re-crawling.
def save_results(sport: str, rows: List[Dict], db_path: Optional[str] = None) -> int:
    rows = [r for r in rows or [] if r and r.get("id")]
    if not rows or _test_run(db_path):
        return 0
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            sql = (f"INSERT INTO results_archive (sport, rid, date, payload, ts) VALUES ({ph},{ph},{ph},{ph},{ph}) "
                   f"ON CONFLICT (sport, rid) DO UPDATE SET date=excluded.date, payload=excluded.payload, ts=excluded.ts")
            now = _now()
            vals = [(sport, str(r["id"]), str(r.get("date") or ""), json.dumps(r, default=str), now) for r in rows]
            if ph == "%s":                                      # Postgres: one round trip per 500 rows, not per row
                from psycopg2.extras import execute_values
                execute_values(cur, "INSERT INTO results_archive (sport, rid, date, payload, ts) VALUES %s "
                                    "ON CONFLICT (sport, rid) DO UPDATE SET date=excluded.date, payload=excluded.payload, "
                                    "ts=excluded.ts", vals, page_size=500)
            else:
                cur.executemany(sql, vals)
        return len(rows)
    except Exception:                                           # noqa: BLE001
        return 0


def load_results(sport: str, since: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict]:
    if db_path is None and not available():
        return []
    try:
        with _conn(db_path) as (con, ph):
            cur = con.cursor()
            if since:
                cur.execute(f"SELECT payload FROM results_archive WHERE sport={ph} AND date>={ph} ORDER BY date",
                            [sport, since])
            else:
                cur.execute(f"SELECT payload FROM results_archive WHERE sport={ph} ORDER BY date", [sport])
            return [json.loads(r["payload"] if isinstance(r, (dict, sqlite3.Row)) else r[0]) for r in cur.fetchall()]
    except Exception:                                           # noqa: BLE001
        return []
