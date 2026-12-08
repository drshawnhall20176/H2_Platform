"""research/qc_flows_members.py -- the click-through journeys, members build."""
import os
import sys

os.environ["QC_BUILD"] = "members"
sys.argv = [sys.argv[0]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_flows  # noqa: E402

qc_flows.main()
