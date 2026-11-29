"""research/index_progress.py -- the index build's phase and what it waits on (Nov 29)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import time
    import psycopg2
    for a in range(5):
        try:
            con = psycopg2.connect(os.environ["DATABASE_URL"])
            break
        except Exception as e:                                  # noqa: BLE001
            print("connect retry", type(e).__name__)
            time.sleep(10)
    con.autocommit = True
    with con.cursor() as cur:
        cur.execute("SELECT phase, blocks_done, blocks_total, tuples_done, tuples_total, lockers_total, lockers_done, "
                    "current_locker_pid FROM pg_stat_progress_create_index")
        print("progress:", cur.fetchall())
        cur.execute("SELECT pid, state, extract(epoch from now()-xact_start)::int, wait_event_type, wait_event, "
                    "left(query, 80) FROM pg_stat_activity WHERE datname=current_database() AND xact_start IS NOT NULL "
                    "ORDER BY xact_start LIMIT 12")
        for r in cur.fetchall():
            print("xact:", r[0], r[1], f"{r[2]}s", r[3], r[4], " ".join(str(r[5]).split()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
