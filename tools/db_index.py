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


def _run() -> int:
    import psycopg2
    url = os.environ["DATABASE_URL"]
    con = psycopg2.connect(url, keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=5)
    con.autocommit = True                                       # CONCURRENTLY can't run inside a transaction
    with con.cursor() as cur:
        cur.execute("SET statement_timeout = 0")
        for q in INDEXES:
            t = time.time()
            cur.execute(q)
            print(f"{time.time() - t:6.1f}s  {q.split(' ON ')[0].split()[-1]}", flush=True)
        cur.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'line_snapshots'")
        print("line_snapshots indexes:", [r[0] for r in cur.fetchall()])
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
