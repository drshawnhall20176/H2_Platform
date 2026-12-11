"""research/cto_method_dry.py -- Dec 11: the CTO's model-led method on tonight's slate, dry (nothing saved).
Model and market data only."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import capper_filter as CF  # noqa: E402
import cto_method as CM  # noqa: E402
res = CM.run(save=False)
for sk, lg in res["leagues"].items():
    print(f"FUNNEL {sk}: {lg.get('stats') or lg.get('error')}")
print(f"PICKS {len(res['picks'])}")
for p in res["picks"]:
    print("PICK " + CM._line(p))
runs = CF.runs(res["day"])
if runs:
    cp = [(sk, p["player"], p["market"], p["side"], p["line"]) for sk, lg in runs[-1]["leagues"].items()
          for p in lg.get("picks") or []]
    print(f"CAPPER newest run {runs[-1].get('label')}: {len(cp)} plays")
    for c in cp:
        print("CAPPER", c)
