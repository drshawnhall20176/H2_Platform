"""research/pp_cbb_noon.py (Dec 6): PrizePicks + Pick6 NCAAMB legs for games tipping 12:00-12:59 PM ET. Model data."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pickem_slip as PKS
    day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
    for app in ("prizepicks", "pick6"):
        b = PKS.board(app, day) or {}
        legs = [x for x in (b.get("latest") or []) if x.get("sport") == "NCAAMB" and "T17:" in str(x.get("kickoff"))]
        print(f"== {app}: {len(legs)} noon NCAAMB legs, saved {b.get('at')}")
        legs.sort(key=lambda x: -(float(x.get("chance") or 0)))
        for x in legs[:30]:
            print(f"L {float(x.get('chance') or 0):.3f} basis={x.get('basis')} far={x.get('far')} blocked={x.get('blocked')} "
                  f"{x.get('flag') or ''} {x.get('game')} | {x.get('player')} {x.get('market')} {x.get('side')} "
                  f"{x.get('app_line')} (books {x.get('book_line')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
