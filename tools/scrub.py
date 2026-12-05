"""Dec 5: official record units and break-even (model picks)."""
import os, sys; sys.path.insert(0, os.getcwd())
import official as OF
rs = [r for r in OF.rows_between(OF.BASELINE_DAY, "2026-12-04") if r.get("result")]
s = OF.summarize(rs)
print("OFF", {k: s.get(k) for k in ("w", "l", "p", "void", "units", "roi", "staked")})
pr = [float(r["price"]) for r in rs if r.get("result") in ("win", "loss") and r.get("price") is not None]
be = [(-p / (-p + 100)) if p < 0 else (100 / (p + 100)) for p in pr]
print("PRICE avg", round(sum(pr) / len(pr), 1), "breakeven avg", round(sum(be) / len(be), 3), "n", len(pr))
w = [r for r in rs if r.get("result") == "win"]; l = [r for r in rs if r.get("result") == "loss"]
print("WINPAY avg", round(sum(OF.pnl(r) for r in w) / len(w), 3), "LOSS avg", round(sum(OF.pnl(r) for r in l) / len(l), 3))
for d in ("2026-12-02", "2026-12-03", "2026-12-04"):
    x = OF.summarize([r for r in rs if r.get("_day") == d]); print("DAY", d, x["w"], x["l"], round(x["units"], 2))
