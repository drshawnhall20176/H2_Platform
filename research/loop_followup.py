"""research/loop_followup.py -- follow-ups from loop_health (Nov 29). Model data only."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import calibration_corrections as CC
    import longshot_ticket as LT
    import sports
    for sp in ("NFL", "NBA"):
        h = CC.fit_history(sp)
        mk = sorted({r.get("market") for r in h})
        print(sp, "fits:", len(h), "markets:", mk[:12], "latest:", max((str(r.get("fitted_at"))[:10] for r in h), default=None))
        print("   market_map keys:", list(getattr(sports.get(sp), "market_map", {}) or {})[:8])
    for sp, d in (("NBA", "2026-11-28"), ("NCAAF", "2026-11-28")):
        t = LT.saved(sp, d)
        print(sp, d, "result:", (t or {}).get("result"),
              [(l.get("pick"), l.get("Hit"), l.get("Actual")) for l in (t or {}).get("legs") or []])
        t2 = LT.grade(sp, d)
        print("   regrade ->", (t2 or {}).get("result"), [(l.get("pick"), l.get("Hit")) for l in (t2 or {}).get("legs") or []])
    import analyst_publisher as AP
    print("analyst default sports:", getattr(AP, "default_sports", lambda: "n/a")() if hasattr(AP, "default_sports") else "see code")
    return 0


if __name__ == "__main__":
    sys.exit(main())
