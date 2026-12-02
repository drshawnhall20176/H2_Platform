"""Read-only study (Dec 2, owner: "where is the niche?"). Model reads and app boards only -- no owner bets.
A. Pick'em apps: lines as first suggested, graded -- hit rate by the board's chance band vs the app's break-even.
B. Timing: graded prop reads with a first-seen and a last pre-game price on the SAME line. When the model disagreed with
   the first-seen no-vig price, did the market move toward the model, and what did the model's side return at the
   first-seen price vs at the last price? (Is the edge real at the open, and gone by the close?)"""
import collections, os, sys
from datetime import datetime, timedelta, date
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import model_store as MS, postgame as PG
from concurrent.futures import ThreadPoolExecutor
TODAY = datetime.now(pytz.timezone("US/Eastern")).date()
SINCE = "2026-11-21"


def dec(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    return 1 + (a / 100 if a > 0 else 100 / -a) if a else None


# ---------------------------------------------------------------- A. pick'em
print("===== A. Pick'em boards (lines as first suggested) =====", flush=True)
try:
    import pickem as PK, pickem_slip as PKS
    for app in PK.APPS:
        rows = []
        for i in range(1, 22):
            d = (TODAY - timedelta(days=i)).isoformat()
            rec = PKS.board(app, d) or {}
            first = list((rec.get("first") or {}).values())
            if not first:
                continue
            try:
                rows += [dict(x, _day=d) for x in PKS.grade_lines(first, d)]
            except Exception as e:                               # noqa: BLE001
                print(" grade fail", app, d, type(e).__name__)
        if not rows:
            print(f" {app}: no graded lines"); continue
        print(f" {app}: {len(rows)} graded lines over {len({r['_day'] for r in rows})} days", flush=True)
        for basis in sorted({r.get('basis') or '?' for r in rows}):
            sub = [r for r in rows if (r.get("basis") or "?") == basis]
            print(f"   basis={basis}: {len(sub)}")
            for lo, hi in ((0, .5), (.5, .54), (.54, .57), (.57, .6), (.6, .65), (.65, 1.01)):
                b = [r for r in sub if lo <= float(r["chance"]) < hi]
                if len(b) < 10: continue
                h = sum(bool(r["hit"]) for r in b)
                ch = sum(float(r["chance"]) for r in b) / len(b)
                print(f"     chance {lo:.0%}-{hi:.0%}: {h}-{len(b) - h} = {h / len(b):.1%} (said {ch:.1%})")
        cl = [r for r in rows if r.get("basis") == "books" and not r.get("far") and r.get("needed")
              and float(r["chance"]) >= max(float(r["needed"]), .5)]
        if cl:
            h = sum(bool(r["hit"]) for r in cl)
            nd = sum(float(r["needed"]) for r in cl) / len(cl)
            print(f"   ENTRY-GRADE (books basis, clears its own break-even): {h}-{len(cl) - h} = {h / len(cl):.1%} "
                  f"vs break-even {nd:.1%}")
            by = collections.defaultdict(list)
            for r in cl:
                by[(r.get("sport"), r.get("market"))].append(r)
            for k, v in sorted(by.items(), key=lambda kv: -len(kv[1]))[:8]:
                h = sum(bool(r["hit"]) for r in v)
                print(f"     {k}: {h}-{len(v) - h} = {h / len(v):.1%}")
except Exception as e:                                           # noqa: BLE001
    print("A failed", type(e).__name__, str(e)[:200])


# ---------------------------------------------------------------- B. timing
def graded_days(sp):
    dates = [d for d in MS.snapshot_dates(sp) if SINCE <= d < TODAY.isoformat()]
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


def novig(o, u):
    a, b = dec(o), dec(u)
    if not a or not b:
        return None
    return (1 / a) / (1 / a + 1 / b)


print("\n===== B. Timing: first-seen price vs last pre-game price, same line =====", flush=True)
for sp in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF"):
    try:
        by = graded_days(sp)
    except Exception as e:                                       # noqa: BLE001
        print(sp, "ERR", type(e).__name__); continue
    rows = []
    for d in by:
        for r in by[d]:
            if r.get("result") not in ("hit", "miss") or r.get("p_model") is None:
                continue
            if r.get("first_line") is None or r.get("line") is None or float(r["first_line"]) != float(r["line"]):
                continue
            f0 = novig(r.get("first_over_price"), r.get("first_under_price"))
            f1 = novig(r.get("over_price"), r.get("under_price"))
            if f0 is None or f1 is None:
                continue
            pm = float(r["p_model"])                              # P(Over)
            side = "Over" if pm >= f0 else "Under"               # the model's side against the FIRST-SEEN market
            gap = abs(pm - f0)
            won = (float(r["actual"]) > float(r["line"])) if side == "Over" else (float(r["actual"]) < float(r["line"]))
            if r.get("actual") is None or float(r["actual"]) == float(r["line"]):
                continue
            p_first = r.get("first_over_price") if side == "Over" else r.get("first_under_price")
            p_last = r.get("over_price") if side == "Over" else r.get("under_price")
            moved = (f1 - f0) * (1 if side == "Over" else -1)     # + = the market moved toward the model's side
            rows.append({"gap": gap, "won": won, "d0": dec(p_first), "d1": dec(p_last), "moved": moved,
                         "market": r.get("market")})
    print(f"\n {sp}: {len(rows)} reads with both prices on the same line", flush=True)
    for lo, hi in ((0, .03), (.03, .06), (.06, .1), (.1, .15), (.15, 1)):
        b = [x for x in rows if lo <= x["gap"] < hi]
        if len(b) < 20: continue
        w = sum(x["won"] for x in b)
        mv = [x["moved"] for x in b if abs(x["moved"]) > 0.005]
        tw = sum(1 for m in mv if m > 0)
        r0 = sum((x["d0"] - 1) if x["won"] else -1 for x in b) / len(b)
        r1 = sum((x["d1"] - 1) if x["won"] else -1 for x in b) / len(b)
        print(f"   model vs first market gap {lo:.0%}-{hi:.0%}: n {len(b):5d}  won {w / len(b):.1%}  market moved toward "
              f"model {tw}/{len(mv)} ({(tw / len(mv)) if mv else 0:.0%})  return at FIRST price {r0:+.1%}  at LAST {r1:+.1%}")
    big = [x for x in rows if x["gap"] >= .06]
    mk = collections.defaultdict(list)
    for x in big:
        mk[x["market"]].append(x)
    for m, v in sorted(mk.items(), key=lambda kv: -len(kv[1]))[:8]:
        if len(v) < 25: continue
        r0 = sum((x["d0"] - 1) if x["won"] else -1 for x in v) / len(v)
        r1 = sum((x["d1"] - 1) if x["won"] else -1 for x in v) / len(v)
        print(f"     gap 6%+ {m:18s} n {len(v):4d} won {sum(x['won'] for x in v) / len(v):.1%}  first {r0:+.1%}  last {r1:+.1%}")
