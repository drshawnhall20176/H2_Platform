"""research/regrade_pro_games.py -- Dec 4: repair game grades the old matcher got wrong (NBA / NHL / WNBA).

The old hoops_grade let "New York" + "Sharks" match the Sharks' game at the Rangers for a game at the Islanders, a day
either side, before the game was played. For every graded pro game pick: a game not played yet is ungraded; a game
whose own-day, same-team result (intl_picks._pro_same) has another score is regraded with it; a game with no such
result is ungraded (the next capture grades it properly when its result is in). Prints public game info and counts.
Set REGRADE_WRITE=1 to write; otherwise it only reports.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import intl_picks as IP  # noqa: E402
import model_store as MS  # noqa: E402

WRITE = os.environ.get("REGRADE_WRITE") == "1"
now = datetime.now(timezone.utc)
for lg in IP.PRO_LEAGUES:
    picks = [p for p in MS.load_game_picks(lg) if p.get("final_home") is not None]
    results = MS.load_results(lg)
    by_day = {}
    for g in results:
        by_day.setdefault(str(g.get("date"))[:10], []).append(g)
    ok = fixed = cleared = 0
    for p in picks:
        ko = datetime.fromisoformat(str(p["kickoff"]).replace("Z", "+00:00"))
        if ko.tzinfo is None:
            ko = ko.replace(tzinfo=timezone.utc)
        game = f"{p.get('away')} @ {p.get('home')} {str(p['kickoff'])[:16]}"
        if ko > now - timedelta(hours=IP.GRADE_AFTER_H):
            print(f"  {lg} NOT PLAYED, graded {p['final_away']:g}-{p['final_home']:g}: {game} -> clear")
            cleared += 1
            if WRITE:
                MS.ungrade_game_pick(lg, p["game_id"])
            continue
        hit = None
        for d in IP._game_days(p["kickoff"]):
            for g in by_day.get(d.isoformat(), []):
                if IP._pro_same(g["home_team"], p["home"]) and IP._pro_same(g["away_team"], p["away"]):
                    hit = (g["home_points"], g["away_points"])
                elif IP._pro_same(g["home_team"], p["away"]) and IP._pro_same(g["away_team"], p["home"]):
                    hit = (g["away_points"], g["home_points"])
        if hit is None:
            print(f"  {lg} no same-day result, graded {p['final_away']:g}-{p['final_home']:g}: {game} -> clear")
            cleared += 1
            if WRITE:
                MS.ungrade_game_pick(lg, p["game_id"])
        elif (float(hit[0]), float(hit[1])) != (float(p["final_home"]), float(p["final_away"])):
            print(f"  {lg} WRONG {p['final_away']:g}-{p['final_home']:g}, right {hit[1]:g}-{hit[0]:g}: {game}")
            fixed += 1
            if WRITE:
                MS.grade_game_pick(lg, p["game_id"], hit[0], hit[1], "home" if hit[0] > hit[1] else "away")
        else:
            ok += 1
    print(f"{lg}: graded {len(picks)} | right {ok} | wrong score fixed {fixed} | cleared {cleared} | write={WRITE}")
