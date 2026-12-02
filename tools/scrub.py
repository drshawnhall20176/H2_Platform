"""Dec 2: page and package memory (tools/import_probe.py), then low-count calibration (tools/count_study.py)."""
import runpy, os
here = os.path.dirname(os.path.abspath(__file__))
runpy.run_path(os.path.join(here, "import_probe.py"), run_name="__main__")
try:
    runpy.run_path(os.path.join(here, "count_study.py"), run_name="__main__")
except Exception as e:  # noqa: BLE001
    print("count study failed", type(e).__name__, str(e)[:200])
