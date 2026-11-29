"""research/loop_health.py -- is every part of the predict -> grade -> learn loop working today? (Nov 29)
Model data only (the job log is public): nothing from the Bet Log."""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPORTS = ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB")


def main() -> int:
    import pytz
    import model_store as MS
    import season_health as SH
    import sports
    today = datetime.now(pytz.timezone("US/Eastern")).date()
    d = today.isoformat()
    live = [sp for sp in SPORTS if sports.in_season(sp)]
    print("== Data Health checks")
    for r in SH.checks():
        print(f"  {SH.ICON.get(r['status'])} {r['name']}: {r['note']}")
    print("== Predictions: kickoff snapshots")
    for sp in live:
        try:
            dates = MS.snapshot_dates(sp)
            last = max(dates) if dates else None
            n_today = len(MS.load_snapshots(sp, [d])) if d in (dates or []) else 0
        except Exception as e:                                  # noqa: BLE001
            last, n_today = f"error {type(e).__name__}", 0
        print(f"  {sp}: latest {last}; today {n_today}")
    print("== Grading: morning reviews, last 7 days (yesterday first)")
    for sp in live:
        got = "".join("Y" if MS.load_daily_review(sp, (today - timedelta(days=i)).isoformat()) else "."
                      for i in range(1, 8))
        print(f"  {sp}: {got}")
    print("== Analyst record (public): calls still open from before yesterday")
    try:
        import analyst_ledger as AL
        cut = (today - timedelta(days=1)).isoformat()
        for sp in live:
            rows = AL.fetch_calls(sport=sp, since=(today - timedelta(days=10)).isoformat())
            old = sorted({r["date"] for r in rows if not r.get("settled_at") and r["date"] < cut})
            print(f"  {sp}: {len(rows)} calls in 10 days; open old days: {old[:6]}")
    except Exception as e:                                      # noqa: BLE001
        print("  error", type(e).__name__, str(e)[:120])
    print("== Learning")
    try:
        import calibration_corrections as CC
        for sp in ("NBA", "NFL", "NHL"):
            ages = []
            for mk in list(getattr(sports.get(sp), "market_map", {}) or {})[:4]:
                f = CC.latest_fit(sp, mk)
                ages.append(str(f.get("fitted_at"))[:10] if f else None)
            print(f"  {sp} calibration fits: {ages}")
    except Exception as e:                                      # noqa: BLE001
        print("  calibration error", type(e).__name__)
    rec = MS.get_setting("rules:scoreboard", None) or {}
    print(f"  rule scoreboard: day {rec.get('day')}, {len(rec.get('rules') or [])} rules")
    try:
        import pickem as PK
        import pickem_slip as PKS
        for app in PK.APPS:
            r = PKS.record(app, today, days=7)
            print(f"  pick'em {app}: graded days (last 7) {r['days']}, lines {r['n']}")
    except Exception as e:                                      # noqa: BLE001
        print("  pick'em error", type(e).__name__)
    try:
        import longshot_ticket as LT
        for sp in LT.SPORTS:
            h = LT.history(sp, today, days=7)
            print(f"  long-shot tickets {sp}: {len(h)} saved in 8 days, graded {sum(1 for t in h if t.get('result'))}")
    except Exception as e:                                      # noqa: BLE001
        print("  ticket error", type(e).__name__)
    au = MS.get_setting("siteaudit:last", None) or {}
    print(f"  page check: {au.get('at')} pages {au.get('pages')} failed {au.get('failed')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
