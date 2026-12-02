"""Beat-the-close audit (Dec 2). The model's own ledger picks, counts + examples. Public log: no bets."""
from collections import Counter
from datetime import date, timedelta
import pick_ledger as PL

d0 = date(2026, 11, 21)
rows = []
d = d0
while d <= date(2026, 12, 1):
    for kind in ("money", "strong", "hot", "cand"):
        for sp in ("NBA", "NHL"):
            try:
                for r in PL.rows(kind, sp, d.isoformat()) or []:
                    if r.get("result") in ("win", "loss"):
                        rows.append(dict(r, _kind=kind, _sp=sp, _d=d.isoformat()))
            except Exception:  # noqa: BLE001
                pass
    d += timedelta(days=1)
print("graded ledger prop rows", len(rows))
c = Counter()
for r in rows:
    mk = r.get("clv_mark")
    src = r.get("close_src") or "snapshot"
    same_line = r.get("close_line") is not None and r.get("line") is not None and float(r["close_line"]) == float(r["line"])
    c[(src, mk, "same line" if same_line else "line differs", r.get("result"))] += 1
for k, v in sorted(c.items(), key=lambda kv: -kv[1]):
    print(v, k)
reb = [r for r in rows if r.get("market") == "Rebounds" and r["_sp"] == "NBA"]
print("NBA Rebounds rows", len(reb))
for r in reb[:25]:
    print(r["_d"], r["_kind"], r.get("player"), r.get("side"), "line", r.get("line"), "@", r.get("price"), r.get("book"),
          "| close", r.get("close_line"), "@", r.get("close_price"), r.get("close_src"), "|", r.get("clv_mark"), r.get("result"))
