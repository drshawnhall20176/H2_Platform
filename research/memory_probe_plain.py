"""memory_probe without tracemalloc (its own bookkeeping inflates the process size) -- as the site runs today."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["PROBE_TRACE"] = "0"
import memory_probe as P  # noqa: E402
sys.exit(P.main())
