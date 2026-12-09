"""research/gamecal_window.py -- Dec 9 trace audit. NBA model totals still run ~5 high after the morning correction
(last 14 days). Is the 45-day window too slow? Walk forward over the last 40 days: each day, fit game_calibration on
the W days before it only, correct that day's games, score bias and MAE of the total (and the margin slope) against the
market's closing total. Model data only."""
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game_calibration as GC  # noqa: E402
import model_store as MS  # noqa: E402

TODAY = date.today()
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
    days = sorted({str(r["kickoff"])[:10] for r in recs if str(r["kickoff"])[:10] >= (TODAY - timedelta(days=40)).isoformat()})
    mkt = [(r.get("close_total") or r.get("line_total")) - (r["final_home"] + r["final_away"]) for r in recs
           if str(r["kickoff"])[:10] in days and (r.get("close_total") or r.get("line_total"))]
    print(f"{lg}: graded={len(recs)} test days={len(days)}  market close total bias={sum(mkt)/max(len(mkt),1):+.2f} "
          f"MAE={sum(abs(x) for x in mkt)/max(len(mkt),1):.2f} (n={len(mkt)})")
    for W, ktot, cap in ((45, GC.K_TOT, GC.TOTAL_MAX_SHARE), (30, GC.K_TOT, GC.TOTAL_MAX_SHARE),
                         (21, GC.K_TOT, GC.TOTAL_MAX_SHARE), (14, GC.K_TOT, GC.TOTAL_MAX_SHARE), (21, 10, 0.06), (14, 10, 0.06)):
        GC.K_TOT, GC.TOTAL_MAX_SHARE = ktot, cap
        errs, raws, n_used = [], [], 0
        recent = []
        for d in days:
            prior = [r for r in recs if str(r["kickoff"])[:10] < d]
            f = GC.fit(prior, d, days=W)
            for r in recs:
                if str(r["kickoff"])[:10] != d or r.get("model_total_raw") is None:
                    continue
                act = r["final_home"] + r["final_away"]
                _, t = GC.apply(lg, r.get("model_margin_raw", 0.0), r["model_total_raw"], cal=f)
                errs.append(t - act)
                raws.append(r["model_total_raw"] - act)
                if d >= (TODAY - timedelta(days=14)).isoformat():
                    recent.append(t - act)
                n_used += 1
        if errs:
            print(f"   W={W:>2} K_TOT={ktot:>2}: corrected bias={sum(errs)/len(errs):+.2f} MAE={sum(abs(e) for e in errs)/len(errs):.2f} "
                  f"| last14 bias={sum(recent)/max(len(recent),1):+.2f} | raw bias={sum(raws)/len(raws):+.2f} "
                  f"MAE={sum(abs(e) for e in raws)/len(raws):.2f} n={n_used}")
    GC.K_TOT, GC.TOTAL_MAX_SHARE = 30, 0.06
    # weekly drift of the raw total bias
    wk = {}
    for r in recs:
        if r.get("model_total_raw") is None:
            continue
        d = date.fromisoformat(str(r["kickoff"])[:10])
        w = (TODAY - d).days // 7
        wk.setdefault(w, []).append(r["model_total_raw"] - r["final_home"] - r["final_away"])
    print("   raw total bias by week ago:", " ".join(f"{w}w:{sum(v)/len(v):+.1f}({len(v)})" for w, v in sorted(wk.items())[:10]))
