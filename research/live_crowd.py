"""research/live_crowd.py -- a crowd on the LIVE members' site (Dec 4, owner: "run memory tests and crowd testing now
while no one but you is logged on"). The lab copies never reproduced the climb, so this drives the real deployment:
CROWD headless visitors for MINUTES, each opening members' pages in its own order and lingering 20-60 s (fragments
keep refreshing). The site's own flight recorder (memory_history:public, with per-page "grew") is read afterwards."""
import os
import random
import sys
import threading
import time

BASE = os.environ.get("LIVE_URL", "https://h2discorduser.streamlit.app")
CROWD = int(os.environ.get("CROWD", "5"))
MINUTES = int(os.environ.get("CROWD_MINUTES", "15"))
PAGES = ["", "best_bets", "pickem_board", "live_games", "long_shots", "price_edge", "players", "soft_spots",
         "official_record", "discord_picks", "games", "edge_reports"]


def main() -> int:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    t1 = time.time()
    counts = {}

    def visitor(i):
        from playwright.sync_api import sync_playwright
        rnd = random.Random(i)
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
            while time.time() - t1 < MINUTES * 60:
                path = rnd.choice(PAGES)
                try:
                    pg.goto(f"{BASE}/{path}", wait_until="domcontentloaded", timeout=120000)
                    pg.wait_for_timeout(rnd.randint(20, 60) * 1000)
                    counts[path or "today"] = counts.get(path or "today", 0) + 1
                except Exception as e:                          # noqa: BLE001
                    print(f"  visitor {i}: {path or 'today'} {type(e).__name__}", flush=True)
            b.close()
    ths = [threading.Thread(target=visitor, args=(i,)) for i in range(CROWD)]
    for th in ths:
        th.start()
        time.sleep(5)
    for th in ths:
        th.join()
    print("page visits:", dict(sorted(counts.items(), key=lambda x: -x[1])), flush=True)
    time.sleep(360)                                             # let the recorder write a point after the crowd
    import model_store as MS
    h = MS.get_setting("memory_history:public", None) or []
    since = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(t1 - 600))
    tot = {}
    for p in h:
        if str(p.get("at")) >= since:
            print(p.get("at"), "rss", p.get("rss"), "peak", p.get("peak"), "sess", p.get("sess"), "grew", p.get("grew"))
            for page, n, mb in p.get("grew") or []:
                a = tot.setdefault(page, [0, 0])
                a[0] += n
                a[1] += mb
    print("\n=== memory left behind, by page (runs, MB):")
    for page, (n, mb) in sorted(tot.items(), key=lambda x: -x[1][1]):
        print(f"  {page:20s} {n:4d} runs  {mb:6.0f} MB  ({mb / max(n, 1):.1f} MB/run)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
