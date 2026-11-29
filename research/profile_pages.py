"""research/profile_pages.py -- where each slow page spends its time (Nov 29 audit, plan 2). Model data and timings only.

Runs each page once under cProfile (AppTest, a fresh process cache = a cold visit) and prints the slowest project
functions by cumulative time, then the page's second (warm) run time."""
import cProfile
import glob
import io
import os
import pstats
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = os.environ.get("PROFILE_PAGES", "39_,53_,18_,64_,51_,61_").split(",")


def main() -> int:
    from streamlit.testing.v1 import AppTest
    for pre in PAGES:
        files = glob.glob(os.path.join(HERE, "views", pre + "*.py"))
        if not files:
            continue
        f = files[0]
        name = os.path.basename(f)
        pr = cProfile.Profile()
        t0 = time.time()
        pr.enable()
        try:
            at = AppTest.from_file(f, default_timeout=600)
            at.session_state["sport"] = os.environ.get("PROFILE_SPORT", "NFL")
            at.run()
            exc = len(at.exception)
        except Exception as e:                                  # noqa: BLE001
            exc = repr(e)[:100]
        pr.disable()
        cold = time.time() - t0
        t1 = time.time()
        try:
            at.run()
        except Exception:                                       # noqa: BLE001
            pass
        warm = time.time() - t1
        print(f"\n===== {name}: cold {cold:.1f}s, warm {warm:.1f}s, exceptions {exc}", flush=True)
        s = io.StringIO()
        st = pstats.Stats(pr, stream=s).sort_stats("cumulative")
        st.print_stats(r"H2_Platform/(?!views/)[a-z_0-9]+\.py", 22)
        lines = [ln for ln in s.getvalue().splitlines() if "H2_Platform" in ln]
        if exc and not isinstance(exc, str):
            for e in at.exception[:2]:
                print("  EXC", str(e.value)[:300])
        for ln in lines[:22]:
            parts = ln.split()
            if len(parts) >= 6:
                print(f"  {float(parts[3]):7.1f}s  {parts[-1].split('H2_Platform/')[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
