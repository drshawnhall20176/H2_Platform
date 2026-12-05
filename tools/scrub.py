"""Dec 5: can official picks be matched to saved book prices for the same line before kickoff? (model data)"""
import os, sys; sys.path.insert(0, os.getcwd())
import official as OF
import line_history as LH
import props_engine as PE
rows = [r for r in OF.rows_between(OF.BASELINE_DAY, "2026-12-04") if r.get("result") in ("win", "loss")]
print("ROWS", len(rows), "apps", sorted({r.get("app") or r.get("book") for r in rows}))
print("SAMPLE", [(r.get("sport"), r.get("market"), r.get("side"), r.get("line"), r.get("price")) for r in rows[:3]])
idx_cache = {}
hit = 0; own = best = 0.0
def units(res, a):
    a = float(a); d = 1 + (a / 100 if a > 0 else 100 / -a)
    return d - 1 if res == "win" else -1.0
mk = {}
for r in rows:
    k = (r["sport"], r["_day"])
    if k not in idx_cache:
        idx = LH.sport_index(r["sport"], since=r["_day"])
        idx_cache[k] = {(PE.norm_name(p), m): v for (p, m), v in idx.items()}
        if not mk:
            mk = sorted({m for (_, m) in list(idx.keys())[:400]})[:15]
    ko = str(OF.kickoff(r["_day"], r) or "")
    snaps = idx_cache[k].get((PE.norm_name(r.get("player")), r.get("market"))) or []
    cands = [s["price"] for s in snaps if s.get("side") == r.get("side") and s.get("line") is not None
             and abs(float(s["line"]) - float(r["line"])) < 1e-9 and s.get("price") is not None
             and (not ko or str(s.get("captured_at")) < ko.replace("+00:00", ""))]
    p0 = r.get("price") if r.get("price") is not None else OF.leg_price(r.get("app")) or -122
    own += units(r["result"], p0)
    if cands:
        hit += 1
        bp = max(float(p0), max(float(c) for c in cands))
    else:
        bp = float(p0)
    best += units(r["result"], bp)
print("SNAP MARKETS", mk)
print("MATCHED", hit, "of", len(rows), "| units own", round(own, 2), "best", round(best, 2))
