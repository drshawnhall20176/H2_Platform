"""research/nhl_puck.py (Dec 6): NHL puck-line leans graded at their real prices, older / newer halves. Model data."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def dec(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    return None if -100 < a < 100 else 1 + (a / 100 if a > 0 else 100 / -a)


def main() -> int:
    import model_store as MS
    import pick_records as PR
    xs = []
    for r in MS.load_game_picks("NHL") or []:
        res = PR.grade_lean(r).get("Spread")
        mm, hs = PR._num(r.get("model_margin")), PR._num(r.get("home_spread"))
        if res not in ("win", "loss") or mm is None or hs is None or mm + hs == 0:
            continue
        home = mm + hs > 0
        d = dec(r.get("spread_price") if home else r.get("spread_away_price"))
        if d is None:
            continue
        side_line = hs if home else -hs
        xs.append((str(r.get("kickoff"))[:10], res == "win", d, "plus1.5" if side_line > 0 else "minus1.5"))
    days = sorted({x[0] for x in xs})
    mid = days[len(days) // 2] if days else ""
    for lab, f in (("ALL", lambda x: True), ("+1.5 side", lambda x: x[3] == "plus1.5"),
                   ("-1.5 side", lambda x: x[3] == "minus1.5")):
        for half, g in (("OLD", lambda x: x[0] < mid), ("NEW", lambda x: x[0] >= mid), ("BOTH", lambda x: True)):
            p = [x for x in xs if f(x) and g(x)]
            n = len(p)
            if not n:
                continue
            w = sum(x[1] for x in p)
            u = sum((x[2] - 1) if x[1] else -1 for x in p)
            need = sum(1 / x[2] for x in p) / n
            print(f"NHL {lab} {half}: n={n} hit={w / n:.3f} need={need:.3f} units={u:+.1f} roi={u / n:+.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
