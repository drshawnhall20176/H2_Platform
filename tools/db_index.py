"""tools/db_index.py -- one-off database index (Nov 29, owner: "you can see how slow it is").

line_snapshots (1.8M rows, 386 MB) had one index, (sport, captured_at), so every player card's line-history lookup
(WHERE sport AND player AND market) read the whole table -- 30-100 s each, enough to stall the site.

History of this job: a CONCURRENTLY build through the pooler's transaction port was cancelled by the role's statement
timeout (the pooler dropped the SET); the session port then had no free connections. So: (1) cancel any leftover build
still running server-side and drop the invalid index it left; (2) build with a plain CREATE INDEX inside ONE transaction
with SET LOCAL statement_timeout = 0 -- a transaction stays on one server connection, so the SET holds. A plain build
never blocks reads; inserts into line_snapshots (the hourly line capture) wait until it's done. Safe to re-run: a valid
index means nothing to do.
"""
import os
import sys
import time

NAME = "line_snapshots_player"
BUILD = f"CREATE INDEX IF NOT EXISTS {NAME} ON line_snapshots (sport, player, market)"


def _connect():
    import psycopg2
    for attempt in range(8):
        try:
            return psycopg2.connect(os.environ["DATABASE_URL"], keepalives=1, keepalives_idle=30,
                                    keepalives_interval=10, keepalives_count=5)
        except Exception as e:                                  # noqa: BLE001
            print(f"connect attempt {attempt + 1}: {type(e).__name__}", flush=True)
            time.sleep(20)
    raise SystemExit("couldn't connect")


def _state(cur):
    cur.execute("SELECT i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = %s",
                (NAME,))
    r = cur.fetchone()
    return None if r is None else bool(r[0])


def main() -> int:
    con = _connect()
    con.autocommit = True
    with con.cursor() as cur:
        cur.execute("SELECT pid, extract(epoch from now() - query_start)::int FROM pg_stat_activity "
                    "WHERE query ILIKE 'CREATE INDEX%%line_snapshots_player%%' AND pid <> pg_backend_pid()")
        for pid, age in cur.fetchall():
            cur.execute("SELECT pg_cancel_backend(%s)", (pid,))
            print(f"cancelled a leftover build (running {age}s): {cur.fetchone()[0]}", flush=True)
        time.sleep(5)
        st = _state(cur)
        print("index before:", {None: "missing", True: "valid", False: "INVALID"}[st], flush=True)
        if st is True:
            return 0
        if st is False:
            cur.execute(f"DROP INDEX IF EXISTS {NAME}")
            print("dropped the invalid index", flush=True)
    con.autocommit = False
    t = time.time()
    with con.cursor() as cur:
        cur.execute("SET LOCAL statement_timeout = 0")
        cur.execute("SET LOCAL lock_timeout = '60s'")           # don't queue reads behind us for long
        cur.execute(BUILD)
    con.commit()
    print(f"built in {time.time() - t:.0f}s", flush=True)
    con.autocommit = True
    with con.cursor() as cur:
        print("index after:", {None: "missing", True: "valid", False: "INVALID"}[_state(cur)], flush=True)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
