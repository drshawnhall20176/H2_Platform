"""research/profile_desk.py -- profile the Analyst Desk and Long Shots for the NFL and NBA (Nov 29, plan 2). Timings only."""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sport in ("NFL", "NBA"):
    os.environ["PROFILE_PAGES"] = "39_,53_,61_"
    os.environ["PROFILE_SPORT"] = sport
    print(f"\n######## {sport}", flush=True)
    sys.argv = ["profile_pages.py"]
    try:
        runpy.run_path(os.path.join(HERE, "profile_pages.py"), run_name="__main__")
    except SystemExit:
        pass
