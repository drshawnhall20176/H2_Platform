"""Stress-test scrub (Dec 2). Model data and counts only -- never bets. Public log."""
import math
from collections import defaultdict
from datetime import date, timedelta

import pick_ledger as PL
import todays_best as TB

TODAY = "2026-12-02"
SPORTS = ("NBA", "NHL", "NCAAMB")
PAST = [(date(2026, 12, 1) - timedelta(days=i)).isoformat() for i in range(7)]
COUNT_MKTS = ("Goals", "Assists", "Points", "Blocks", "Steals", "Threes", "Threes Made", "3-Pointers", "Shots on Goal",
              "Blocked Shots", "Power Play Points")


def imp(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def payout(a):
    a = float(a)
    return a / 100 if a > 0 else 100 / -a


def band(p):
    for lo, hi, name in ((0, .2, "<20%"), (.2, .35, "20-35%"), (.35, .45, "35-45%"), (.45, .55, "45-55%"),
                         (.55, .65, "55-65%"), (.65, .8, "65-80%"), (.8, 1.01, "80%+")):
        if lo <= p < hi:
            return name
    return "?"


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


print("=" * 20, "PART A: every priced read, graded, Nov 25 - Dec 1", "=" * 20)
agg = defaultdict(lambda: [0, 0, 0.0, 0.0, 0.0, 0.0])   # n, wins, units, sum_market, sum_raw, sum_earned
for sp in SPORTS:
    for d in PAST:
        try:
            reads = TB.load_reads(sp, d)
        except Exception as e:  # noqa: BLE001
            print("reads fail", sp, d, type(e).__name__)
            continue
        if not reads:
            continue
        cache = {}
        res, act = PL._sport_results(sp, d, cache)
        n = 0
        for r in reads:
            px, mk, raw, ea = f(r.get("price")), f(r.get("p_market")), f(r.get("raw_chance")), f(r.get("earned"))
            if px is None or mk is None or raw is None:
                continue
            g = PL.grade_prop(r, res, act)
            if g not in ("win", "loss"):
                continue
            n += 1
            w = g == "win"
            u = payout(px) if w else -1.0
            gap = raw - mk
            keys = [("ALL", sp, band(mk)),
                    ("BY_GAP", sp, "model>book 3+" if gap >= .03 else "model<book 3+" if gap <= -.03 else "agree +-3"),
                    ("BY_MKT", sp, str(r.get("market")) + " " + str(r.get("side")))]
            if gap >= .03:
                keys.append(("GAP_BAND", sp, band(mk)))
            if abs(gap) < .03:
                keys.append(("AGREE_BAND", sp, band(mk)))
            for k in keys:
                a = agg[k]
                a[0] += 1; a[1] += w; a[2] += u; a[3] += mk; a[4] += raw; a[5] += (ea if ea is not None else raw)
        print(f"graded {sp} {d}: {n}")
for k in sorted(agg):
    n, w, u, sm, sr, se = agg[k]
    if n < 25:
        continue
    print(f"{k[0]:<10} {k[1]:<7} {k[2]:<28} n={n:<5} hit={w / n:.1%}  book={sm / n:.1%}  model={sr / n:.1%}  "
          f"shown={se / n:.1%}  units={u:+.1f}  roi={u / n:+.1%}")

print("=" * 20, "PART B: today's boards, consistency", TODAY, "=" * 20)
for sp in SPORTS + ("NFL", "NCAAF"):
    try:
        reads = TB.load_reads(sp, TODAY)
    except Exception as e:  # noqa: BLE001
        print(sp, "reads fail", type(e).__name__); continue
    if not reads:
        print(sp, "no reads yet"); continue
    c = defaultdict(int)
    seen = defaultdict(set)
    ex = defaultdict(list)
    for r in reads:
        c["reads"] += 1
        px, mk, raw, ea = f(r.get("price")), f(r.get("p_market")), f(r.get("raw_chance")), f(r.get("earned"))
        use = str(r.get("use") or "")
        if px is None:
            c["no price"] += 1
        need = imp(px) if px is not None else 0.5425
        if ea is not None and need is not None and ea < need and (use.startswith("🟢") or use.startswith("🟡")):
            c["playable tag but earned < need"] += 1; ex["tag"].append(r)
        if ea is not None and raw is not None and ea < .5 and ea > max(raw, mk or 0) + .021:
            c["earned inflated (long shot)"] += 1
        if (r.get("money") or r.get("lock")) and px is None:
            c["💰/🔒 without a price"] += 1
        pj, ln = f(r.get("projection")), f(r.get("line"))
        if pj is not None and ln is not None and raw is not None and str(r.get("market")) in COUNT_MKTS and ln <= 1.5:
            k = int(math.floor(ln)) + 1                                   # need k or more
            pois_over = 1 - sum(math.exp(-pj) * pj ** i / math.factorial(i) for i in range(k)) if pj > 0 else 0.0
            pside = pois_over if r.get("side") == "Over" else 1 - pois_over
            if abs(pside - raw) > .15:
                c["count market: chance vs projection off 15+ pts"] += 1; ex["pois"].append((r, pside))
        if pj is not None and ln is not None and ea is not None:
            proj_side = "Over" if pj > ln else "Under"
            if proj_side != r.get("side") and abs(pj - ln) >= 1:
                c["side against its own projection by 1+"] += 1; ex["flip"].append(r)
        key = (r.get("player"), r.get("market"), r.get("line"))
        seen[key].add(r.get("side"))
        vals = r.get("values") or []
        if not vals:
            c["no game log on card"] += 1
    c["both sides listed (same player/market/line)"] = sum(1 for v in seen.values() if len(v) > 1)
    print(f"-- {sp}: " + "; ".join(f"{k}={v}" for k, v in c.items()))
    for r in ex["tag"][:4]:
        print("   tag:", r.get("player"), r.get("market"), r.get("side"), r.get("line"), r.get("price"), "use", r.get("use"),
              "earned", round(f(r.get("earned")), 3), "need", round(imp(r.get("price")) or .5425, 3))
    for r, ps in sorted(ex["pois"], key=lambda t: -abs(t[1] - f(t[0].get("raw_chance"))))[:6]:
        print("   count:", r.get("player"), r.get("market"), r.get("side"), r.get("line"), "proj", r.get("projection"),
              "chance", r.get("raw_chance"), "poisson", round(ps, 3), "book", r.get("p_market"))
    for r in ex["flip"][:4]:
        print("   flip:", r.get("player"), r.get("market"), r.get("side"), r.get("line"), "proj", r.get("projection"),
              "earned", round(f(r.get("earned")), 3))
    # long-shot ladder vs board read for the same rung
    try:
        import pocket_sgp as PS
        lad = PS.ladder(sp, TODAY)
    except Exception:  # noqa: BLE001
        lad = []
    by = {(str(r.get("player")).lower(), r.get("market"), f(r.get("line")), r.get("side")): r for r in reads}
    diffs = []
    for x in lad:
        r = by.get((str(x.get("player")).lower(), x.get("market"), f(x.get("line")), x.get("side")))
        if r is not None and f(x.get("chance")) is not None and f(r.get("chance")) is not None:
            diffs.append((abs(f(x["chance"]) - f(r["chance"])), x, r))
    big = [t for t in diffs if t[0] > .08]
    print(f"   ladder rungs {len(lad)}; same rung on the board {len(diffs)}; long-shot vs board chance off 8+ pts: {len(big)}")
    for dd, x, r in sorted(big, key=lambda t: -t[0])[:5]:
        print("   ladder:", x.get("player"), x.get("market"), x.get("side"), x.get("line"), "ladder", round(f(x["chance"]), 3),
              "board", round(f(r["chance"]), 3))
# game boards
try:
    ws = TB.winner_rows(TODAY)
except Exception as e:  # noqa: BLE001
    ws = []; print("winner rows fail", type(e).__name__)
gc = defaultdict(int)
for w in ws:
    gc[w.get("sport")] += 1
print("game board rows:", dict(gc))
if ws:
    print("game row keys:", sorted(ws[0].keys())[:40])
