"""research/memory_tab.py -- one member leaves a tab open (Dec 3): does the page's own refresh grow memory?

The members' site climbed ~240 MB an hour on Dec 3 with ONE visitor (memory_history:public). Today and Best prices
rerun a fragment every minute while open. This opens the real members' app on one page (TAB_PAGE, default Today) in
one browser tab and leaves it for TAB_MINUTES, sampling server memory every 30 seconds. Sizes only."""
import os
import sys
import time

os.environ["H2_TRACE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_soak as MSK  # noqa: E402

PAGE = os.environ.get("TAB_PAGE", "")
MINUTES = int(os.environ.get("TAB_MINUTES", "30"))


def main() -> int:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    server = MSK.start_server(trace=False)
    pid = server.pid
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.goto(f"{MSK.BASE}/{PAGE}", wait_until="domcontentloaded", timeout=120000)
        t0 = time.time()
        while time.time() - t0 < MINUTES * 60:
            time.sleep(30)
            print(f"{(time.time() - t0) / 60:5.1f} min  {MSK.rss(pid):6.0f} MB  threads {MSK.threads(pid)}", flush=True)
        b.close()
    server.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
