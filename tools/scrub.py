"""Dec 4: the fields on saved 'every playable pick' rows (keys and counts only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import todays_best as TB
for sp in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF"):
    rs = TB.load_all_props(sp, "2026-12-04")
    print(sp, len(rs), sorted(rs[0].keys()) if rs else None)
    if rs:
        r = rs[0]; print("  sample types", {k: type(v).__name__ for k, v in r.items()})
        print("  kinds", sorted({x.get("kind") for x in rs}), "markets", sorted({str(x.get("Market") or x.get("market")) for x in rs})[:12])
