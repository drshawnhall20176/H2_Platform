"""Dec 1: dry run of the long-shot finder (pocket_sgp.py) on today's real alt ladders. Read-only: scans, prints, saves
nothing."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime
import pytz
import long_shots_scan as LSS
import pocket_sgp as PS
import sports

day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
api = os.environ.get("ODDS_API_KEY", "")
print("=== FINDER START ===")
for sp in ("NBA", "NHL", "NCAAF", "NFL"):
    if not sports.in_season(sp):
        continue
    try:
        res = LSS.scan(sp, day, api)
    except Exception as e:
        print(sp, "scan failed", type(e).__name__, e)
        continue
    lad = res.get("ladder") or []
    b = PS.board(lad)
    print(f"--- {sp}: games {res.get('games')}, ladder rungs {len(lad)}, with team {sum(1 for r in lad if r.get('Team'))}, "
          f"singles {len(b['singles'])}, parlays {len(b['parlays'])}")
    for s in b["singles"][:5]:
        print(f"  S {s['time']} {s['pick']} {s['Price']:+.0f} honest {s['Honest chance']:.0%} ev {s['EV per $1']:+.2f}")
    for t in b["parlays"][:3]:
        print(f"  P {t['time']} {t['game']}: {t['american']:+d} fair {t['fair_american']:+d}")
        for x in t["legs"]:
            print(f"     {x['role'][:6]} {x['pick']} ({x.get('Team')}) {x['Price']:+.0f} {x['Honest chance']:.0%}")
print("=== FINDER END ===")
