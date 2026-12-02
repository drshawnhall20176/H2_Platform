"""H2 Line check (Dec 2): does the projection's side WIN, not just lead the line move? Model data only."""
from collections import Counter
from datetime import date
import h2_line as HL
import pick_ledger as PL

rows = HL.rows_between(date(2026, 11, 25), date(2026, 12, 1))
print("h2line rows", len(rows))
c = Counter()
caches = {}
for r in rows:
    sp, d = r.get("sport"), str(r.get("day") or r.get("_day") or r.get("date") or "")[:10]
    if not d:
        continue
    key = (sp, d)
    if key not in caches:
        caches[key] = PL._sport_results(sp, d, {})
    res, act = caches[key]
    g = PL.grade_prop(r, res, act)
    mv = r.get("move") or r.get("moved") or r.get("dir")
    c[("ALL", g)] += 1
    c[(str(mv), g)] += 1
    c[(sp, g)] += 1
for k, v in sorted(c.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
    print(k, v)
print("keys", sorted(rows[0].keys()) if rows else None)
