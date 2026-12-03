"""Dec 3: trend label for Ace Bailey's 📣 pick (he has two official picks; his Rebounds one decided). Model data only."""
import discord_picks as DP, pick_ledger as PL, todays_best as TB
day = "2026-12-03"
key = PL.KEY.format(kind=DP.KIND, sport="NBA", day=day)
cur = PL._get(key)
rows = dict(cur.get("rows") or {})
reads = TB.load_reads("NBA", day)
for k, r in rows.items():
    if DP._norm(r.get("player")) == DP._norm("Ace Bailey"):
        same = next((x for x in reads if DP._norm(x.get("player")) == DP._norm("Ace Bailey") and x.get("market") == r["market"]), {})
        v = same.get("values") or []
        t, g = DP.rate(v, r["line"], r["side"]), DP.games(v, r["line"])
        r.update(trend=t, games=g, flag=DP.flag(t, g))
        print(r["pick"], t, g, r["flag"])
PL._save(key, dict(cur, rows=rows))
