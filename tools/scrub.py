"""Dec 5: official record at its own prices vs the best book price when posted (model data)."""
import os, sys; sys.path.insert(0, os.getcwd())
import official as OF
import price_shop as PSH
rows = [r for r in OF.rows_between(OF.BASELINE_DAY, "2026-12-04") if r.get("result") in ("win", "loss")]
got = PSH.priced(rows)
def u(res, a):
    a = float(a if a is not None else -122); d = 1 + (a / 100 if a > 0 else 100 / -a)
    return d - 1 if res == "win" else -1.0
own = sum(u(r["result"], r.get("price")) for r in got); best = sum(u(r["result"], r["best_price"]) for r in got)
bb = [r for r in got if r["book_better"]]
avg = lambda xs: sum(xs) / len(xs) if xs else None
print("PS n", len(got), "book better on", len(bb), "| own units", round(own, 2), "roi", round(own / len(got), 3),
      "| best units", round(best, 2), "roi", round(best / len(got), 3))
print("PS avg price own", round(avg([float(r.get("price") or -122) for r in got]), 1), "best", round(avg([float(r["best_price"] or -122) for r in got]), 1))
for d in ("2026-12-02", "2026-12-03", "2026-12-04"):
    x = [r for r in got if r["_day"] == d]
    print("PS day", d, round(sum(u(r["result"], r.get("price")) for r in x), 2), "->", round(sum(u(r["result"], r["best_price"]) for r in x), 2))
