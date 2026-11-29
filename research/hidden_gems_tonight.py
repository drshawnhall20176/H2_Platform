"""research/hidden_gems_tonight.py -- a fresh long-shot scan of tonight's games that haven't started (Nov 28).

For each sport: every value long-shot rung still worth its price (any market, tested or not), the players ruled out
in each game, and the mechanical ticket (longshot_ticket.build). Read-only apart from the scan's own odds archive."""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import pytz
    import long_shots_scan as LSS
    import longshot_ticket as LT
    key = os.environ.get("ODDS_API_KEY", "")
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    for sport in os.environ.get("GEM_SPORTS", "NBA,NCAAF,NHL").split(","):
        try:
            res = LSS.scan(sport, day, key)
        except Exception as e:                                  # noqa: BLE001
            print(f"== {sport}: scan failed {e!r}")
            continue
        rows = res.get("rows") or []
        for r in rows:
            r.setdefault("tested", r.get("Market") in LSS.TESTED.get(sport, ()))
        print(f"\n== {sport} {day}: {res.get('games')} games not started, {len(rows)} value rungs")
        games = sorted({(r.get('time') or '', r.get('game')) for r in rows})
        outs = LT.absences(sport, [{"game": g} for _, g in games])
        for t, g in games:
            print(f"-- {t} {g} | out: {', '.join(outs.get(g) or []) or 'none listed'}")
            gr = sorted([r for r in rows if r.get("game") == g], key=lambda r: -(r.get("Honest chance") or 0))
            for r in gr[:12]:
                print("   " + json.dumps({
                    "pick": r.get("pick"), "mkt": r.get("Market"), "price": r.get("Price"),
                    "honest": round(r.get("Honest chance") or 0, 3), "book": round(r.get("Book says") or 0, 3),
                    "ev": round(r.get("EV per $1") or 0, 2), "tested": bool(r.get("tested")),
                    "agrees": LSS.agrees(r), "flags": r.get("Flags") or "",
                    "proj": r.get("Projection"), "main": r.get("Main line")}, default=str))
        t = LT.build(rows)
        print(f"TICKET {sport}: " + (json.dumps({"legs": [(l.get('pick'), l.get('Price')) for l in t['legs']],
                                                  "american": t["american"], "model_p": round(t["model_p"], 5)})
                                     if t else "none"))
        loose = LT.build(rows, min_gap=0.03, min_legs=3)
        if loose and loose != t:
            print(f"LOOSE {sport}: {[(l.get('pick'), l.get('Price')) for l in loose['legs']]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
