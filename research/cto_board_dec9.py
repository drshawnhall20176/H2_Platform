"""research/cto_board_dec9.py -- CTO method steps 1/2/4 for Dec 9 evening: the platform's own card (Today's picks with
their tags and pick-type records) for NHL + NCAAMB, and the model's read on tonight's sharp-scan candidates. Model data."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_view as MV  # noqa: E402
import todays_best as TB  # noqa: E402
day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
for sp in ("NHL", "NCAAMB"):
    rows = TB.winner_rows(day, leagues=[sp]) or []
    print(f"===== {sp} card: {len(rows)} rows")
    for r in rows[:25]:
        print("  CARD", {k: r.get(k) for k in ("game", "player", "market", "side", "line", "price", "book", "chance",
                                                 "use", "tag", "type", "record", "why", "kickoff") if r.get(k) not in (None, "")})
want = {"NHL": [("nico hischier", "Shots on Goal"), ("nick paul", "Shots on Goal"), ("connor brown", "Shots on Goal"),
                ("luca cagnoni", "Shots on Goal"), ("william nylander", "Shots on Goal"), ("lucas raymond", "Shots on Goal"),
                ("luke hughes", "Shots on Goal"), ("arseny gritsyuk", "Shots on Goal"), ("alex wennberg", "Shots on Goal"),
                ("brandt clarke", "Shots on Goal"), ("auston matthews", "Shots on Goal"), ("jack hughes", "Shots on Goal")]}
for sp, xs in want.items():
    rd = MV.latest_reads(sp, day)
    print(f"===== {sp} reads: {len(rd)}")
    for p, m in xs:
        r = rd.get((p, m))
        print("  READ", p, m, None if not r else {k: r.get(k) for k in ("line", "projection", "side", "chance", "use_tag", "ts")})
