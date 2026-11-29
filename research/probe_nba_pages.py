"""research/probe_nba_pages.py -- why Soft Spots and Alt lines show nothing for tonight's NBA (Nov 29)."""
import os
import sys
import traceback
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pytz
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    import position_data as PD
    import todays_best as TB
    import alt_hits as AH
    for name, fn in (("PD.list_games NBA", lambda: PD.list_games("NBA", day)),
                     ("PD.list_games NFL", lambda: PD.list_games("NFL", day)),
                     ("TB.load_reads NBA", lambda: TB.load_reads("NBA", day)),
                     ("TB.load_all_props NBA", lambda: TB.load_all_props("NBA", day))):
        try:
            v = fn()
            print(name, "->", type(v).__name__, len(v) if v is not None else None, str(v)[:300] if v else "")
        except Exception:
            print(name, "FAILED"); traceback.print_exc()
    try:
        rows = TB.load_reads("NBA", day) or TB.load_all_props("NBA", day)
        rs = AH.for_day("NBA", day, rows)
        print("AH.for_day NBA ->", len(rs or []))
    except Exception:
        print("AH.for_day FAILED"); traceback.print_exc()
    return 0


if __name__ == "__main__":
    sys.exit(main())
