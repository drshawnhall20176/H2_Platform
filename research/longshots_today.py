"""research/longshots_today.py -- why today's long-shot ticket has or hasn't formed, per sport (Nov 29). Model data only."""
import os
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pytz
    import long_shots_scan as LSS
    import longshot_ticket as LT
    import model_store as MS
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    for sp in ("NFL", "NBA", "NHL", "NCAAF"):
        s = MS.get_setting(f"longshots:{sp}:{day}") or {}
        rows = s.get("rows") or []
        t = LT.saved(sp, day)
        print(f"== {sp} scan at {s.get('at')} games={s.get('games')} rows={len(rows)} saved ticket={'yes' if t else 'no'}")
        why = Counter()
        games_ok = set()
        for r in rows:
            if not r.get("tested"):
                why["untested market"] += 1
            elif r.get("Flags"):
                why["flagged: " + str(r.get("Flags"))[:40]] += 1
            elif (r.get("Honest chance") or 0) - (r.get("Book says") or 0) < LT.MIN_GAP:
                why["gap under 5 pts"] += 1
            elif not LSS.agrees(r):
                why["model and book disagree on his normal night"] += 1
            else:
                why["ELIGIBLE"] += 1
                games_ok.add(r.get("game"))
        print("   markets:", dict(Counter(r.get("Market") for r in rows).most_common(8)))
        print("   tested rows:", sum(1 for r in rows if r.get("tested")), "| reasons:", dict(why.most_common(8)))
        print("   games with an eligible leg:", len(games_ok), sorted(games_ok)[:8])
        for r in sorted([r for r in rows if r.get("tested")], key=lambda r: -(r.get("Honest chance") or 0))[:8]:
            print("     ", r.get("pick"), r.get("Price"), round(r.get("Honest chance") or 0, 3), round(r.get("Book says") or 0, 3),
                  "agrees" if LSS.agrees(r) else "disagrees", r.get("Flags") or "", r.get("game"), r.get("time"))
        b = LT.build(rows)
        loose = LT.build(rows, min_gap=0.03)
        print("   ticket now:", None if not b else [(l["pick"], l["Price"]) for l in b["legs"]])
        print("   ticket at a 3-pt gap:", None if not loose else [(l["pick"], l["Price"]) for l in loose["legs"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
