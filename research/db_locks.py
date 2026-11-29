"""research/db_locks.py -- who is waiting on what in the database right now (Nov 29). Query shapes only."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import betlog as B
    with B._pg_conn() as con, con.cursor() as cur:
        cur.execute("SELECT count(*), state, wait_event_type FROM pg_stat_activity WHERE datname = current_database() "
                    "GROUP BY state, wait_event_type ORDER BY 1 DESC")
        for r in cur.fetchall():
            print("sessions:", r)
        cur.execute("SELECT pid, state, wait_event_type, wait_event, now() - query_start AS age, left(regexp_replace(query, '\\s+', ' ', 'g'), 70) "
                    "FROM pg_stat_activity WHERE datname = current_database() AND state <> 'idle' ORDER BY age DESC NULLS LAST LIMIT 15")
        for r in cur.fetchall():
            print("active:", r)
        cur.execute("SELECT setting FROM pg_settings WHERE name='max_connections'")
        print("max_connections:", cur.fetchone())
    return 0


if __name__ == "__main__":
    sys.exit(main())
