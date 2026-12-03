"""research/memory_soak_plain.py -- memory_soak.py without tracemalloc: the real memory curve (Dec 3)."""
import os
import sys

os.environ["H2_TRACE"] = "0"
os.environ.setdefault("SOAK_TOURS", "4")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_soak  # noqa: E402

sys.exit(memory_soak.main())
