"""Dec 2: official card dry run -- what would be captured right now (counts only, nothing written)."""
import os, sys
from datetime import datetime, timezone
import pytz
import official as OF, pickem as PK, pickem_slip as PKS, customer_today as CT
day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
now = datetime.now(timezone.utc)
seen = []
def dry(kind, sp, d, rows, now_):
    seen.extend(rows); return len(rows)
pk = {}
for app, cfg in PK.APPS.items():
    mult = (cfg.get("power") or {}).get(3)
    if not mult: continue
    latest = (PKS.board(app, day) or {}).get("latest") or []
    top = CT.pickem_edges(latest, PK.breakeven(mult, 3), now=now, parse_time=None, n=500, one_per_game=False)
    hi = sum(1 for x in latest if (x.get("chance") or 0) >= 0.6 and x.get("basis") == "books")
    print(f"{app}: {len(latest)} lines, {hi} books-checked at 60%+, {len(top)} clear the bar")
    pk[app] = top
n = OF.capture(day, pickem=pk, now=now, add=dry)
print("would capture now:", n, "by sport", {s: sum(1 for r in seen if r['sport'] == s) for s in OF.SPORTS})
print("eligible kickoffs sample:", [(r['sport'], str(r.get('kickoff'))[:16]) for r in seen[:5]])
