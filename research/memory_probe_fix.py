"""research/memory_probe_fix.py -- memory_probe with the glibc fix: at most 2 malloc arenas, and freed heap handed
back to the system after each page (Nov 29)."""
import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("PROBE_ROUNDS", "4")
os.environ["PROBE_TRACE"] = "0"
libc = ctypes.CDLL("libc.so.6")
print("mallopt M_ARENA_MAX=2:", libc.mallopt(-8, 2))

import memory_probe as P                                      # noqa: E402

_gc = P.gc.collect


def _collect_and_trim(*a):
    n = _gc(*a)
    libc.malloc_trim(0)
    return n


P.gc.collect = _collect_and_trim
sys.exit(P.main())
