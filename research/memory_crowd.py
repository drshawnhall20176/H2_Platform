"""research/memory_crowd.py -- does game-time traffic (several members at once) push the members' app over? (Dec 3)

memory_soak_plain.py showed one visitor touring every page levels off at ~1.5 GB. This runs the same real members' app
and sends CROWD visitors at once, each opening pages in its own order and leaving Today/Live open between pages (their
fragments rerun every minute), for MINUTES minutes. Server memory is sampled every second: the per-minute peak is what
Streamlit's limit sees. Read-only apart from what any visitor's page view does."""
import os
import random
import sys
import threading
import time

os.environ["H2_TRACE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_soak as MSK  # noqa: E402

CROWD = int(os.environ.get("CROWD", "5"))
MINUTES = int(os.environ.get("CROWD_MINUTES", "12"))
PAGES = ["", "best_bets", "pickem_board", "live_games", "long_shots", "price_edge", "players", "soft_spots",
         "official_record"]


def main() -> int:
    import subprocess
    import urllib.request
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    server = MSK.start_server(trace=False)
    pid = server.pid
    samples = []
    stop = threading.Event()

    def sampler():
        while not stop.is_set():
            samples.append((time.time(), MSK.rss(pid) or 0))
            time.sleep(1)
    threading.Thread(target=sampler, daemon=True).start()
    t0 = time.time()
    # one visitor alone first: the level a quiet site settles at
    MSK.tour_once(["", "pickem_board", "live_games", "soft_spots"])
    solo = max(r for _, r in samples)
    print(f"one visitor, four pages: peak {solo:.0f} MB, now {MSK.rss(pid):.0f} MB", flush=True)
    t1 = time.time()

    def visitor(i):
        from playwright.sync_api import sync_playwright
        rnd = random.Random(i)
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            pg = ctx.new_page()
            while time.time() - t1 < MINUTES * 60:
                path = rnd.choice(PAGES)
                try:
                    pg.goto(f"{MSK.BASE}/{path}", wait_until="domcontentloaded", timeout=120000)
                    pg.wait_for_timeout(rnd.randint(20, 60) * 1000)
                except Exception as e:                          # noqa: BLE001
                    print(f"  visitor {i}: {path or 'today'} {type(e).__name__}", flush=True)
            b.close()
    ths = [threading.Thread(target=visitor, args=(i,)) for i in range(CROWD)]
    for th in ths:
        th.start()
        time.sleep(3)
    for th in ths:
        th.join()
    time.sleep(30)
    stop.set()
    print(f"\n=== {CROWD} visitors at once for {MINUTES} minutes: server memory per minute (peak / end)")
    m = 0
    while t1 + m * 60 < samples[-1][0]:
        win = [r for t, r in samples if t1 + m * 60 <= t < t1 + (m + 1) * 60]
        if win:
            print(f"  minute {m + 1:2d}: peak {max(win):6.0f} MB   end {win[-1]:6.0f} MB")
        m += 1
    crowd_peak = max(r for t, r in samples if t >= t1)
    print(f"\nsolo peak {solo:.0f} MB | crowd peak {crowd_peak:.0f} MB | after the crowd left {samples[-1][1]:.0f} MB")
    server.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
