"""Dec 3 (owner walk-through): today's 📣 Discord picks re-checked with the tie fix -- the bug-made Zetterlund flip removed
(game not started), trend labels added to the rest. Picks themselves are not changed. Model data only."""
from datetime import datetime, timezone
import discord_picks as DP, official as OF, pick_ledger as PL, todays_best as TB
day = "2026-12-03"
now = datetime.now(timezone.utc)
reads = {}
for sp in DP.SPORTS:
    key = PL.KEY.format(kind=DP.KIND, sport=sp, day=day)
    cur = PL._get(key)
    rows = dict(cur.get("rows") or {})
    if not rows:
        continue
    reads[sp] = TB.load_reads(sp, day)
    offs = {DP._norm(o["player"]): o for o in OF.rows_between(day, day) if o.get("sport") == sp}
    changed = False
    for k, r in list(rows.items()):
        p = offs.get(DP._norm(r.get("player")))
        d = DP.decide(dict(p, result=None) if p else r, reads[sp]) if p else None
        k0 = OF.kickoff(day, r)
        if d and d["action"] == "skip" and r.get("action") == "flip" and k0 and now < k0:
            print("removed (bug-made flip, game not started):", r.get("pick"))
            rows.pop(k); changed = True
            continue
        if d and d.get("row") and d["row"].get("market") == r.get("market") and d["row"].get("side") == r.get("side"):
            for f in ("trend", "games", "flag"):
                r[f] = d["row"].get(f)
            changed = True
        print(f"{r.get('pick')} | {r.get('action')} | {r.get('flag') or ''} | trend {r.get('trend')} of {r.get('games')}")
    if changed:
        PL._save(key, dict(cur, rows=rows))
