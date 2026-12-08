"""research/qc_owner.py -- the pre go-live QC crawl, owner."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402

qc_core.run("owner", "streamlit_app.py", None, {"width": 1600, "height": 1200})
