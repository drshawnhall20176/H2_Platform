"""research/live_record.py -- the live-edge paper record and its coverage (Nov 29). Model signals only."""
import os
import sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import live_signals as LS
    rows = LS.load("2026-11-01")
    print("signals kept:", len(rows), "days:", sorted(Counter(r["day"] if "day" in r else str(r.get("key", ""))[:10] for r in rows).items())[-12:])
    rec = LS.record(rows)
    print("record:", LS.record_text(rec), "open", rec.get("open"))
    for t, d in (rec.get("by") or {}).items():
        print(f"  {t}: {d['w']}-{d['l']}-{d['p']} units {d['units']:+.1f} roi {d['roi']:+.1%}" if d.get("roi") is not None else f"  {t}: none")
    lg = Counter(r.get("league") for r in rows)
    print("by league:", dict(lg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
