"""tools/db_health.py -- what is the database doing right now (Nov 29, owner: "get the speed back").

Read-only report: connections by state, queries running longer than 5 s (table and age only -- never the query's
values, the Actions log is public), table sizes, and timed EXPLAINs of the reads every page makes. With CANCEL_STUCK=1
it also cancels SELECTs that have run longer than 60 s (a page read that long has already given up).
"""
import os
import re
import sys
import time


def _connect():
    import psycopg2
    for attempt in range(6):
        try:
            return psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=20)
        except Exception as e:                                  # noqa: BLE001
            print(f"connect attempt {attempt + 1}: {type(e).__name__}", flush=True)
            time.sleep(15)
    raise SystemExit("couldn't connect")


def _shape(q: str) -> str:
    q = re.sub(r"'[^']*'", "?", q or "")
    q = re.sub(r"\b\d+(\.\d+)?\b", "?", q)
    m = re.search(r"\b(SELECT|INSERT|UPDATE|DELETE|ALTER|CREATE|COPY|VACUUM|ANALYZE)\b", q, re.I)
    verb = m.group(1).upper() if m else "?"
    tabs = sorted(set(re.findall(r"\b(?:FROM|INTO|UPDATE|TABLE|ON)\s+([a-z_][a-z0-9_.]*)", q, re.I)))
    cols = re.findall(r"\bWHERE\s+(.{0,70})", q, re.I | re.S)
    where = re.sub(r"\s+", " ", re.sub(r"\$\d+|%s", "?", cols[0]))[:70] if cols else ""
    return f"{verb} {','.join(tabs)[:60]} | {where}"


def main() -> int:
    con = _connect()
    con.autocommit = True
    cur = con.cursor()
    cur.execute("SET statement_timeout = '30s'")
    cur.execute("SELECT current_setting('max_connections')")
    print("max_connections:", cur.fetchone()[0])
    cur.execute("SELECT coalesce(state,'?'), count(*) FROM pg_stat_activity WHERE datname = current_database() "
                "GROUP BY 1 ORDER BY 2 DESC")
    print("connections by state:", cur.fetchall())
    cur.execute("SELECT pid, state, wait_event_type, extract(epoch from now()-query_start)::int, query "
                "FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid() "
                "AND state <> 'idle' AND now()-query_start > interval '5 seconds' ORDER BY query_start")
    rows = cur.fetchall()
    print(f"queries running > 5 s: {len(rows)}")
    for pid, st, wait, age, q in rows:
        print(f"  pid {pid} {st} wait={wait} {age}s  {_shape(q)}")
    if os.environ.get("CANCEL_STUCK") == "1":
        for pid, st, wait, age, q in rows:
            if age > 60 and (q or "").lstrip().upper().startswith("SELECT"):
                cur.execute("SELECT pg_cancel_backend(%s)", (pid,))
                print(f"  cancelled pid {pid} ({age}s): {cur.fetchone()[0]}")
    try:
        cur.execute("SELECT query, calls, round(total_exec_time)::bigint, round(mean_exec_time)::bigint, rows "
                    "FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 15")
        print("top queries by total time (shape, calls, total ms, mean ms, rows):")
        for q, calls, tot, mean, nrows in cur.fetchall():
            print(f"  {_shape(q):60s} calls={calls} total={tot} mean={mean} rows={nrows}")
    except Exception as e:                                      # noqa: BLE001
        print("pg_stat_statements:", type(e).__name__)
    cur.execute("SELECT relation::regclass::text, mode, granted, count(*) FROM pg_locks WHERE NOT granted "
                "GROUP BY 1,2,3")
    print("waiting locks:", cur.fetchall())
    cur.execute("SELECT relname, n_live_tup, pg_size_pretty(pg_total_relation_size(relid)) FROM pg_stat_user_tables "
                "ORDER BY pg_total_relation_size(relid) DESC LIMIT 12")
    for r in cur.fetchall():
        print("  table", r)
    cur.execute("SELECT c.relname, i.indisvalid FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid "
                "JOIN pg_class t ON t.oid=i.indrelid WHERE t.relname IN ('line_snapshots','prop_snapshots')")
    print("indexes:", cur.fetchall())
    # the reads pages make, timed (a common player so the plan is realistic)
    cur.execute("SELECT player, market FROM line_snapshots WHERE sport='NBA' ORDER BY id DESC LIMIT 1")
    pm = cur.fetchone()
    probes = []
    if pm:
        probes.append(("card line history", "SELECT * FROM line_snapshots WHERE sport=%s AND player=%s AND market=%s "
                       "ORDER BY id ASC", ["NBA", pm[0], pm[1]]))
    probes.append(("one setting", "SELECT value FROM app_settings WHERE key=%s", ["coach_limits"]))
    for name, q, p in probes:
        try:
            cur.execute("SET statement_timeout = '60s'")
            t = time.time()
            cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + q, p)
            plan = [r[0] for r in cur.fetchall()]
            print(f"probe {name}: {time.time() - t:.2f}s")
            for line in plan[:8]:
                print("    ", re.sub(r"'[^']*'", "?", line))
        except Exception as e:                                  # noqa: BLE001
            print(f"probe {name}: {type(e).__name__}: {str(e)[:80]}")
            con.rollback() if not con.autocommit else None
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
