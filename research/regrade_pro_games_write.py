"""Dec 4: research/regrade_pro_games.py with writing on (run after its report was read)."""
import os
import runpy

os.environ["REGRADE_WRITE"] = "1"
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "regrade_pro_games.py"), run_name="__main__")
