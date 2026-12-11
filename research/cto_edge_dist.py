"""research/cto_edge_dist.py -- Dec 11: how big the model's edges over the best retail price get tonight (all reads at
the book's line, no threshold). Model and market data only."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cto_method as CM  # noqa: E402
CM.MODEL_EDGE_MIN = -1.0
CM.SHARP_SLACK = 1.0
res = CM.run(save=False)
for sk, lg in res["leagues"].items():
    c = lg.get("cands") or []
    if not c:
        continue
    e = sorted([x["edge"] for x in c], reverse=True)
    print(f"DIST {sk}: n={len(e)} max={e[0]:+.3f} top5={[round(x, 3) for x in e[:5]]} >=2%:{sum(x >= .02 for x in e)} "
          f">=3%:{sum(x >= .03 for x in e)} median={e[len(e)//2]:+.3f}")
    for x in c[:3]:
        print("TOP " + CM._line(dict(x, sport=sk)))
