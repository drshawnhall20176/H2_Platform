"""Dec 4: refit game_calibration with the repaired total shrink (the morning job's own step), then re-run the bias check."""
import game_calibration as GC
import data_checks as DC
for lg, f in GC.refit("2026-12-04").items():
    print("refit", lg, {k: f.get(k) for k in ("scale", "raw_scale", "total_shift", "raw_shift", "n")})
for i in DC.check_bias("2026-12-04"):
    print("bias", i)
