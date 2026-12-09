"""research/margin_shrink_test.py -- Dec 9: the scale knob can't close the NBA margin gap (model miss 10.98 vs market
10.64). Would pulling the shown model margin toward the market line help, the way props are pulled (line + k x gap)?
Grid of k on the last 35 days (corrected margins as shown), first half to pick k, second half to check it. Model data."""
import json, os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
TODAY = date.today()
for lg in ("NBA", "NCAAMB", "NHL"):
    with MS._conn(None) as (con, ph):
        cur = con.cursor()
        cur.execute("SELECT payload, final_home, final_away FROM game_picks WHERE sport=%s AND kickoff >= %s "
                    "AND final_home IS NOT NULL", [lg, (TODAY - timedelta(days=35)).isoformat()])
        rows = []
        for payload, fh, fa in cur.fetchall():
            p = json.loads(payload)
            if p.get("line") is None or p.get("model_margin") is None:
                continue
            rows.append((str(p["kickoff"])[:10], float(p["model_margin"]), float(p["line"]), fh - fa))
    rows.sort()
    half = len(rows) // 2
    def mae(rs, k):
        return sum(abs(l + k * (m - l) - a) for _, m, l, a in rs) / len(rs)
    grid = [i / 10 for i in range(0, 11)]
    best = min(grid, key=lambda k: mae(rows[:half], k))
    print(f"{lg}: n={len(rows)}  " + " ".join(f"k{k}:{mae(rows, k):.2f}" for k in grid))
    print(f"   picked on first half k={best}; second half: model(k=1) {mae(rows[half:], 1):.2f}  k={best} {mae(rows[half:], best):.2f}  market(k=0) {mae(rows[half:], 0):.2f}")
