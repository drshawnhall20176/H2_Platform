"""Health alert (Dec 1, owner: "if there is something broken inform me, so if there is something other than green in
data health"). Prints everything on the Data Health page that isn't green: the data-freshness checks (season_health)
and today's morning health check (health_check: jobs, grading, data, switch-offs, credits). Counts and statuses only
-- nothing from the Bet Log (the Actions log is public)."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
import pytz

print("=== HEALTH START ===")
today = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
bad = 0
try:
    import season_health as SH
    rows = SH.checks()
    for r in rows:
        if r.get("status") != "ok":
            bad += 1
            print(f"{SH.ICON.get(r['status'], '?')} Data: {r.get('name')} — {r.get('note')}")
    print(f"data checks: {len(rows)} run, {sum(r.get('status') != 'ok' for r in rows)} not green")
except Exception as e:                                          # noqa: BLE001
    bad += 1
    print(f"⚠️ Data checks couldn't run: {type(e).__name__}")
try:
    import health_check as HC
    import model_store as MS
    rec = MS.get_setting(HC.KEY, None) or {}
    if rec.get("day") != today:
        bad += 1
        print(f"⚠️ Morning health check: none saved for today yet (last: {rec.get('day') or 'never'})")
    else:
        mark = {"error": "❌", "warn": "⚠️"}
        for i in rec.get("items") or []:
            if i.get("level") in mark:
                bad += 1
                print(f"{mark[i['level']]} {i.get('area')}: {i.get('text')}")
        print(f"morning health check: {rec.get('state')} at {rec.get('at')}")
except Exception as e:                                          # noqa: BLE001
    bad += 1
    print(f"⚠️ Morning health check couldn't be read: {type(e).__name__}")
print("ALL GREEN" if not bad else f"NOT GREEN: {bad} item(s)")
print("=== HEALTH END ===")
