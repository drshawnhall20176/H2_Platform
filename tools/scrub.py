"""Dec 3: each 📣 Discord pick, its official pick, and the recent games behind the decision (model data only)."""
import discord_picks as DP, official as OF, todays_best as TB
day = "2026-12-03"
dps = DP.rows_between(day, day)
offs = OF.rows_between(day, day)
reads = {sp: TB.load_reads(sp, day) for sp in {r["sport"] for r in dps}}
for r in dps:
    me = DP._norm(r["player"])
    mine = [x for x in reads[r["sport"]] if DP._norm(x.get("player")) == me]
    print(f"\n### {r['sport']} {r['player']} | {r['action']} -> {r['pick']} | from: {r.get('from_pick')} | {r.get('game')}")
    for o in offs:
        if DP._norm(o.get("player")) == me:
            print(f"  official: {o.get('market')} {o.get('side')} {o.get('line')} chance {o.get('chance')} app {o.get('app')}")
    for x in mine:
        v = x.get("values") or []
        print(f"  read: {x.get('market')} {x.get('side')} {x.get('line')} ch={x.get('earned', x.get('chance'))} last10={v[:10]} n={len(v)}")
