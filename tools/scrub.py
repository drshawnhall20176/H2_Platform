"""Dec 4: the NHL schedule board's shape, and which NHL games the Today game cards (winner rows) hold."""
import os, sys, json; sys.path.insert(0, os.getcwd())
import schedule_board as SB
import todays_best as TB
res = SB.todays_schedule("NHL", "2026-12-04")
def shape(x, d=0):
    if isinstance(x, dict):
        if "home" in x: return f"GAME {x.get('away')} @ {x.get('home')}"
        return {str(k): shape(v, d + 1) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [shape(v, d + 1) for v in x]
    return x
print("board", json.dumps(shape(res), default=str)[:1500])
w = [x for x in TB.winner_rows("2026-12-04") if x.get("sport") == "NHL"]
print("winner rows NHL", len(w), [((x.get("_rec") or {}).get("away"), (x.get("_rec") or {}).get("home"), (x.get("_rec") or {}).get("kickoff")) for x in w])
import model_store as MS
recs = [r for r in MS.load_game_picks("NHL") if str(r.get("kickoff") or "")[:10] in ("2026-12-04", "2026-12-05")]
print("game picks NHL", [(r.get("away"), r.get("home"), r.get("kickoff"), r.get("line_total"), r.get("home_ml")) for r in recs])
