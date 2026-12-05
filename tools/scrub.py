"""Dec 5 morning: both sites' memory after the reboot (sizes only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import model_store as MS
for a in ("public", "owner"):
    m = MS.get_setting("memory:" + a, None) or {}
    print("MEM", a, {k: m.get(k) for k in ("at", "rss_mb", "peak_mb", "clears", "sessions", "pid")})
