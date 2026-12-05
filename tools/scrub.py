"""Dec 5: re-save the long shots' daily summaries with their break-even (model picks; counts only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import long_shots_scan as LSS
r = LSS.record("2026-12-05")
t = r["total"]; n = t["w"] + t["l"]
print("LSREC", {k: round(v, 2) for k, v in t.items()}, "hit", round(t["w"] / n, 3) if n else None, "needs", round(t["be"] / n, 3) if n else None)
