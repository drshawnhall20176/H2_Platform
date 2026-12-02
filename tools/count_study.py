"""Read-only study (Dec 2): low-count markets at 0.5 / 1.5 lines -- the model's stated chance vs the actual hit rate,
against the books' no-vig and a plain Poisson around the same projection. Aggregates only (model reads, no bets)."""
import collections, math, os, sys
from datetime import datetime, timedelta
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("DAYS", "12")
sys.argv = [sys.argv[0]]
import pytz
import model_store as MS, postgame as PG, props_engine as PE
from concurrent.futures import ThreadPoolExecutor
ET = pytz.timezone("US/Eastern"); TODAY = datetime.now(ET).date()
SINCE = "2026-11-21"
COUNT = {"NBA": ("Steals", "Blocks", "Blocks+Steals", "Threes Made"),
         "NHL": ("Goals", "Assists", "Points", "Blocked Shots")}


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


def pois_over(mu, line):
    k = PE.k_needed(line)
    return PE.count_sf(max(mu, 1e-9), None, k)


def fmt(xs):
    return f"{sum(xs)/len(xs):.1%}" if xs else "  —  "


for sp, mkts in COUNT.items():
    try:
        by = graded_days(sp)
    except Exception as e:                                       # noqa: BLE001
        print(sp, "ERR", type(e).__name__, str(e)[:150]); continue
    rows = [r for d in by for r in by[d] if r.get("market") in mkts and r.get("result") in ("hit", "miss")
            and r.get("line") is not None and float(r["line"]) in (0.5, 1.5) and r.get("side") in ("Over", "Under")]
    print(f"\n===== {sp}: {len(rows)} graded 0.5/1.5 count reads since {SINCE} =====", flush=True)
    if rows:
        print("keys sample:", sorted(rows[0].keys()))
    grp = collections.defaultdict(list)
    for r in rows:
        grp[(r["market"], float(r["line"]), r["side"])].append(r)
    print(f"{'market':16s} {'line':>4s} {'side':5s} {'n':>5s} {'hit':>6s} {'chance':>6s} {'p_model':>7s} {'novig':>6s} "
          f"{'poisson':>7s} {'proj':>5s}")
    for (m, ln, sd), xs in sorted(grp.items(), key=lambda kv: -len(kv[1])):
        if len(xs) < 15: continue
        hit = [1 if x["result"] == "hit" else 0 for x in xs]
        ch = [float(x["chance"]) for x in xs if x.get("chance") is not None]
        pm = [float(x["p_model"]) for x in xs if x.get("p_model") is not None]
        pk = [float(x["p_market"]) for x in xs if x.get("p_market") is not None]
        po = []
        for x in xs:
            if x.get("projection") is None: continue
            p = pois_over(float(x["projection"]), ln)
            po.append(p if sd == "Over" else 1 - p)
        pj = [float(x["projection"]) for x in xs if x.get("projection") is not None]
        print(f"{m:16s} {ln:4.1f} {sd:5s} {len(xs):5d} {fmt(hit):>6s} {fmt(ch):>6s} {fmt(pm):>7s} {fmt(pk):>6s} "
              f"{fmt(po):>7s} {sum(pj)/len(pj) if pj else 0:5.2f}", flush=True)
    # Dec 1 live test: last night's steal Unders
    for nm in ("James Harden", "Lendeborg", "Immanuel Quickley"):
        for d in ("2026-12-01",):
            for r in by.get(d) or []:
                if nm.lower() in str(r.get("player") or "").lower() and r.get("market") in ("Steals",):
                    print(f"  live test {d}: {r.get('player')} {r.get('market')} {r.get('side')} {r.get('line')} "
                          f"proj {r.get('projection')} chance {r.get('chance')} p_model {r.get('p_model')} "
                          f"actual {r.get('actual')} -> {r.get('result')}")

# Hellebuyck's team (verify, don't assume)
try:
    import nhl_engine as E
    for tid in range(1, 70):
        ro = E.get_team_roster(tid) or []
        if any("Hellebuyck" in str(p.get("name")) for p in ro):
            print(f"\nHellebuyck is on ESPN NHL team id {tid}")
            break
except Exception as e:                                           # noqa: BLE001
    print("roster check failed", type(e).__name__)
