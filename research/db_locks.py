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
        cur.execute("SELECT state, wait_event_type, wait_event, extract(epoch from now() - query_start)::int, "
                    "left(query, 90) FROM pg_stat_activity WHERE datname = current_database() AND state = 'active' "
                    "ORDER BY 4 DESC NULLS LAST LIMIT 15")
        for r in cur.fetchall():
            print("active:", r[0], r[1], r[2], f"{r[3]}s", " ".join(str(r[4]).split())[:90])
        cur.execute("SELECT relname, n_live_tup, pg_size_pretty(pg_total_relation_size(relid)) FROM pg_stat_user_tables "
                    "ORDER BY pg_total_relation_size(relid) DESC LIMIT 8")
        for r in cur.fetchall():
            print("table:", r)
        cur.execute("SELECT setting FROM pg_settings WHERE name='max_connections'")
        print("max_connections:", cur.fetchone())
    return 0


if __name__ == "__main__":
    sys.exit(main())
