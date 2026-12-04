"""Dec 4: why Sharks @ Islanders isn't in Today's NHL game rows (model fields only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import model_store as MS
import todays_best as TB
recs = [r for r in MS.load_game_picks("NHL") if str(r.get("kickoff") or "")[:10] == "2026-12-05"]
for r in recs:
    print(r.get("away"), "@", r.get("home"), {k: r.get(k) for k in ("home_p", "model_home_p", "p_home", "model_margin", "fair_home", "graded", "final_home", "id", "game_id", "pick_date")},
          "home_p_fn", TB._home_p(r, "NHL"))
a = MS.game_picks_by_sport(["NHL"], ungraded=True, day="2026-12-04")
print("by_sport day", [(p.get("away"), p.get("home")) for p in MS.picks_of(a, "NHL")])
