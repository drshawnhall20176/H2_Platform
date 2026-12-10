"""research/pickem_leak.py -- Dec 10: the members' site grows ~20-100 MB every time the Pick'em board runs (flight
recorder: pickem_board on nearly every jump; warm-pickem opens it every 10 minutes) until it hits Streamlit's ~2.7 GB
ceiling. Runs the members' app on the runner, opens only the Pick'em board as a new visitor 14 times (like the warmer),
and records server memory after each visit; tracemalloc growth by line after visit 2 vs visit 14, so Python-held growth
can be told apart from memory the C allocator keeps. Sizes and code locations only."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("H2_TRACE_FRAMES", "6")
import memory_soak as MSK  # noqa: E402

import subprocess
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True, stdout=subprocess.DEVNULL)
TUNED = os.environ.get("PROBE_TUNED") or ("tuned" if os.environ.get("SCRIPT", "").endswith("_tuned.py") else "")
if TUNED:
    # glibc: big blocks straight from the OS (returned on free), trim freed tops sooner, two heaps
    os.environ.update(MALLOC_MMAP_THRESHOLD_="65536", MALLOC_TRIM_THRESHOLD_="131072", MALLOC_ARENA_MAX="2")
print("VARIANT", "tuned malloc" if TUNED else "baseline", flush=True)
server = MSK.start_server(trace=False)
try:
    time.sleep(5)
    for i in range(1, 15):
        t0 = time.time()
        MSK.tour_once(["pickem_board"], settle=40)
        print(f"VISIT {i:>2}: rss {MSK.rss(server.pid):.0f} MB threads {MSK.threads(server.pid)} ({time.time() - t0:.0f}s)", flush=True)

finally:
    server.terminate()
try:
    print(open(MSK.TRACE_OUT).read()[-9000:])
except Exception as e:  # noqa: BLE001
    print("no trace", e)
print("".join(l for l in open("/tmp/h2_server.log").read().splitlines(True) if "Traceback" in l or "Error" in l)[-2000:])
