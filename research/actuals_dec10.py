"""research/actuals_dec10.py -- Dec 10 graded CTO ledger (model data) and the MIN @ NE box score (public game stats,
every player)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick_ledger as PL  # noqa: E402
import sports  # noqa: E402
for sp in ("NBA", "NHL"):
    for r in PL.rows("cto", sp, "2026-12-10"):
        print(f"CTO {sp} {r.get('player')} {r.get('side')} {r.get('line')} {r.get('market')} -> {r.get('result')}")
eng = sports.get("NFL").engine
res = eng.get_player_results("2026-12-10") or {}
print("NFL results", len(res))
for pid, r in res.items():
    if not isinstance(r, dict):
        continue
    if str(r.get("team", "")).upper() in ("MIN", "NE") or any(k in r for k in ("rush_yds", "rec_yds", "rec")):
        keep = {k: v for k, v in r.items() if k in ("name", "team", "rush_yds", "rec_yds", "rec", "receptions",
                                                     "rushing_yards", "receiving_yards")}
        if keep.get("team") in (None, "MIN", "NE") or True:
            print("BOX", keep)
