"""Archived NCAAMB finals near Dec 11 naming Tennessee / Western Illinois -- public scores only."""
import os, sys
sys.path.insert(0, os.getcwd())
import model_store as MS  # noqa: E402
import reconcile_bets as RB  # noqa: E402
import intl_hoops as I  # noqa: E402
for lg in RB.archives_for("NCAAMB"):
    rs = MS.load_results(lg, since="2026-12-09") or []
    print("ARCHIVE", lg, len(rs))
    for g in rs:
        s = f"{g.get('away_team')} @ {g.get('home_team')}"
        if "Tennessee" in s or "Illinois" in s:
            print("FINAL", g.get("date"), s, g.get("away_points"), g.get("home_points"))
fake = {"game": "Tennessee State @ Western Illinois", "slate_date": "2026-12-11", "market": "Total", "side": "Over"}
finals = []
for lg in RB.archives_for("NCAAMB"):
    finals += MS.load_results(lg, since="2026-12-09") or []
print("TEAMS", RB._teams(fake["game"]))
near = [g for g in finals if g.get("date", "")[:10] in ("2026-12-10", "2026-12-11", "2026-12-12")]
for g in near:
    a, h = RB._teams(fake["game"])
    hm = I.find_team([g["home_team"]], h, True) and I.find_team([g["away_team"]], a, True)
    sw = I.find_team([g["home_team"]], a, True) and I.find_team([g["away_team"]], h, True)
    if hm or sw:
        print("HIT", g.get("date"), g.get("away_team"), "@", g.get("home_team"))
