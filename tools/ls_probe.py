"""Read-only long-shot probe (Nov 30): why do saved scans grade to nothing? Counts only."""
import os, sys, collections, json
from datetime import datetime, timedelta
import pytz
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
import model_store as MS
import long_shots_scan as LSS
import longshot_ticket as LT
import props_engine as PE
ET = pytz.timezone("US/Eastern")
TODAY = datetime.now(ET).date()
for sp in ("NBA", "NFL", "NHL", "NCAAF"):
    for back in range(1, 31):
        ds = (TODAY - timedelta(days=back)).isoformat()
        saved = MS.get_setting(LSS.KEY.format(sport=sp, date=ds))
        if not saved:
            continue
        rows = LSS.all_rows(saved)
        snaps = MS.load_snapshots(sp, [ds]) or []
        names = {PE.norm_name(s.get("player")) for s in snaps}
        matched = sum(1 for r in rows if PE.norm_name(r.get("Player")) in names)
        try:
            g = LSS.grade_saved(rows, sp, ds)
            hit = collections.Counter(r.get("Hit") for r in g)
        except Exception as e:
            hit = f"ERR {type(e).__name__}: {str(e)[:120]}"
        print(f"{sp} {ds}: saved keys={sorted(saved)[:6]} rows={len(rows)} snaps={len(snaps)} matched={matched} hits={dict(hit) if not isinstance(hit,str) else hit}", flush=True)
    try:
        h = LT.history(sp, TODAY, 30)
        print(f"{sp} tickets: {len(h)} record={LT.record(h)}", flush=True)
    except Exception as e:
        print(f"{sp} tickets ERR {type(e).__name__} {e}", flush=True)
# what snapshot days exist at all
for sp in ("NBA", "NFL"):
    have = [ (TODAY - timedelta(days=b)).isoformat() for b in range(1, 31)]
    n = {d: len(MS.load_snapshots(sp, [d]) or []) for d in have}
    print(sp, "snapshots by day:", {d: c for d, c in n.items() if c}, flush=True)
