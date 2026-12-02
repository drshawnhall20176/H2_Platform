"""Read-only study (Dec 2, Week 1 item 1): graded prop reads since Nov 21 -- when the model's side AGREED with the books'
no-vig direction vs DISAGREED, how did they do (record, return at the shown price), and what would anchoring the chance
to the market have changed? Model reads only (no owner bets). Aggregates only."""
import collections, os, sys
from datetime import datetime
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import model_store as MS, postgame as PG, props_engine as PE, todays_best as TB
from concurrent.futures import ThreadPoolExecutor
TODAY = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
SINCE = "2026-11-21"


def graded_days(sp):
    dates = [d for d in MS.snapshot_dates(sp) if SINCE <= d < TODAY]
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


def dec(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    return 1 + (a / 100 if a > 0 else 100 / -a) if a else None


def line(label, xs):
    if not xs:
        return f"  {label:46s}     0"
    w = sum(1 for x in xs if x["win"]); n = len(xs)
    pr = [x for x in xs if x["dec"]]
    units = sum((x["dec"] - 1) if x["win"] else -1 for x in pr)
    ch = sum(x["ch"] for x in xs if x["ch"] is not None) / max(1, sum(1 for x in xs if x["ch"] is not None))
    return (f"  {label:46s} {n:5d}  {w}-{n - w} ({w / n:.1%})  said {ch:.1%}  return "
            + (f"{units / len(pr):+.1%} on {len(pr)} priced" if pr else "—"))


for sp in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF"):
    try:
        by = graded_days(sp)
    except Exception as e:                                       # noqa: BLE001
        print(sp, "ERR", type(e).__name__, str(e)[:150]); continue
    rows = []
    for d in by:
        for r in by[d]:
            if r.get("result") not in ("hit", "miss") or r.get("side") not in ("Over", "Under"):
                continue
            pm, pk = r.get("p_model"), r.get("p_market")
            if pm is None or pk is None:
                continue
            pm, pk = float(pm), float(pk)                        # both P(Over) (checked against the 0.5 lines)
            ms = pm if r["side"] == "Over" else 1 - pm
            ks = pk if r["side"] == "Over" else 1 - pk
            ch = r.get("chance")
            rows.append({"win": r["result"] == "hit", "shown": PE.norm_use(r.get("use_tag")) in TB.PLAYABLE,
                         "agree": ks >= 0.5, "ks": ks, "ms": ms, "ch": None if ch is None else float(ch),
                         "dec": dec(r.get("price")), "market": r.get("market")})
    print(f"\n===== {sp}: {len(rows)} graded reads with model and market chances since {SINCE} =====", flush=True)
    for scope, sub in (("every read", rows), ("shown picks (playable tag)", [x for x in rows if x["shown"]])):
        print(f" {scope}:")
        print(line("market agrees with the side", [x for x in sub if x["agree"]]))
        print(line("market disagrees", [x for x in sub if not x["agree"]]))
        for lo, hi in ((0.5, 0.53), (0.53, 0.56), (0.56, 0.6), (0.6, 1.01)):
            print(line(f"  agrees, market {lo:.0%}-{hi:.0%} for the side", [x for x in sub if lo <= x["ks"] < hi]))
        be = [x for x in sub if x["dec"] and x["agree"] and x["ks"] > 1 / x["dec"]]
        print(line("ANCHOR RULE: agrees AND market chance > break-even", be))
        anch = [x for x in sub if x["dec"] and x["agree"] and (x["ks"] + 0.25 * (x["ms"] - x["ks"])) > 1 / x["dec"] + 0.01]
        print(line("anchored (market + 25% of the model's gap) > b/e+1", anch))
    mk = collections.Counter(x["market"] for x in rows if x["shown"] and not x["agree"])
    print("  shown-but-disagreeing by market:", dict(mk.most_common(6)))
