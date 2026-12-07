"""research/pickem_bar.py -- Dec 7 (owner: the Pick'em Board's "entry-grade" lines hit 50.5%; fix it).

Regrades every saved board line (as first suggested) for the last 14 slates, then shows the hit rate by the model's
chance, side, sport and basis -- does any bar separate lines that hit 55%+ from coin flips? Fit on the first 7 days,
check on the last 7. Read-only; prints model data and counts only.
"""
import os
import sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pickem as PK            # noqa: E402
import pickem_slip as PS       # noqa: E402

END = date(2026, 12, 6)
DAYS = [(END - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
APP = os.environ.get("PK_APP", "pick6")
print("apps:", list(PK.APPS), " using:", APP)
cfg = PK.APPS.get(APP) or {}
for n in sorted((cfg.get("power") or {})):
    print(f"  {n}-pick power x{cfg['power'][n]}: each leg needs {PK.breakeven(cfg['power'][n], n):.1%}")

rows = []
for d in DAYS:
    rec = PS.board(APP, d) or {}
    lines = list((rec.get("first") or {}).values())
    if not lines:
        print(d, "no board")
        continue
    g = PS.grade_lines(lines, d)
    for r in g:
        r["day"] = d
    rows += g
    print(d, f"{len(lines)} lines saved, {len(g)} graded")


def show(label, rs):
    n = len(rs)
    if n:
        h = sum(bool(r["hit"]) for r in rs)
        c = sum(float(r["chance"]) for r in rs) / n
        print(f"  {label:<40} n={n:>6}  hit {h / n:6.1%}   model said {c:6.1%}")
    else:
        print(f"  {label:<40} n=0")


books = [r for r in rows if r.get("basis") == "books" and not r.get("far") and not r.get("blocked")]
for name, part in (("ALL 14 DAYS", rows), ("FIRST 7 (fit)", [r for r in rows if r["day"] <= DAYS[6]]),
                   ("LAST 7 (check)", [r for r in rows if r["day"] > DAYS[6]])):
    b = [r for r in part if r.get("basis") == "books" and not r.get("far") and not r.get("blocked")]
    print(f"\n== {name}")
    show("every graded line", part)
    show("books-checked, not far", b)
    for lo, hi in ((0.5, 0.52), (0.52, 0.54), (0.54, 0.56), (0.56, 0.58), (0.58, 0.60), (0.60, 0.65), (0.65, 1.01)):
        show(f"  chance {lo:.0%}-{min(hi, 1):.0%}", [r for r in b if lo <= float(r["chance"]) < hi])
    for side in ("More", "Less"):
        show(f"  {side}, chance >= 56%", [r for r in b if r.get("side") == side and float(r["chance"]) >= 0.56])

print("\n== by sport and basis, chance >= 56% (14 days)")
for sp in sorted({r.get("sport") for r in rows}):
    show(f"{sp} books", [r for r in books if r.get("sport") == sp and float(r["chance"]) >= 0.56])
    show(f"{sp} model only", [r for r in rows if r.get("sport") == sp and r.get("basis") != "books"
                                  and float(r["chance"]) >= 0.56])
print("\n== by market, books, chance >= 56% (14 days, n >= 40)")
by = defaultdict(list)
for r in books:
    if float(r["chance"]) >= 0.56:
        by[(r.get("sport"), r.get("market"))].append(r)
for k, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
    if len(v) >= 40:
        show(f"{k[0]} {k[1]}", v)
