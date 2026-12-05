"""Dec 5: NCAAF on the official record, and the model-vs-book gap on graded official picks (model data)."""
import os, sys; sys.path.insert(0, os.getcwd())
import official as OF
rs = OF.rows_between(OF.BASELINE_DAY, "2026-12-05")
nf = [r for r in rs if r.get("sport") == "NCAAF"]
print("NCAAF graded", OF.summarize([r for r in nf if r.get("result")]).get("w"), "-", OF.summarize([r for r in nf if r.get("result")]).get("l"),
      "| today open", len([r for r in nf if r.get("_day") == "2026-12-05" and not r.get("result")]))
def imp(a):
    a = float(a); return -a / (-a + 100) if a < 0 else 100 / (a + 100)
g = [r for r in rs if r.get("result") in ("win", "loss") and r.get("price") is not None and r.get("chance") is not None]
for lo, hi in ((0, .04), (.04, .07), (.07, .10), (.10, 1)):
    x = [r for r in g if lo <= float(r["chance"]) - imp(r["price"]) < hi]
    w = sum(r["result"] == "win" for r in x)
    print(f"GAP {lo:.2f}-{hi:.2f}: n={len(x)} w={w} hit={w / len(x):.2f}" if x else f"GAP {lo}-{hi}: none")
