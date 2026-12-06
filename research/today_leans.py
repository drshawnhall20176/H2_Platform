"""research/today_leans.py (Dec 6): today's NBA / NCAAMB games in the road-mid-gap or underdog lean slices. Model data."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import model_store as MS
    import rule_scoreboard as RS
    now = datetime.now(timezone.utc)
    day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
    for lg in RS.LEAN_SPORTS:
        for r in MS.load_game_picks(lg, since=day) or []:
            k = str(r.get("kickoff") or "")
            if k[:10] < day or k[:10] > (now + timedelta(hours=30)).strftime("%Y-%m-%d"):
                continue
            _, keys = RS.lean_slices(r, lg)
            if keys:
                hs = r.get("home_spread")
                mm = r.get("model_margin")
                print(f"{lg} {k} {r.get('away')} @ {r.get('home')} home_spread={hs} model_home_by={mm} -> {keys}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
