"""Read-only: did back-to-backs / rest / road trips move the final margin against the model's projection? Aggregates."""
import os, sys, statistics as stt
from datetime import date
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import model_store as MS
sys.path.insert(0, os.path.join(HERE, "tools")); import rest_travel as RT
for sp in ("NBA", "NHL", "NCAAMB"):
    picks = [p for p in (MS.load_game_picks(sp) or []) if p.get("final_home") is not None and p.get("model_margin") is not None]
    res = MS.load_results(sp) or []
    buckets = {}
    for p in picks:
        d = RT._d(str(p.get("kickoff") or "")[:10]) or RT._d(p.get("date"))
        if d is None:
            continue
        # results dates are ET days; kickoff is UTC -- use the results' own date for the game when it matches
        resid = (float(p["final_home"]) - float(p["final_away"])) - float(p["model_margin"])
        h = RT.context(res, p["home"], d, True); a = RT.context(res, p["away"], d, False)
        for k, v in (("home b2b", h["b2b"] and not a["b2b"]), ("away b2b", a["b2b"] and not h["b2b"]),
                     ("both b2b", h["b2b"] and a["b2b"]), ("neither", not h["b2b"] and not a["b2b"]),
                     ("away road trip 3+", a["road_trip"] >= 3), ("home rested 2+ more", (h["rest"] or 0) - (a["rest"] or 0) >= 2),
                     ("away rested 2+ more", (a["rest"] or 0) - (h["rest"] or 0) >= 2)):
            if v:
                buckets.setdefault(k, []).append(resid)
    print(f"== {sp}: {len(picks)} graded game picks", flush=True)
    for k, v in buckets.items():
        if len(v) >= 5:
            se = stt.pstdev(v) / len(v) ** 0.5
            print(f"  {k}: n={len(v)} home margin vs model {stt.mean(v):+.2f} (se {se:.2f})")
