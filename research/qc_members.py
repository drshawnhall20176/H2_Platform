"""research/qc_members.py -- the pre go-live QC crawl, members."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402

qc_core.run("members", "streamlit_app_discord.py", "public", {"width": 1600, "height": 1200})
