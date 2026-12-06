"""research/pp_nfl.py (Dec 6): today's PrizePicks NFL legs for the 1 PM games -- model chance vs the app's need. Model data."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pickem_slip as PKS
    day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
    b = PKS.board("prizepicks", day) or {}
    legs = [x for x in (b.get("latest") or []) if x.get("sport") == "NFL" and "T18:00" in str(x.get("kickoff"))]
    print("PP NFL 1PM legs:", len(legs), "saved", b.get("at"))
    legs.sort(key=lambda x: -(float(x.get("chance") or 0)))
    for x in legs[:60]:
        print(f"L {float(x.get('chance') or 0):.3f} need{float(x.get('needed') or 0):.3f} basis={x.get('basis')} "
              f"far={x.get('far')} blocked={x.get('blocked')} flag={x.get('flag')} {x.get('game')} | {x.get('player')} "
              f"{x.get('market')} {x.get('side')} {x.get('app_line')} (books {x.get('book_line')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
