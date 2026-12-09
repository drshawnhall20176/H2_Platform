"""research/raw_proj_check.py -- Dec 9: is prop_snapshots.projection_raw being written since PR #814? Counts only."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
with MS._conn(None) as (con, ph):
    cur = con.cursor()
    cur.execute("SELECT sport, count(*), count(projection_raw), sum(CASE WHEN abs(projection_raw - projection) > 0.001 "
                "THEN 1 ELSE 0 END), max(ts) FROM prop_snapshots WHERE ts >= '2026-12-09T12:20' GROUP BY sport")
    for r in cur.fetchall():
        print(f"RAW {r[0]}: saved since merge={r[1]} with raw={r[2]} raw differs (shrunk)={r[3]} last={r[4]}")
    cur.execute("SELECT count(*) FROM prop_snapshots WHERE projection_raw IS NOT NULL")
    print("RAW total with raw:", cur.fetchone()[0])
