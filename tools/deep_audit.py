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


# ---------------------------------------------------------------- 1. the shown-picks ledgers
import pick_ledger as PL
print("=== 1. SHOWN PICKS (pick_ledger, first sighting, graded at the price shown) ===", flush=True)
start = date.fromisoformat(PL.SINCE)
allrows = collections.defaultdict(list)
d = start
while d <= YDAY:
    ds = d.isoformat()
    for kind, sps in (("money", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")), ("games", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")),
                      ("cand", ("NCAAMB",)), ("strong", ("ALL",)), ("hot", ("ALL",))):
        for sp in sps:
            try:
                for r in PL.rows(kind, sp, ds):
                    r = dict(r, _day=ds, _kind=kind, sport=r.get("sport") or sp)
                    allrows[kind].append(r)
            except Exception:
                pass
    d += timedelta(days=1)
for kind, rows in allrows.items():
    print(f"\n[{kind}] rows {len(rows)} · ungraded {sum(r.get('result') not in ('win','loss','push','void') for r in rows)}")
    ck = "earned" if kind in ("money", "strong", "hot") else "chance"
    summarize(kind, rows, chance_key=ck)
    split("sport", rows, lambda r: r.get("sport"), ck)
    split("stated chance", rows, lambda r: band_chance(r.get(ck) if r.get(ck) is not None else r.get("chance")), ck)
    split("price band", rows, lambda r: band_price(r.get("price")), ck)
    if kind in ("money", "strong", "hot"):
        split("market", rows, lambda r: r.get("market") or r.get("money_market"), ck)
        split("side", rows, lambda r: r.get("side") or r.get("money_side"), ck)
        split("pick'em only", rows, lambda r: bool(r.get("pickem_only")), ck, min_n=5)

# ---------------------------------------------------------------- 2. the Best prices board
import ev_board as EV
print("\n=== 2. BEST PRICES BOARD (ev_board, first sighting) ===", flush=True)
ev = [r for r in EV.load((TODAY - timedelta(days=30)).isoformat()) if int(r.get("v") or 1) >= EV.VER]
for r in ev:
    try:
        fair = float(r.get("fair") or r.get("fair_chance") or 0)
    except (TypeError, ValueError):
        fair = 0
    r["_agree"] = ("model agrees" if (r.get("model") is not None and fair and float(r["model"]) >= fair - 0.02)
                   else "model disagrees" if r.get("model") is not None else "no model read")
print(f"  rows {len(ev)} · fields {sorted(ev[0].keys())[:30] if ev else []}")
summarize("all", ev, chance_key="fair")
split("book", ev, lambda r: r.get("book"), "fair", min_n=5)
split("edge band", ev, lambda r: ("8%+" if (r.get("edge") or 0) >= .08 else "5-8%" if (r.get("edge") or 0) >= .05 else "2-5%"), "fair", min_n=5)
split("model", ev, lambda r: r["_agree"], "fair", min_n=5)
split("market", ev, lambda r: r.get("market"), "fair", min_n=5)
split("price band", ev, lambda r: band_price(r.get("price")), "fair", min_n=5)

# ---------------------------------------------------------------- 3. long shots
import long_shots_scan as LSS
print("\n=== 3. LONG SHOTS (the daily scan, graded from box scores) ===", flush=True)
ls_all, ls_top = [], []
for sp in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB"):
    d = TODAY - timedelta(days=30)
    while d <= YDAY:
        ds = d.isoformat()
        try:
            saved = LSS.load(sp, ds, live=False)
        except Exception:
            saved = None
        if saved:
            rows = LSS.all_rows(saved)
            top = {(r.get("Player"), r.get("Bet")) for r in LSS.lead_cards(saved)}
            try:
                g = LSS.grade_saved(rows, sp, ds)
            except Exception as e:
                print(f"  grade failed {sp} {ds}: {type(e).__name__}"); g = []
            for r in g:
                if r.get("Hit") in ("✅", "❌"):
                    rr = dict(r, result="win" if r["Hit"] == "✅" else "loss", price=r.get("Price"), _day=ds,
                              sport=sp, chance=r.get("Honest chance"), _top=(r.get("Player"), r.get("Bet")) in top)
                    ls_all.append(rr)
                    if rr["_top"]:
                        ls_top.append(rr)
        d += timedelta(days=1)
    print(f"  {sp}: graded {sum(1 for r in ls_all if r['sport']==sp)}", flush=True)
summarize("every value long shot the scan saved", ls_all)
summarize("the top cards (lead_cards: what Today / the page leads with)", ls_top)
split("sport", ls_all, lambda r: r.get("sport"), min_n=10)
split("market", ls_all, lambda r: r.get("Market"), min_n=10)
split("price band", ls_all, lambda r: band_price(r.get("price")), min_n=10)
split("honest chance", ls_all, lambda r: band_chance(r.get("chance")), min_n=10)
split("tested market (✅)", ls_all, lambda r: bool(r.get("tested")), min_n=10)
split("EV band", ls_all, lambda r: ("EV 1.0+" if (r.get("EV per $1") or 0) >= 1 else "EV 0.5-1" if (r.get("EV per $1") or 0) >= .5 else "EV <0.5"), min_n=10)
wins = sorted([r for r in ls_all if r["result"] == "win"], key=lambda r: -(float(r.get("price") or 0)))[:5]
print("  biggest hits:", [f"{r['sport']} {r.get('Market')} +{r.get('price')} ({r['_day']})" for r in wins])
