"""research/qc_flows_owner.py -- the click-through journeys, owner build."""
import os
import sys

os.environ["QC_BUILD"] = "owner"
sys.argv = [sys.argv[0]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_flows  # noqa: E402

qc_flows.main()
