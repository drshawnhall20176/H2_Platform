"""research/reads_keys.py -- which days/sports have the board's saved reads (key names and sizes only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

with MS._conn(None, read=True) as (con, ph):
    cur = con.cursor()
    cur.execute("SELECT key, length(value::text) FROM app_settings WHERE key LIKE 'todays_reads:%' OR key LIKE "
                "'todays_best_all:%' ORDER BY key")
    for k, n in cur.fetchall():
        print(k, n)
