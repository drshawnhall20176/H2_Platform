"""Dec 4: refit game_calibration with the repaired total shrink (the morning job's own step), then re-run the bias check."""
import os, sys; sys.path.insert(0, os.getcwd())  # the repo copy, never tools/game_calibration.py
import game_calibration as GC
import data_checks as DC
print("using", GC.__file__, "K_TOT", getattr(GC, "K_TOT", None))
for lg, f in GC.refit("2026-12-04").items():
    print("refit", lg, {k: f.get(k) for k in ("scale", "raw_scale", "total_shift", "raw_shift", "n")})
for i in DC.check_bias("2026-12-04"):
    print("bias", i)
