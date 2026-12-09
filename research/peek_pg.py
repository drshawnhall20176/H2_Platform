"""research/peek_pg.py -- shape of the review's graded cache (keys and field names only)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
with MS._conn(None) as (con, ph):
    cur = con.cursor()
    cur.execute("SELECT key, value FROM app_settings WHERE key LIKE 'pg_graded:%%' ORDER BY key DESC LIMIT 40")
    for k, v in cur.fetchall():
        d = json.loads(v)
        first = d[0] if isinstance(d, list) and d else (next(iter(d.values())) if isinstance(d, dict) and d else None)
        print("PG", k, type(d).__name__, len(d), sorted(first.keys())[:25] if isinstance(first, dict) else type(first).__name__)
