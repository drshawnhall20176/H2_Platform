"""tools/db_index.py -- one-off database indexes (Nov 29, owner: "you can see how slow it is").

line_snapshots (1.8M rows, 386 MB) had one index, (sport, captured_at), so every player card's line-history lookup
(WHERE sport AND player AND market) read the whole table -- 32 s each, two at once were enough to stall the site.
Built CONCURRENTLY so the hourly captures keep writing while it builds. Safe to re-run (IF NOT EXISTS)."""
import sys
import time
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

INDEXES = [
    "CREATE INDEX CONCURRENTLY IF NOT EXISTS line_snapshots_player ON line_snapshots (sport, player, market)",
]


def main() -> int:
    for attempt in range(6):                                    # the pooler drops a fresh connection now and then
        try:
            return _run()
        except Exception as e:                                  # noqa: BLE001
            print(f"attempt {attempt + 1}: {type(e).__name__}: {str(e)[:120]}", flush=True)
            time.sleep(15)
    return 1


def _session_url(url: str) -> str:
    """The pooler's transaction port (6543) hands each statement to any server connection, so a SET doesn't stick and
    the role's statement timeout cancelled the first build (Nov 29). Its session port (5432) keeps one connection."""
    return url.replace(":6543/", ":5432/")


def _drop_invalid(cur) -> None:
    """A cancelled CONCURRENTLY build leaves an INVALID index behind (IF NOT EXISTS would then skip it forever)."""
    cur.execute("SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                "WHERE NOT i.indisvalid AND c.relname = 'line_snapshots_player'")
    for (name,) in cur.fetchall():
        print("dropping the invalid", name, flush=True)
        cur.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")


def _run() -> int:
    import psycopg2
    url = _session_url(os.environ["DATABASE_URL"])
    con = psycopg2.connect(url, keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=5,
                           options="-c statement_timeout=0")
    con.autocommit = True                                       # CONCURRENTLY can't run inside a transaction
    with con.cursor() as cur:
        cur.execute("SET statement_timeout = 0")
        cur.execute("SHOW statement_timeout")
        print("statement_timeout:", cur.fetchone()[0], flush=True)
        _drop_invalid(cur)
        for q in INDEXES:
            t = time.time()
            cur.execute(q)
            print(f"{time.time() - t:6.1f}s  {q.split(' ON ')[0].split()[-1]}", flush=True)
        cur.execute("SELECT c.relname, i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                    "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = 'line_snapshots'")
        print("line_snapshots indexes (name, valid):", cur.fetchall())
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
