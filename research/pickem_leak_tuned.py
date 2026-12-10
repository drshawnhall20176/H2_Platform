import os, runpy
os.environ["PROBE_TUNED"] = "1"
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pickem_leak.py"), run_name="__main__")
