"""Dec 5: fill the long shots' saved daily records (model picks; counts and units only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import long_shots_scan as LSS
r = LSS.record("2026-12-05")
print("LSREC all", r)
for sp in LSS.SPORTS:
    print("LSREC", sp, LSS.record("2026-12-05", (sp,)))
