"""research/fade_nhl.py (Dec 6): (1) the FADE of the clearly losing lean types, split into older / newer halves at -110;
(2) what an NHL game record carries, so puck-line prices can be judged. Model data only."""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import model_store as MS
    import pick_records as PR
    sl = {("NBA", "Total"): [], ("NCAAF", "Spread"): [], ("NCAAMB", "Total"): [], ("NBA", "Total|Over"): []}
    for lg in ("NBA", "NCAAF", "NCAAMB"):
        for r in MS.load_game_picks(lg) or []:
            g = PR.grade_lean(r)
            day = str(r.get("kickoff") or "")[:10]
            for mk in ("Total", "Spread"):
                if (lg, mk) in sl and g.get(mk) in ("win", "loss"):
                    sl[(lg, mk)].append((day, g[mk] == "loss"))          # the fade wins when the lean loses
                    if lg == "NBA" and mk == "Total":
                        mt, lt = PR._num(r.get("model_total")), PR._num(r.get("line_total") or r.get("close_total"))
                        if mt is not None and lt is not None and mt > lt:
                            sl[("NBA", "Total|Over")].append((day, g[mk] == "loss"))
    for k, xs in sl.items():
        days = sorted({d for d, _ in xs})
        if not days:
            continue
        mid = days[len(days) // 2]
        for name, part in (("OLD", [w for d, w in xs if d < mid]), ("NEW", [w for d, w in xs if d >= mid]),
                           ("POST-DEC1", [w for d, w in xs if d >= "2026-12-01"])):
            n, w = len(part), sum(part)
            roi = (w * (100 / 110) - (n - w)) / n if n else 0
            print(f"FADE {k} {name}: n={n} fade_hit={w / n if n else 0:.3f} roi@-110={roi:+.3f}")
    recs = MS.load_game_picks("NHL") or []
    keys = defaultdict(int)
    for r in recs[-200:]:
        for kk, v in r.items():
            if v is not None:
                keys[kk] += 1
    print("NHL record fields:", sorted(keys))
    pr = [k for k in keys if "price" in k or "odds" in k or "ml" in k.lower()]
    print("NHL price-like fields:", pr)
    for r in recs[-3:]:
        print("NHL sample:", {k: r.get(k) for k in pr + ["home_spread", "model_margin", "kickoff"]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
