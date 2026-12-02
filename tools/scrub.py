"""Memory profile (Dec 2: sites at 1.2-1.4 GB right after restart with ~14 MB in Streamlit caches). Sizes only."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TRACE", "1")
os.environ.setdefault("PAGES", "Today.py,1_#U2b50,62_Soft,65_Players,59_Prom,69_Market,Game_Lab")
import mem_profile
mem_profile.main()
