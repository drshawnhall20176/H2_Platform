"""research/warm_day_store.py -- compute today's shared Model Record summaries now (Nov 29)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __name__ == "__main__":
    import day_store as DS
    t0 = time.time()
    print(DS.warm(), f"{time.time() - t0:.0f}s")
