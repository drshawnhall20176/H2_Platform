"""research/proj_vs_market.py -- Dec 8 (owner: "how does our model projection correlate with other platforms?").
The sportsbook line is the market's projection (what other sites' numbers cluster around). For each sport and market:
how far the model's projection sits from the line, how far each sits from what actually happened, and which is closer.
Model and market data only (no bets). Last 21 graded days, plus tonight's NBA board."""
import math
import os
import statistics as S
import sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import grading_history as GH  # noqa: E402
import model_store as MS  # noqa: E402
import model_view as MV  # noqa: E402

TODAY = date(2026, 12, 8)
SINCE = (TODAY - timedelta(days=21)).isoformat()


def corr(a, b):
    if len(a) < 3:
        return None
    ma, mb = S.mean(a), S.mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else None


for sport in ("NBA", "NCAAMB", "NHL"):
    plays = GH.fetch_graded_plays(sport, since_date=SINCE) or []
    days = sorted({p["SlateDate"] for p in plays if p.get("SlateDate")})
    reads = {}
    for d in days:
        for (pl, mk), r in MV.latest_reads(sport, d).items():
            reads[(d, pl, mk)] = r
    by = defaultdict(list)
    seen = set()
    for p in plays:
        k = (p["SlateDate"], MV.norm_name(p.get("Player")), p["Market"])
        if k in seen or p.get("Actual") is None:
            continue
        r = reads.get(k)
        if not r:
            continue
        seen.add(k)
        line, proj, act = float(r["line"]), float(r["projection"]), float(p["Actual"])
        by[p["Market"]].append((proj, line, act))
    print(f"\n== {sport}: {len(seen)} graded props with a saved projection and line, {days[0] if days else '-'} to "
          f"{days[-1] if days else '-'}")
    print(f"{'market':<16}{'n':>5}{'proj-line':>10}{'proj-act':>10}{'line-act':>10}{'MAE proj':>9}{'MAE line':>9}"
          f"{'closer':>8}{'corr p~l':>9}{'%proj>line':>11}")
    allp = []
    for m, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        if len(rs) < 25:
            continue
        allp += rs
        pl = S.mean(p - l for p, l, a in rs)
        pa = S.mean(p - a for p, l, a in rs)
        la = S.mean(l - a for p, l, a in rs)
        mp = S.mean(abs(p - a) for p, l, a in rs)
        ml = S.mean(abs(l - a) for p, l, a in rs)
        closer = sum(abs(p - a) < abs(l - a) for p, l, a in rs) / len(rs)
        c = corr([p for p, l, a in rs], [l for p, l, a in rs])
        above = sum(p > l for p, l, a in rs) / len(rs)
        print(f"{m:<16}{len(rs):>5}{pl:>+10.2f}{pa:>+10.2f}{la:>+10.2f}{mp:>9.2f}{ml:>9.2f}{closer:>8.0%}"
              f"{(c or 0):>9.2f}{above:>11.0%}")
    if allp:
        mp = S.mean(abs(p - a) for p, l, a in allp)
        ml = S.mean(abs(l - a) for p, l, a in allp)
        print(f"ALL markets: n={len(allp)} model MAE {mp:.2f} vs line MAE {ml:.2f}; model closer on "
              f"{sum(abs(p - a) < abs(l - a) for p, l, a in allp) / len(allp):.0%}; projection above the line on "
              f"{sum(p > l for p, l, a in allp) / len(allp):.0%}")

# tonight's NBA board: projection vs line for the big combo markets
print("\n== Tonight NBA (Dec 8): projection minus line, by market")
tn = MV.latest_reads("NBA", TODAY.isoformat())
bym = defaultdict(list)
for (pl, mk), r in tn.items():
    bym[mk].append((float(r["projection"]) - float(r["line"]), r.get("player"), float(r["line"]), float(r["projection"])))
for mk, rs in sorted(bym.items(), key=lambda kv: -len(kv[1])):
    gaps = [g for g, *_ in rs]
    print(f"{mk:<16} n={len(rs):>3} mean {S.mean(gaps):+.2f} median {S.median(gaps):+.2f} above line "
          f"{sum(g > 0 for g in gaps) / len(gaps):.0%}")
pra = sorted(bym.get("PRA", []), key=lambda x: -abs(x[0]))[:14]
print("Biggest PRA gaps tonight (player, line, projection, gap):")
for g, p, l, pr in pra:
    print(f"  {p:<26} line {l:>5.1f}  proj {pr:>5.1f}  {g:+.1f}")
print("King of the Court names, PRA line vs projection:")
for g, p, l, pr in sorted(bym.get("PRA", []), key=lambda x: -x[3])[:10]:
    print(f"  {p:<26} line {l:>5.1f}  proj {pr:>5.1f}  {g:+.1f}")
