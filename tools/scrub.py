"""Dec 2: which days have NFL / NCAAF prop snapshot slates (dates only)."""
import model_store as MS
for sp in ("NFL", "NCAAF", "NBA"):
    print(sp, MS.snapshot_dates(sp)[:10])
