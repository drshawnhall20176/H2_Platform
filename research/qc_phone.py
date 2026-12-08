"""research/qc_phone.py -- the pre go-live QC crawl, phone."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402

qc_core.run("phone", "streamlit_app_discord.py", "public", {"width": 390, "height": 844})
