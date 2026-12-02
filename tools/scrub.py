"""Dec 2 12:20 PM: is the official record capturing? Counts only (model picks; no owner bets)."""
import collections
from datetime import datetime, timezone
import pytz
import official as OF, pick_ledger as PL, pickem as PK, pickem_slip as PKS, customer_today as CT
day = "2026-12-02"
rows = OF.rows_between(day, day)
print("captured:", len(rows), dict(collections.Counter((r.get("lane"), r.get("sport"), r.get("app") or r.get("book")) for r in rows)))
print("first_seen sample:", sorted(r.get("first_seen") for r in rows)[:3])
now = datetime.now(timezone.utc)
for app, cfg in PK.APPS.items():
    mult = (cfg.get("power") or {}).get(3)
    if not mult: continue
    b = PKS.board(app, day) or {}
    latest = b.get("latest") or []
    over = [x for x in latest if (x.get("chance") or 0) >= 0.6 and x.get("basis") == "books"]
    top = CT.pickem_edges(latest, PK.breakeven(mult, 3), now=now, parse_time=None, n=500, one_per_game=False)
    print(f"{app}: board at {b.get('at')}, {len(latest)} lines, {len(over)} books-checked 60%+, {len(top)} clear bar")
