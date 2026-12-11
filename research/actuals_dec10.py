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
for pid, r in sorted(res.items(), key=lambda kv: -(kv[1].get("rushing_yards", 0) + kv[1].get("receiving_yards", 0))):
    if r.get("rushing_yards") or r.get("receiving_yards"):
        print(f"BOX {r.get('name')} rush {r.get('rushing_yards'):g} rec {r.get('receptions'):g} recyds {r.get('receiving_yards'):g}")
