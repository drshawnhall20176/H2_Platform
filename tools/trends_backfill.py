"""tools/trends_backfill.py -- fill the Trends Finder's store now (Nov 29): grade each props sport's saved reads over
the review's own window (30 days; 60 for football) and keep them (trends.save_days). The morning review keeps it
current from here. Counts only in the log."""
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pytz
    import daily_review as DR
    import model_store as MS
    import sports
    import trends as TR
    today = datetime.now(pytz.timezone("US/Eastern")).date()
    for sp in ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB"):
        if not sports.in_season(sp):
            continue
        back = DR.WEEKLY_TREND_DAYS if sp in ("NFL", "NCAAF") else DR.TREND_DAYS
        since = (today - timedelta(days=back)).isoformat()
        dates = [d for d in MS.snapshot_dates(sp) if since <= d < today.isoformat()]
        g = DR.grade_dates(sp, dates)
        n = TR.save_days(sp, g)
        print(sp, f"{len(dates)} slates, {n} days kept, {sum(len(TR.compact(v)) for v in g.values())} graded reads",
              flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
