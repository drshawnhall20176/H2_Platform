"""research/pickem_repeat.py -- Dec 4 night: does the Pick'em board keep memory run after run?

The members' recorder named the Pick'em board (328 runs, ~8 MB of growth each) on a day the site rose 1.35 -> 2.2 GB
with one visitor. This runs the real members' app with tracemalloc, opens the board 10 times (warm-up, baseline
snapshot), then REPEATS more times in one tab -- each a full rerun via its sport pills -- and prints server memory and
the code lines holding the new memory. Sizes and code locations only."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_soak as MSK  # noqa: E402

REPEATS = int(os.environ.get("PK_REPEATS", "80"))
os.environ.setdefault("H2_TRACE_FRAMES", "1")


def main() -> int:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    server = MSK.start_server(trace=True)
    pid = server.pid
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1280, "height": 900})
            pg.goto(f"{MSK.BASE}/pickem_board", wait_until="domcontentloaded", timeout=180000)
            pg.wait_for_timeout(60000)
            pills = pg.locator('[data-testid="stMain"] [data-testid="stButtonGroup"] button')
            print("pills", pills.count(), flush=True)
            for i in range(10):
                pills.nth(i % max(1, pills.count())).click()
                pg.wait_for_timeout(6000)
            print(f"warm   {MSK.rss(pid):7.0f} MB", flush=True)
            MSK.mark(server, "after 10 board runs (baseline)")
            print(f"base   {MSK.rss(pid):7.0f} MB", flush=True)
            t0 = time.time()
            for i in range(REPEATS):
                pills.nth(i % max(1, pills.count())).click()
                pg.wait_for_timeout(5000)
                if (i + 1) % 20 == 0:
                    print(f"run {i + 1:4d}  {MSK.rss(pid):7.0f} MB  ({time.time() - t0:.0f}s)", flush=True)
            MSK.mark(server, f"after {REPEATS} more board runs")
            for _ in range(24):                                  # the growth snapshot can take a while: wait for it
                if "more board runs" in open(MSK.TRACE_OUT).read():
                    break
                time.sleep(10)
            print(f"end    {MSK.rss(pid):7.0f} MB", flush=True)
            b.close()
    finally:
        server.terminate()
        print("\n=== tracemalloc")
        try:
            print(open(MSK.TRACE_OUT).read()[:20000])
        except OSError:
            print("(no trace)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
