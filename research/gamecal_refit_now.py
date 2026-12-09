"""research/gamecal_refit_now.py -- Dec 9: run the morning game-calibration refit once now, so PR #813's 21-day totals
window applies to today's captures instead of tomorrow's. Same call the daily review makes. Model data only."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game_calibration as GC  # noqa: E402
import props_engine as PE  # noqa: E402

for lg, f in GC.refit(PE._et_today()).items():
    print(f"REFIT {lg}: n={f['n']} scale {f['scale']} | totals n={f['n_tot']} since {f.get('since_tot')} "
          f"shift {f['total_shift']} (raw {f['raw_shift']})")
