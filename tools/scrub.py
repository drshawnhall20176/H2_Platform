"""Dec 4: where the official record wins and loses (model picks only; counts)."""
import official as OF
import discord_picks as DP
rows = [r for r in OF.rows_between(OF.BASELINE_DAY, "2026-12-03") if r.get("result") in ("win", "loss")]
def cut(name, f):
    g = {}
    for r in rows:
        g.setdefault(f(r), []).append(r)
    print(f"== by {name}")
    for k, rs in sorted(g.items(), key=lambda x: str(x[0])):
        w = sum(r["result"] == "win" for r in rs); print(f"  {str(k):28s} {w}-{len(rs)-w}  {w/len(rs):.0%}")
def bucket(c):
    c = c or 0
    return "<55" if c < .55 else "55-60" if c < .60 else "60-65" if c < .65 else "65+"
cut("sport", lambda r: r.get("sport"))
cut("side", lambda r: r.get("side"))
cut("sport+side", lambda r: f"{r.get('sport')} {r.get('side')}")
cut("market", lambda r: f"{r.get('sport')} {r.get('market')}")
cut("model chance", lambda r: bucket(r.get("chance")))
cut("app", lambda r: r.get("app") or r.get("book"))
cut("day", lambda r: r.get("_day"))
cut("whole-number line", lambda r: float(r.get("line") or 0) == int(float(r.get("line") or 0)))
d = [r for r in DP.rows_between("2026-12-03", "2026-12-03") if r.get("result") in ("win", "loss")]
print("== discord flips/keeps detail (market side line trend games result)")
for r in d:
    print(f"  {r.get('action'):5s} {r.get('sport'):4s} {str(r.get('market')):16s} {r.get('side'):5s} {r.get('line')} trend {r.get('trend')} g {r.get('games')} {r.get('result')}")
