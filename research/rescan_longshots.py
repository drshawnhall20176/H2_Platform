"""research/rescan_longshots.py -- run the long-shot scan now (forced), then show each sport's ticket (Nov 29)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    from datetime import datetime
    import pytz
    import long_shots_scan as LSS
    import longshot_ticket as LT
    out = LSS.run(force=True)
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    for sp in ("NFL", "NBA", "NHL", "NCAAF"):
        v = out.get(sp)
        print(sp, {k: v[k] for k in ("games", "value_rungs")} if isinstance(v, dict) and "games" in v else v)
        rec = LSS.load(sp, day, live=False) or {}
        td = [r for r in rec.get("rows") or [] if r.get("Market") == "Anytime TD"]
        print("   anytime TD rows:", len(td), [(r.get("Player"), int(r.get("Price") or 0), round(r.get("Honest chance") or 0, 3))
                                         for r in td[:8]])
        t = LT.saved(sp, day)
        print("   ticket:", None if not t else [(l.get("pick"), l.get("Price"), round(l.get("Honest chance") or 0, 3),
                                                  l.get("game")) for l in t["legs"]], "" if not t else t.get("american"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
