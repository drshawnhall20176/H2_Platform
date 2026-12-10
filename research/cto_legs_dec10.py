"""research/cto_legs_dec10.py -- CTO step 4 for the Dec 10 PrizePicks legs: the platform's read (game, team) and the
injury report for each player. Model data only."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import injury_check as IC  # noqa: E402
import model_view as MV    # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
want = [("NHL", "Viggo Bjorck"), ("NBA", "Giannis Antetokounmpo"), ("NBA", "Matisse Thybulle"),
        ("NBA", "Josh Giddey"), ("NBA", "VJ Edgecombe"), ("NBA", "Darius Garland")]
cache = {}
for sk, name in want:
    rd = cache.setdefault(sk, MV.latest_reads(sk, day))
    xs = [r for (p, m), r in rd.items() if p == MV.norm_name(name)]
    print(f"{sk} {name}: {len(xs)} reads")
    for r in xs[:8]:
        print(f"  READ {r.get('market')} line={r.get('line')} side={r.get('side')} chance={r.get('chance')} "
              f"game={r.get('game')} team={r.get('team')} kickoff={r.get('kickoff')} flags={r.get('flags')}")
    try:
        print(f"  INJURY {IC.status(sk, name)}")
    except Exception as e:  # noqa: BLE001
        print(f"  INJURY error {type(e).__name__}")
