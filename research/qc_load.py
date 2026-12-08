"""research/qc_load.py -- Dec 8 (owner: "what other testing am I missing"). How many members at once the members build
carries. Starts the build on the runner (H2_QC set: no usage counted), then opens 1, 10, 25 and 40 members at the same
time; each opens Today, All picks, Pick'em and the Official record in turn, as a member at tip-off would. Records per
page load time, failures, and the server's memory (RSS) at the peak of each wave. Read-only."""
import asyncio
import json
import os
import statistics as S
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402

BASE = "http://localhost:8611"
PAGES = ("", "best_bets", "pickem_board", "official_record")
WAVES = (1, 10, 25, 40)


def rss_tree(pid):
    import psutil
    try:
        p = psutil.Process(pid)
        return sum(c.memory_info().rss for c in [p] + p.children(recursive=True)) / 1e6
    except Exception:                                           # noqa: BLE001
        return 0.0


async def member(ctx_factory, n, out):
    ctx = await ctx_factory()
    pg = await ctx.new_page()
    await pg.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2}", lambda r: r.abort())
    for slug in PAGES:
        t0 = time.time()
        ok = True
        try:
            await pg.goto(f"{BASE}/{slug}", wait_until="domcontentloaded", timeout=180000)
            await pg.wait_for_selector("[data-testid=stMain]", timeout=180000)
            await pg.wait_for_timeout(1500)
            t_end = time.time() + 170
            while time.time() < t_end:
                if not await pg.query_selector("[data-testid=stStatusWidgetRunningIcon]") and \
                        not await pg.query_selector("[data-testid=stSkeleton]"):
                    break
                await pg.wait_for_timeout(500)
            else:
                ok = False
            if await pg.query_selector("[data-testid=stException]"):
                ok = False
        except Exception:                                       # noqa: BLE001
            ok = False
        out.append({"member": n, "page": slug or "today", "secs": round(time.time() - t0, 1), "ok": ok})
    await ctx.close()


async def wave(browser, k, pid):
    out, peak = [], [0.0]
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            peak[0] = max(peak[0], rss_tree(pid))
            time.sleep(1)
    th = threading.Thread(target=watch, daemon=True)
    th.start()
    t0 = time.time()
    await asyncio.gather(*[member(lambda: browser.new_context(viewport={"width": 1400, "height": 1000}), i, out)
                           for i in range(k)])
    stop.set()
    th.join()
    secs = [r["secs"] for r in out]
    fails = [r for r in out if not r["ok"]]
    by_page = {p or "today": round(S.median([r["secs"] for r in out if r["page"] == (p or "today")]), 1) for p in PAGES}
    print("LOAD " + json.dumps({"members": k, "wall_s": round(time.time() - t0, 1),
                                "median_s": round(S.median(secs), 1),
                                "p90_s": round(sorted(secs)[int(0.9 * (len(secs) - 1))], 1), "max_s": max(secs),
                                "failed": len(fails), "of": len(out), "median_by_page": by_page,
                                "server_peak_mb": round(peak[0]), "after_mb": round(rss_tree(pid))}), flush=True)


async def main_async(pid):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        for k in WAVES:
            await wave(browser, k, pid)
            await asyncio.sleep(20)
        await browser.close()


def main():
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0", "psutil"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    import psutil
    print("RUNNER " + json.dumps({"cpus": os.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 1e9, 1)}))
    srv = qc_core.start("streamlit_app_discord.py", 8611, "public")
    print("IDLE_MB", round(rss_tree(srv.pid)), flush=True)
    asyncio.run(main_async(srv.pid))
    srv.terminate()
    import re
    log = open("/tmp/h2_8611.log").read()
    print("SERVER-ERRORS", len(re.findall(r"Traceback", log)), "|",
          " / ".join(sorted({m.strip()[:120] for m in re.findall(r"\n(\w*Error: [^\n]*)", log)}))[:1500])


if __name__ == "__main__":
    main()
