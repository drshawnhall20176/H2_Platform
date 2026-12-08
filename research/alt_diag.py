"""research/alt_diag.py -- why NFL/NHL alt rungs don't meet their box scores. Model/market data only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alt_hits as AH          # noqa: E402
import pick_ledger as PL       # noqa: E402
import todays_best as TB       # noqa: E402

for sport, day in (("NFL", "2026-11-30"), ("NHL", "2026-12-04"), ("NCAAF", "2026-11-28"), ("NFL", "2026-12-07")):
    rows = TB.load_reads(sport, day) or TB.load_all_props(sport, day)
    rs = AH.for_day(sport, day, rows or [])
    act = PL.prop_actuals(sport, day)
    res, _ = PL._sport_results(sport, day, {})
    print(f"\n{sport} {day}: rows {len(rows or [])} rungs {len(rs)} snapshot-actuals {len(act)} box {len(res)}")
    print("  rung sample:", [(r.get("player"), r.get("market"), r.get("pid")) for r in rs[:4]])
    print("  rung keys:", sorted(rs[0].keys()) if rs else None)
    print("  act sample:", list(act.items())[:4])
    print("  box sample:", list(res.items())[:2])
