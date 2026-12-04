"""Dec 4: the fields on Today's saved pick rows (keys and counts only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import todays_best as TB
for d in ("2026-12-04", "2026-12-03"):
    print(d, "all_props", {sp: len(TB.load_all_props(sp, d)) for sp in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF")})
b = TB.collect("2026-12-04", ["NBA", "NHL", "NCAAMB", "NFL", "NCAAF"])
rs = b.get("rows") or []
print("collect rows", len(rs), {k: sum(r.get("sport") == k for r in rs) for k in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF")})
if rs:
    print("keys", sorted(rs[0].keys()))
    print("types", {k: type(v).__name__ for k, v in rs[0].items()})
