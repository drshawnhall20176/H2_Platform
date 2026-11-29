"""research/audit_learning.py -- the model's learning loops at a glance (Nov 29 audit). Model data only: no Bet Log rows.

Rule scoreboard, calibration factors, long-shot scans and tickets, graded-history size. Read-only."""
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import model_store as MS
    import rule_scoreboard as RS
    rec = RS.load() or {}
    print(f"== rule scoreboard saved at {rec.get('at')} (day {rec.get('day')}), moves {rec.get('moves')}")
    for r in rec.get("rules") or []:
        m = r.get("m") or {}
        print(f"  {r['sport']:7s} {r['rule']:28s} {r['stage']:10s} n={m.get('n')} roi={m.get('roi')} "
              f"health={r.get('health')} ready={r.get('ready')} trend7={m.get('roi7')}")
    print("== calibration (active)")
    for c in MS.list_calibration():
        print("  ", json.dumps({k: c.get(k) for k in ("sport", "s", "n", "created_at", "fitted_at", "note") if k in c},
                               default=str))
    today = date.today()
    print("== long shots")
    for i in range(0, 4):
        d = (today - timedelta(days=i)).isoformat()
        for sp in ("NBA", "NFL", "NHL", "NCAAF"):
            s = MS.get_setting(f"longshots:{sp}:{d}")
            t = MS.get_setting(f"lsticket:{sp}:{d}")
            if s or t:
                print(f"  {d} {sp}: scan at {s and s.get('at')} games={s and s.get('games')} rows={s and len(s.get('rows') or [])}"
                      f" | ticket={'none' if not t else (str(len(t.get('legs') or [])) + ' legs, result ' + str(t.get('result')))}")
    try:
        import grading_history as GH
        with GH._pg_conn() as con, con.cursor() as cur:
            cur.execute("SELECT sport, count(*) FROM graded_plays GROUP BY sport ORDER BY 2 DESC")
            print("== graded_plays rows", cur.fetchall())
            cur.execute("SELECT indexname, indexdef FROM pg_indexes WHERE tablename='graded_plays'")
            print("== graded_plays indexes", cur.fetchall())
            cur.execute("SHOW statement_timeout")
            print("== statement_timeout", cur.fetchall())
    except Exception as e:                                      # noqa: BLE001
        print("graded_plays check failed", repr(e)[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
