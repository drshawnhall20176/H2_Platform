"""research/lean_first.py (Dec 7): first graded results of the road / underdog spread-lean paper test. Model data."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import rule_scoreboard as RS
    out = RS.from_lean_splits(RS.LEAN_FROM, "2026-12-06")
    for k, picks in sorted(out.items()):
        w = sum(1 for p in picks if p[1] == 1)
        n = len(picks)
        units = sum((100 / 110) if p[1] == 1 else -1 for p in picks)
        print(f"LEAN {k}: {w}-{n - w} units {units:+.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
