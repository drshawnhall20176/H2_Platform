"""research/settle_name_dry.py -- Dec 11 dry run of settle_results' name match on Dec 10, using the Capper Filter and
CTO ledger plays (model data) as stand-in bets. Nothing is written."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pick_ledger as PL  # noqa: E402
import settle_results as S  # noqa: E402
for sp in ("NBA", "NHL"):
    fake = []
    for kind in ("capper", "cto"):
        for i, r in enumerate(PL.rows(kind, sp, "2026-12-10")):
            fake.append({"id": f"{kind}{i}", "slate_date": "2026-12-10", "player": r.get("player"), "player_id": None,
                         "market": r.get("market"), "side": r.get("side"), "line": r.get("line"),
                         "_ledger": r.get("result")})
    rep = S.settle_for_sport(sp, fake)
    for b in fake:
        print(f"DRY {sp} {b['player']} {b['side']} {b['line']} {b['market']}: settles {rep['settled'].get(b['id'])}"
              f" | ledger {b['_ledger']}")
