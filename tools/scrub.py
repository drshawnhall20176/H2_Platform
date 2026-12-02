"""Dec 2: where is the edge (tools/edge_study.py). Aggregates only."""
import runpy, os
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "edge_study.py"), run_name="__main__")
