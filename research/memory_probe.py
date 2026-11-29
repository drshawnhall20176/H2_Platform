"""research/memory_probe.py -- does the site's memory keep growing as visitors open the same pages? (Nov 29)

The public site hit Streamlit's memory limit twice on Nov 28 (once after a day of code updates, once at night with no
updates). This opens the busiest pages as fresh visitors, several rounds, and prints the process memory after each
round plus the code lines holding the most new memory between round 1 and the last round. Read-only."""
import gc
import os
import sys
import time
import tracemalloc

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = os.environ.get("PROBE_PAGES", "57_Today.py,53_Long_Shots.py,61_Pickem_Board.py,54_Live_Games.py").split(",")
ROUNDS = int(os.environ.get("PROBE_ROUNDS", "4"))


def rss_mb() -> float:
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) / 1024
    return 0.0


def main() -> int:
    from streamlit.testing.v1 import AppTest
    trace = os.environ.get("PROBE_TRACE", "1") != "0"
    if trace:
        tracemalloc.start(8)
    first = None
    print(f"start: {rss_mb():.0f} MB")
    for rnd in range(1, ROUNDS + 1):
        for p in PAGES:
            t0 = time.time()
            try:
                at = AppTest.from_file(os.path.join(HERE, "views", p), default_timeout=600)
                at.run()
                err = len(at.exception)
            except Exception as e:                              # noqa: BLE001
                err = repr(e)[:120]
            del at
            gc.collect()
            print(f"round {rnd} {p}: {time.time() - t0:.0f}s, errors {err}, rss {rss_mb():.0f} MB", flush=True)
        gc.collect()
        if not trace:
            print(f"== after round {rnd}: rss {rss_mb():.0f} MB")
            continue
        snap = tracemalloc.take_snapshot()
        print(f"== after round {rnd}: rss {rss_mb():.0f} MB, traced {sum(s.size for s in snap.statistics('filename')) / 1e6:.0f} MB")
        if rnd == 1:
            first = snap
    if trace and first is not None:
        print("== biggest growth, round 1 -> last (by line):")
        for s in snap.compare_to(first, "lineno")[:25]:
            print("  ", s)
        print("== biggest holders now (by file):")
        for s in snap.statistics("filename")[:20]:
            print("  ", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
