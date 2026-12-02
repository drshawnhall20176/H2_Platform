"""Dec 2 evening: the strongest pick'em legs right now (model reads, not bets): top lines per app, not started."""
from datetime import datetime, timezone
import pickem as PK, pickem_slip as PKS
day = "2026-12-02"
now = datetime.now(timezone.utc)
for app in ("pick6", "prizepicks", "underdog"):
    b = PKS.board(app, day) or {}
    legs = []
    for x in b.get("latest") or []:
        if x.get("basis") != "books" or x.get("far") or x.get("blocked"):
            continue
        try:
            k = datetime.fromisoformat(str(x.get("kickoff")).replace("Z", "+00:00"))
            if k <= now:
                continue
        except Exception:
            pass
        legs.append(x)
    legs.sort(key=lambda x: -(x.get("chance") or 0))
    print(f"== {app}: board {b.get('at')}, {len(legs)} live books-checked lines")
    for x in legs[:22]:
        print(f"  {x.get('chance'):.3f} need {x.get('needed')} | {x.get('sport')} | {x.get('player')} | {x.get('market')} {x.get('side')} {x.get('app_line')} | book line {x.get('book_line')} | {x.get('game')} | {str(x.get('kickoff'))[:16]}")
