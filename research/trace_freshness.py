"""research/trace_freshness.py -- Dec 9 (owner: trace every data feed into the platform). For every database table:
rows, the newest timestamp and rows written in the last 24 h / 7 d; for the settings store (app_settings): every key
family, how many keys, and when the newest was written. Counts and timestamps only -- no bet or pick contents."""
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

NOW = datetime.now(timezone.utc)
TS_CANDIDATES = ("ts", "updated_at", "created_at", "captured_at", "ts_placed", "fetched_at", "saved_at", "at",
                 "graded_at", "snapshot_ts", "slate_date", "game_date", "date", "day")


def fam(key: str) -> str:
    k = re.sub(r"\d{4}-\d{2}-\d{2}", "<day>", key)
    k = re.sub(r":(NBA|NHL|NFL|NCAAF|NCAAMB|WNBA|MLB|UFC|INTL|SOCCER|TENNIS)\b", ":<sport>", k)
    k = re.sub(r"\b\d{3,}\b", "<n>", k)
    return k[:60]


with MS._conn(None) as (con, ph):
    cur = con.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
    tables = [r[0] for r in cur.fetchall()]
    for t in tables:
        cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name=%s", [t])
        cols = {r[0]: r[1] for r in cur.fetchall()}
        tcol = next((c for c in TS_CANDIDATES if c in cols), None)
        cur.execute(f'SELECT count(*) FROM "{t}"')
        n = cur.fetchone()[0]
        newest = last24 = last7 = None
        if tcol:
            try:
                cur.execute(f'SELECT max("{tcol}")::text FROM "{t}"')
                newest = cur.fetchone()[0]
                if "time" in cols[tcol] or "date" in cols[tcol]:
                    cur.execute(f'SELECT count(*) FROM "{t}" WHERE "{tcol}" >= %s', [NOW - timedelta(days=1)])
                    last24 = cur.fetchone()[0]
                    cur.execute(f'SELECT count(*) FROM "{t}" WHERE "{tcol}" >= %s', [NOW - timedelta(days=7)])
                    last7 = cur.fetchone()[0]
                else:
                    cur.execute(f'SELECT count(*) FROM "{t}" WHERE "{tcol}"::text >= %s', [(NOW - timedelta(days=1)).isoformat()[:19]])
                    last24 = cur.fetchone()[0]
                    cur.execute(f'SELECT count(*) FROM "{t}" WHERE "{tcol}"::text >= %s', [(NOW - timedelta(days=7)).isoformat()[:19]])
                    last7 = cur.fetchone()[0]
            except Exception as e:                              # noqa: BLE001
                con.rollback()
                newest = f"err {type(e).__name__}"
        print(f"TABLE {t:<26} rows={n:>9} by={tcol} newest={str(newest)[:19]} last24h={last24} last7d={last7}")
    cur.execute("SELECT key, ts::text FROM app_settings")
    groups = defaultdict(list)
    for k, ts in cur.fetchall():
        groups[fam(k)].append(ts or "")
    print(f"SETTINGS {sum(len(v) for v in groups.values())} keys in {len(groups)} families")
    for f, tss in sorted(groups.items(), key=lambda kv: max(kv[1]) if kv[1] else ""):
        print(f"FAMILY {f:<62} keys={len(tss):>5} newest={max(tss)[:19]}")
