"""research/profile_today.py -- profile Today cold (Nov 29, owner: the site is slow)."""
import os
import runpy
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["PROFILE_PAGES"] = "57_,1_#"
os.environ["PROFILE_SPORT"] = "NBA"
sys.argv = ["profile_pages.py"]
try:
    runpy.run_path(os.path.join(HERE, "profile_pages.py"), run_name="__main__")
except SystemExit:
    pass
