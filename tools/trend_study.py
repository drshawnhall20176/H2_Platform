"""Read-only study (Nov 30, owner: the card says Under while his recent games say Over): when the last-5 / last-10
trend disagrees with the model's side, who wins? And which signal is best calibrated? Aggregates only."""
import collections, math, os, sys
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
import pytz
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
import model_store as MS, postgame as PG, props_engine as PE, todays_best as TB
ET = pytz.timezone("US/Eastern"); TODAY = datetime.now(ET).date()
DAYS = int(os.environ.get("DAYS", "50"))

def graded_days(sp):
    dates = [d for d in MS.snapshot_dates(sp) if d >= (TODAY - timedelta(days=DAYS)).isoformat() and d < TODAY.isoformat()]
    keys = {d: f"pg_graded:v1:{sp}:{d}" for d in dates}
    saved = MS.get_settings(list(keys.values())) or {}
    out, todo = {}, []
    for d in dates:
        v = saved.get(keys[d])
        if isinstance(v, list): out[d] = v
        else: todo.append(d)
    def one(d):
        snaps = MS.load_snapshots(sp, [d])
        res = PG.fetch_results(sp, d, sorted({(s["team"], s["opp"]) for s in snaps}))
        return d, PG.grade(snaps, res)
    with ThreadPoolExecutor(4) as pool:
        for d, rows in pool.map(one, todo):
            out[d] = rows
    return out

def brier(ps, ys):
    return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ps) if ps else float("nan")

def ll(ps, ys):
    e = 1e-4
    return -sum(y * math.log(min(1-e, max(e, p))) + (1-y) * math.log(min(1-e, max(e, 1-p))) for p, y in zip(ps, ys)) / len(ps) if ps else float("nan")

def rate(xs):
    return f"{sum(xs)/len(xs):.1%} of {len(xs)}" if xs else "—"

for sp in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB"):
    try:
        by_day = graded_days(sp)
    except Exception as e:
        print(sp, "ERR", type(e).__name__, e); continue
    hist = collections.defaultdict(list)               # (player, market) -> [(day, actual)]
    for d in sorted(by_day):
        for r in by_day[d]:
            if r.get("actual") is not None:
                hist[(PE.norm_name(r.get("player") or ""), r.get("market"))].append((d, float(r["actual"])))
    rows = []
    for d in sorted(by_day):
        for r in by_day[d]:
            if r.get("result") not in ("hit", "miss") or r.get("line") is None or r.get("side") not in ("Over", "Under"):
                continue
            prior = [a for dd, a in hist[(PE.norm_name(r.get("player") or ""), r.get("market"))] if dd < d][::-1]
            if len(prior) < 5:
                continue
            thr = PE.threshold(float(r["line"]))
            l5 = prior[:5]; l10 = prior[:10]
            o5 = sum(a > thr for a in l5) / len(l5); o10 = sum(a > thr for a in l10) / len(l10)
            act_over = 1 if float(r["actual"]) > thr else 0
            if float(r["actual"]) == thr: continue
            side = r["side"]
            t5 = "Over" if o5 >= 0.6 else "Under" if o5 <= 0.4 else "split"
            shown = PE.norm_use(r.get("use_tag")) in TB.PLAYABLE
            pm = r.get("p_model"); pk = r.get("p_market")
            ch = r.get("chance")
            p_side = None if ch is None else float(ch)
            rows.append(dict(market=r.get("market"), side=side, win=1 if r["result"] == "hit" else 0, t5=t5, o5=o5,
                             o10=o10, n10=len(l10), act_over=act_over, shown=shown, chance=p_side,
                             p_model=None if pm is None else float(pm), p_market=None if pk is None else float(pk),
                             gap=None if r.get("projection") is None else float(r["projection"]) - float(r["line"]),
                             lv=float(r["line"])))
    print(f"\n=== {sp}: {len(rows)} graded reads with 5+ prior games ===", flush=True)
    if not rows: continue
    for label, sub in (("all reads", rows), ("shown picks (playable tag)", [x for x in rows if x["shown"]])):
        agree = [x for x in sub if x["t5"] == x["side"]]
        dis = [x for x in sub if x["t5"] not in ("split", x["side"])]
        split = [x for x in sub if x["t5"] == "split"]
        print(f"  [{label}] model side wins: trend agrees {rate([x['win'] for x in agree])} · trend split {rate([x['win'] for x in split])}"
              f" · TREND DISAGREES {rate([x['win'] for x in dis])}  (so the trend's side won {rate([1-x['win'] for x in dis])})")
        for s in ("Over", "Under"):
            d2 = [x for x in dis if x["side"] == s]
            print(f"     model {s} vs trend {'Under' if s=='Over' else 'Over'}: model wins {rate([x['win'] for x in d2])}")
        strong = [x for x in dis if (x["o5"] in (0.0, 1.0))]
        print(f"     trend 5-of-5 against the model: model wins {rate([x['win'] for x in strong])}")
        ch = [x for x in dis if x["chance"] is not None]
        if ch:
            print(f"     disagree: model's stated chance avg {sum(x['chance'] for x in ch)/len(ch):.1%} vs won {sum(x['win'] for x in ch)/len(ch):.1%}")
    # calibration of P(over) signals, all reads with all signals
    full = [x for x in rows if x["p_model"] is not None and x["p_market"] is not None]
    if full:
        ys = [x["act_over"] for x in full]
        sig = {"model P(over)": [x["p_model"] for x in full], "books no-vig P(over)": [x["p_market"] for x in full],
               "last-5 over rate (shrunk)": [(x["o5"]*5 + 0.5*5)/10 for x in full],
               "last-10 over rate (shrunk)": [(x["o10"]*x["n10"] + 0.5*5)/(x["n10"]+5) for x in full],
               "50/50 books+L10": [0.5*x["p_market"] + 0.5*(x["o10"]*x["n10"] + 2.5)/(x["n10"]+5) for x in full],
               "coin": [0.5]*len(full)}
        print(f"  calibration on {len(full)} reads (Brier lower is better / log loss):")
        for k, ps in sig.items():
            print(f"     {k:28} Brier {brier(ps, ys):.4f}  LL {ll(ps, ys):.4f}")
    # by market, disagreement
    bym = collections.defaultdict(list)
    for x in rows:
        if x["t5"] not in ("split", x["side"]): bym[x["market"]].append(x["win"])
    print("  disagreement by market (model wins):", ", ".join(f"{m} {rate(v)}" for m, v in sorted(bym.items(), key=lambda kv: -len(kv[1]))[:8]))
    # stated chance calibration bands, shown picks
    bands = collections.defaultdict(list)
    for x in rows:
        if x["shown"] and x["chance"] is not None:
            b = min(0.7, math.floor(x["chance"] * 20) / 20); bands[b].append((x["chance"], x["win"]))
    print("  shown picks, stated chance vs won:", "; ".join(f"{b:.0%}+: {sum(c for c,_ in v)/len(v):.1%}→{sum(w for _,w in v)/len(v):.1%} (n={len(v)})" for b, v in sorted(bands.items())))
