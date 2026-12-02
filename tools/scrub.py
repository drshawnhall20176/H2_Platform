"""Pick'em juice test (Dec 2): do lines the books already favor hit at the books' chance? Model data, counts only."""
from collections import defaultdict
from datetime import date, timedelta
import pickem as PK
import pickem_slip as PS

days = [(date(2026, 12, 1) - timedelta(days=i)).isoformat() for i in range(14)]
print("apps", list(PK.APPS))
agg = defaultdict(lambda: [0, 0, 0.0])
for app in PK.APPS:
    for d in days:
        rec = PS.board(app, d) or {}
        first = list((rec.get("first") or {}).values())
        if not first:
            continue
        try:
            g = PS.grade_lines(first, d)
        except Exception as e:  # noqa: BLE001
            print("grade fail", app, d, type(e).__name__); continue
        for r in g:
            try:
                ch = float(r["chance"])
            except (TypeError, ValueError, KeyError):
                continue
            same = r.get("book_line") is not None and float(r["book_line"]) == float(r["app_line"])
            b = "60%+" if ch >= .60 else "57-60%" if ch >= .57 else "54-57%" if ch >= .54 else "50-54%" if ch >= .50 else "<50%"
            for k in ((app, b, "same line" if same else "moved line"), ("ALL", b, "same line" if same else "moved line"),
                      ("ALL", b, r.get("sport") or "?"), ("ALL", b, str(r.get("market")) + " " + str(r.get("side")))):
                a = agg[k]; a[0] += 1; a[1] += bool(r["hit"]); a[2] += ch
        print("graded", app, d, len(g))
for k in sorted(agg):
    n, h, c = agg[k]
    if n >= 40:
        print(f"{k[0]:<11} {k[1]:<8} {k[2]:<32} n={n:<6} hit={h / n:.1%}  said={c / n:.1%}")
