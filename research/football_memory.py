"""research/football_memory.py -- does opening football cards keep adding memory? (Dec 3, game night)

Builds the NFL game bundle (position_data.load_football, what each football game card / preview reads) for this
week's games, round after round, and prints the process memory after each round. Run on the old code and the fixed
code to compare. Prints sizes only."""
import gc
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rss():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) / 1024


def main() -> int:
    import position_data as PD
    games = [("KC", "LA"), ("WAS", "TEN"), ("BAL", "PIT"), ("BUF", "NE"), ("MIA", "DEN"), ("PHI", "ARI")]
    day = "2026-12-04"
    print(f"start {rss():.0f} MB", flush=True)
    for rnd in range(1, 7):
        t = time.time()
        for away, home in games:
            try:
                PD.load_football("NFL", day, home, away)
            except Exception as e:                              # noqa: BLE001
                print("  error", type(e).__name__, str(e)[:120])
        gc.collect()
        memo = len(getattr(PD, "_FOOTBALL_PGAMES", {}))
        prior = len(getattr(PD, "_NFL_PRIOR", {}))
        print(f"round {rnd}: {rss():.0f} MB  ({time.time() - t:.0f}s)  memo entries {memo}, prior entries {prior}",
              flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
