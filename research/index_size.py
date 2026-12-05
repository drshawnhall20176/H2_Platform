"""Dec 4 night: how much memory line_history.sport_index holds per sport for today (sizes/counts only)."""
import gc
import os
import sys
import tracemalloc

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import line_history as LH  # noqa: E402

tracemalloc.start()
tot = 0
for sp in ("NBA", "NHL", "NCAAMB", "NCAAF", "NFL"):
    gc.collect()
    a = tracemalloc.get_traced_memory()[0]
    idx = LH._index(sp, "2026-12-04", None)
    b = tracemalloc.get_traced_memory()[0]
    rows = sum(len(v) for v in idx.values())
    tot += b - a
    print(f"INDEX {sp}: keys {len(idx)} rows {rows} held {(b - a) / 1e6:.0f} MB")
    LH._INDEX_MEMO[(sp, "2026-12-04")] = (0, idx)
print(f"INDEX all five held together: {tot / 1e6:.0f} MB (INDEX_MAX={LH.INDEX_MAX}, TTL={LH.INDEX_TTL:.0f}s)")
