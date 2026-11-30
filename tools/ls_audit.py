"""Read-only deep audit (Nov 30, owner: "tighter standards and a deeper level of scrutiny ... how the long shots fare").
Aggregates only -- the model's shown picks, never the owner's Bet Log. Prints counts, rates and units."""
import collections
import os
import sys
from datetime import date, datetime, timedelta

import pytz

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import props_engine as PE

ET = pytz.timezone("US/Eastern")
TODAY = datetime.now(ET).date()
YDAY = TODAY - timedelta(days=1)


def dec(p):
    try:
        return PE.decimal(p)
    except Exception:
        return None


def band_price(p):
    try:
        p = float(p)
    except (TypeError, ValueError):
        return "no price"
    if p <= -200: return "≤-200"
    if p <= -130: return "-199..-130"
    if p < 100: return "-129..-101"
    if p < 200: return "+100..+199"
    if p < 400: return "+200..+399"
    if p < 700: return "+400..+699"
    if p < 1000: return "+700..+999"
    if p < 2000: return "+1000..+1999"
    return "+2000+"


def band_chance(c):
    try:
        c = float(c)
    except (TypeError, ValueError):
        return "none"
    for lo in (0.8, 0.7, 0.65, 0.6, 0.55, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0):
        if c >= lo:
            return f"{int(lo*100)}%+"
    return "<0"


def summarize(name, rows, chance_key="chance", order_key=None):
    g = [r for r in rows if r.get("result") in ("win", "loss")]
    if not g:
        print(f"  {name}: no graded rows"); return
    w = sum(r["result"] == "win" for r in g)
    units = 0.0; need = []; priced = 0
    for r in g:
        d = dec(r.get("price"))
        if d:
            priced += 1; need.append(1 / d)
            units += (d - 1) if r["result"] == "win" else -1
    ch = [float(r[chance_key]) for r in g if r.get(chance_key) is not None]
    clv_b = sum(r.get("clv_mark") == "beat" for r in g); clv_l = sum(r.get("clv_mark") == "lost" for r in g)
    # drawdown / streaks in time order
    seq = sorted(g, key=order_key or (lambda r: (r.get("_day", ""), str(r.get("time") or ""))))
    run = peak = dd = 0.0; streak = worst = 0
    for r in seq:
        d = dec(r.get("price"))
        if not d: continue
        run += (d - 1) if r["result"] == "win" else -1
        peak = max(peak, run); dd = min(dd, run - peak)
        streak = streak + 1 if r["result"] == "loss" else 0; worst = max(worst, streak)
    print(f"  {name}: {w}-{len(g)-w} ({w/len(g):.1%}) · needed {sum(need)/len(need):.1%} · units {units:+.2f} on {priced}"
          f" priced (ROI {units/priced if priced else 0:+.1%}) · stated chance avg {sum(ch)/len(ch) if ch else 0:.1%}"
          f" · CLV beat {clv_b}/{clv_b+clv_l} · max drawdown {dd:.1f}u · longest losing run {worst}")


def split(name, rows, keyf, chance_key="chance", min_n=15):
    groups = collections.defaultdict(list)
    for r in rows:
        if r.get("result") in ("win", "loss"):
            groups[keyf(r)].append(r)
    print(f"  -- by {name}")
    for k, g in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(g) < min_n: continue
        w = sum(r["result"] == "win" for r in g)
        u = 0.0; pr = 0
        for r in g:
            d = dec(r.get("price"))
            if d: pr += 1; u += (d - 1) if r["result"] == "win" else -1
        ch = [float(r[chance_key]) for r in g if r.get(chance_key) is not None]
        print(f"     {str(k):22} n={len(g):4} hit {w/len(g):5.1%} stated {(sum(ch)/len(ch) if ch else 0):5.1%} "
              f"ROI {(u/pr if pr else 0):+6.1%}")



import long_shots_scan as LSS
import longshot_ticket as LT
import ev_board as EV
import pickem_slip as PKS
import pickem as PK

print("=== 2b. BEST PRICES by EV band (field ev) ===", flush=True)
ev = [r for r in EV.load((TODAY - timedelta(days=30)).isoformat()) if int(r.get("v") or 1) >= EV.VER]
split("EV band", ev, lambda r: ("8%+" if (r.get("ev") or 0) >= .08 else "5-8%" if (r.get("ev") or 0) >= .05 else "2-5%"), "fair", min_n=3)
OFF = {"bovada", "betonlineag", "mybookie", "lowvig", "betus", "betonline", "mybookieag"}
split("offshore", ev, lambda r: "offshore" if r.get("book") in OFF else "licensed", "fair", min_n=3)
summarize("licensed books only", [r for r in ev if r.get("book") not in OFF], chance_key="fair")
print("  books seen:", collections.Counter(r.get("book") for r in ev).most_common())

print("\n=== 3. LONG SHOTS (the daily scan's saved rows, graded from box scores) ===", flush=True)
ls_all = []
for sp in ("NBA", "NHL", "NFL", "NCAAF"):
    d = TODAY - timedelta(days=30)
    while d <= YDAY:
        ds = d.isoformat()
        try:
            saved = LSS.load(sp, ds, live=False)
        except Exception:
            saved = None
        if saved and saved.get("rows"):
            top = {(r.get("Player"), r.get("Bet")) for r in (saved.get("top") or [])}
            try:
                g = LSS.grade_saved(saved["rows"], sp, ds)
            except Exception as e:
                print(f"  grade failed {sp} {ds}: {type(e).__name__}"); g = []
            for r in g:
                if r.get("Hit") in ("✅", "❌"):
                    ls_all.append(dict(r, result="win" if r["Hit"] == "✅" else "loss", price=r.get("Price"), _day=ds,
                                       sport=sp, chance=r.get("Honest chance"),
                                       _top=(r.get("Player"), r.get("Bet")) in top))
        d += timedelta(days=1)
    n = [r for r in ls_all if r["sport"] == sp]
    print(f"  {sp}: graded {len(n)}", flush=True)

def calib(name, rows):
    g = [r for r in rows if r.get("result") in ("win", "loss")]
    if not g: print(f"  {name}: none"); return
    exp = sum(float(r.get("chance") or 0) for r in g); act = sum(r["result"] == "win" for r in g)
    book = sum(1 / (dec(r.get("price")) or 1e9) for r in g)
    print(f"  {name}: n={len(g)} hits {act} · honest chance expected {exp:.1f} · book price implied {book:.1f}")

summarize("ALL saved value long shots (1u each)", ls_all)
calib("calibration, all", ls_all)
top = [r for r in ls_all if r["_top"]]
summarize("TOP picks (the 4 the page / Today lead with)", top)
calib("calibration, top", top)
tested = [r for r in ls_all if r.get("tested")]
summarize("TESTED markets (✅)", tested)
calib("calibration, tested", tested)
for nm, f in (("sport", lambda r: r["sport"]), ("market", lambda r: (r.get("sport"), r.get("Market"))),
              ("price band", lambda r: band_price(r.get("price"))), ("honest chance", lambda r: band_chance(r.get("chance"))),
              ("tested", lambda r: bool(r.get("tested"))), ("top card", lambda r: r["_top"]),
              ("EV band", lambda r: ("EV 1.0+" if (r.get("EV per $1") or 0) >= 1 else "EV 0.5-1" if (r.get("EV per $1") or 0) >= .5 else "EV 0.2-0.5" if (r.get("EV per $1") or 0) >= .2 else "EV <0.2"))):
    split(nm, ls_all, f, min_n=8)
split("tested market x sport", tested, lambda r: (r["sport"], r.get("Market")), min_n=3)
split("top x sport", top, lambda r: r["sport"], min_n=3)
# per-day bankroll path for a "1u on every top card" player
days = collections.defaultdict(float)
for r in top:
    d = dec(r.get("price")) or 0
    days[r["_day"]] += (d - 1) if r["result"] == "win" else -1
run = peak = dd = 0.0; dry = worst_dry = 0
for k in sorted(days):
    run += days[k]; peak = max(peak, run); dd = min(dd, run - peak)
    dry = 0 if days[k] > 0 else dry + 1; worst_dry = max(worst_dry, dry)
print(f"  top-card bankroll: {len(days)} days · end {run:+.1f}u · worst drawdown {dd:.1f}u · longest days without a profit {worst_dry}")
wins = sorted([r for r in ls_all if r["result"] == "win"], key=lambda r: -(float(r.get("price") or 0)))[:8]
print("  biggest hits:", [f"{r['sport']} {r.get('Market')} {r.get('Bet')} +{r.get('price')} ch {float(r.get('chance') or 0):.0%} ({r['_day']}){' TOP' if r['_top'] else ''}" for r in wins])

print("\n=== 3b. LONG-SHOT TICKETS (the daily 3-4 leg ticket) ===", flush=True)
for sp in LT.SPORTS:
    try:
        h = LT.history(sp, TODAY, 60)
        print(f"  {sp}: {LT.record(h)}")
    except Exception as e:
        print(f"  {sp}: ERR {type(e).__name__}")

print("\n=== 4. PICK'EM BOARD (graded each morning) ===", flush=True)
for app in PK.APPS:
    try:
        rec = PKS.record(app, TODAY, 30)
        if rec["n"]:
            print(f"  {app}: days {rec['days']} · every line {rec['hits']}/{rec['n']} ({rec['hits']/rec['n']:.1%}) avg chance {rec['chance_sum']/rec['n']:.1%}"
                  f" · cleared {rec['cleared_hits']}/{rec['cleared_n']} ({(rec['cleared_hits']/rec['cleared_n'] if rec['cleared_n'] else 0):.1%}) avg chance {(rec['cleared_chance']/rec['cleared_n'] if rec['cleared_n'] else 0):.1%}")
        else:
            print(f"  {app}: no graded days")
    except Exception as e:
        print(f"  {app}: ERR {type(e).__name__}")
