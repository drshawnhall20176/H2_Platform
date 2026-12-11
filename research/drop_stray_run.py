"""research/drop_stray_run.py -- Dec 11 (owner: "yes"): remove the stray Capper Filter run GitHub started at 7:02 AM
ET (the Dec 10 6:15 PM run, 13 hours late) from Dec 11's saved runs and the pick ledger rows it recorded. Only entries
from before 10 AM ET (15:00 UTC) today are touched. Counts only."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import capper_filter as CF  # noqa: E402
import model_store as MS  # noqa: E402
import pick_ledger as PL  # noqa: E402

DAY, CUT = "2026-12-11", "2026-12-11T15:00:00"
key = CF.KEY.format(day=DAY)
log = list(MS.get_setting(key, None) or [])
keep = [r for r in log if str(r.get("at"))[:19] >= CUT]
print(f"runs: {len(log)} saved, removing {len(log) - len(keep)} (at {[str(r.get('at')) for r in log if r not in keep]})")
if len(keep) != len(log):
    MS.save_setting(key, keep)
for sp in CF.SPORTS:
    lk = PL.KEY.format(kind=CF.KIND, sport=sp, day=DAY)
    cur = MS.get_setting(lk, None) or {}
    rows = dict(cur.get("rows") or {})
    stay = {k: v for k, v in rows.items() if str(v.get("first_seen"))[:19] >= CUT}
    print(f"ledger {sp}: {len(rows)} rows, removing {len(rows) - len(stay)}")
    if len(stay) != len(rows):
        PL._save(lk, dict(cur, rows=stay))
print("after:", len(CF.runs(DAY)), "runs;", {sp: len(PL.rows(CF.KIND, sp, DAY)) for sp in CF.SPORTS})
