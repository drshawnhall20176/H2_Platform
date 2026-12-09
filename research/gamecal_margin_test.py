"""research/gamecal_margin_test.py -- Dec 9 (owner: fix visible margin bias today if it tests out). The margin scale is
shrunk toward 1.0 by n/(n+K), K=150, so NBA (raw slope 0.74) only gets 0.84 and NCAAMB is capped near 1.40. Walk forward
over the last 35 days: each day fit on the games before it only, correct that day's margins, and score against what
happened -- margin miss (MAE), slope of actual on corrected (1.0 = right-sized), and the market's own miss for scale.
Model data only."""
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game_calibration as GC  # noqa: E402
import model_store as MS  # noqa: E402

TODAY = date.today()


def slope(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else float("nan")


for lg in ("NBA", "NCAAMB", "NHL"):
    recs = []
    with MS._conn(None) as (con, ph):
        cur = con.cursor()
        cur.execute("SELECT payload, final_home, final_away FROM game_picks WHERE sport=%s AND kickoff >= %s "
                    "AND final_home IS NOT NULL", [lg, (TODAY - timedelta(days=120)).isoformat()])
        for payload, fh, fa in cur.fetchall():
            p = json.loads(payload)
            p["final_home"], p["final_away"] = fh, fa
            recs.append(p)
    days = sorted({str(r["kickoff"])[:10] for r in recs if str(r["kickoff"])[:10] >= (TODAY - timedelta(days=35)).isoformat()})
    test = [r for r in recs if str(r["kickoff"])[:10] in days and r.get("model_margin_raw", r.get("model_margin")) is not None]
    mk = [(-r["line"] if False else r.get("line")) for r in test]
    # market margin: 'line' is the home margin implied by the spread (same sign as model_margin) -- check both signs
    act = [r["final_home"] - r["final_away"] for r in test]
    have = [(l, a) for l, a in zip(mk, act) if l is not None]
    if have:
        m1 = sum(abs(l - a) for l, a in have) / len(have)
        m2 = sum(abs(-l - a) for l, a in have) / len(have)
        print(f"{lg}: test games={len(test)} days={len(days)}  market margin MAE={min(m1, m2):.2f} "
              f"(sign {'as-is' if m1 <= m2 else 'flipped'}) slope={slope([l if m1 <= m2 else -l for l, _ in have], [a for _, a in have]):.2f}")
    for K, W, rng in ((150, 45, (0.6, 1.5)), (75, 45, (0.6, 1.5)), (40, 45, (0.6, 1.5)), (75, 30, (0.6, 1.5)),
                      (40, 30, (0.6, 1.5)), (40, 45, (0.5, 1.7))):
        GC.K, GC.SCALE_RANGE = K, rng
        cm, am, rm, scales = [], [], [], []
        for d in days:
            prior = [r for r in recs if str(r["kickoff"])[:10] < d]
            f = GC.fit(prior, d, days=W)
            scales.append(f["scale"])
            for r in recs:
                if str(r["kickoff"])[:10] != d:
                    continue
                raw = r.get("model_margin_raw", r.get("model_margin"))
                if raw is None:
                    continue
                m, _ = GC.apply(lg, raw, None, cal=f)
                cm.append(m)
                rm.append(raw)
                am.append(r["final_home"] - r["final_away"])
        if cm:
            print(f"   K={K:>3} W={W} range={rng}: corrected MAE={sum(abs(m - a) for m, a in zip(cm, am)) / len(cm):.2f} "
                  f"slope={slope(cm, am):.2f} | raw MAE={sum(abs(m - a) for m, a in zip(rm, am)) / len(rm):.2f} "
                  f"slope={slope(rm, am):.2f} | scale used {min(scales):.2f}-{max(scales):.2f} n={len(cm)}")
    GC.K, GC.SCALE_RANGE = 150, (0.6, 1.5)
