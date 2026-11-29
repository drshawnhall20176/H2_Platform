"""research/learn_state.py -- what the props model has learned, per sport, right now (Nov 29). Model data only."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import calibration as CAL
    import model_store as MS
    for sp in ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB"):
        print(f"== {sp}")
        print("  honest factor s:", CAL.factor(sp), " side factors:", CAL.side_factors(sp))
        print("  trust:", CAL.trust(sp), " market trusts:", CAL.market_trusts(sp))
        for k in (CAL._side_key(sp, "Over"), CAL._side_key(sp, "Under"), CAL._trust_key(sp)):
            h = CAL.factor_history(k)
            print(f"  history {k}: {len(h)} changes, last {h[-1] if h else None}")
        t = [x for x in MS.list_tuning() if x.get("sport") == sp]
        b = [x for x in getattr(MS, "list_blend", lambda **k: [])(active_only=True) if x.get("sport") == sp]
        print(f"  active tunings {len(t)}: {[(x['market'], round(float(x['factor']), 3)) for x in t][:8]}")
        print(f"  active model weights {len(b)}: {[(x['market'], round(float(x['w']), 2)) for x in b][:8]}")
        rep = MS.load_daily_review(sp, max(MS.daily_review_mornings(sp) or [""]) or "") or {}
        cal = rep.get("calibration") or {}
        print(f"  latest review {max(MS.daily_review_mornings(sp) or ['none'])}: graded n {cal.get('n')}, "
              f"auto notes: {(rep.get('auto_notes') or rep.get('notes') or [])[:4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
