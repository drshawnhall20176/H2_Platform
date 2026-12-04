"""research/memory_soak.py -- what makes the members' site grow until Streamlit stops it? (Dec 3)

The members' site went over Streamlit's memory limit from about 10 PM to 1 AM ET on Dec 2, and sat at 1.6 GB at 5 AM
with one visitor and 11 MB in Streamlit's caches. This runs the real members' app (streamlit_app_discord.py,
AUDIENCE=public) on the runner and drives it with a headless browser the way the day does:

  1. tour      every main members' page, each as a new visitor          -> server memory after each page
  2. tour 2    the same again (warm caches: should stay flat)
  3. reloads   new code "merged" (a file's mtime bumped: deploy_reload swaps every module in place), then four pages,
               four times over -- yesterday the site took seven merges after its last restart
  4. soak      Today, Best prices and Live left open for 15 minutes (their fragments rerun every minute)

The server runs with tracemalloc (sitecustomize); after each phase it writes which code lines hold the most new memory
since the end of tour 1. Prints sizes and code locations only. Read-only apart from what any visitor's page view does.
"""
import os
import signal
import subprocess
import sys
import textwrap
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8599
BASE = f"http://localhost:{PORT}"
PAGES = ["", "best_bets", "pickem_board", "live_games", "long_shots", "price_edge", "players", "soft_spots",
         "official_record", "dmv_daily", "edge_reports"]
RELOAD_PAGES = ["", "pickem_board", "live_games", "long_shots"]
SOAK_PAGES = ["", "price_edge", "live_games"]
SETTLE = int(os.environ.get("SOAK_SETTLE", "30"))
SOAK_MIN = int(os.environ.get("SOAK_MINUTES", "0"))
RELOADS = int(os.environ.get("SOAK_RELOADS", "0"))
TOURS = int(os.environ.get("SOAK_TOURS", "3"))
TRACE_OUT = "/tmp/h2_trace.txt"

SITECUSTOMIZE = textwrap.dedent(f'''
    import os, signal, tracemalloc, gc
    if os.environ.get("H2_TRACE") == "1":
        tracemalloc.start(int(os.environ.get("H2_TRACE_FRAMES", "1")))
        _base = {{}}
        def _dump(signum, frame):
            gc.collect()
            snap = tracemalloc.take_snapshot().filter_traces([tracemalloc.Filter(False, tracemalloc.__file__)])
            label = open("/tmp/h2_trace_label").read().strip() if os.path.exists("/tmp/h2_trace_label") else "?"
            with open("{TRACE_OUT}", "a") as f:
                tot = sum(s.size for s in snap.statistics("filename")) / 1e6
                f.write(f"\\n===== {{label}}: traced {{tot:.0f}} MB\\n")
                if "first" not in _base:
                    _base["first"] = snap
                    for s in snap.statistics("filename")[:25]:
                        f.write(f"  {{s}}\\n")
                    return
                f.write("-- growth since the end of tour 1, by line:\\n")
                for s in snap.compare_to(_base["first"], "lineno")[:30]:
                    f.write(f"  {{s}}\\n")
                f.write("-- growth by file:\\n")
                for s in snap.compare_to(_base["first"], "filename")[:20]:
                    f.write(f"  {{s}}\\n")
        signal.signal(signal.SIGUSR1, _dump)
''')


def rss(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS"):
                    return int(line.split()[1]) / 1024
    except OSError:
        return None


def threads(pid):
    try:
        return len(os.listdir(f"/proc/{pid}/task"))
    except OSError:
        return None


def mark(server, label):
    if os.environ.get("H2_TRACE", "1") != "1":
        return
    with open("/tmp/h2_trace_label", "w") as f:
        f.write(label)
    server.send_signal(signal.SIGUSR1)
    time.sleep(20)                                              # the snapshot runs inside the server


def start_server(trace=True):
    os.makedirs(os.path.join(HERE, ".streamlit"), exist_ok=True)
    with open(os.path.join(HERE, ".streamlit", "secrets.toml"), "w") as f:     # never printed
        f.write('AUDIENCE = "public"\n')
        for k in ("DATABASE_URL", "ODDS_API_KEY", "CFBD_API_KEY"):
            if os.environ.get(k):
                f.write(f'{k} = "{os.environ[k]}"\n')
    sc = "/tmp/h2_sc"
    os.makedirs(sc, exist_ok=True)
    with open(os.path.join(sc, "sitecustomize.py"), "w") as f:
        f.write(SITECUSTOMIZE)
    env = dict(os.environ, PYTHONPATH=sc, H2_TRACE="1" if trace else "0",
               H2_TRACE_FRAMES=os.environ.get("H2_TRACE_FRAMES", "12"))
    for k in ("DATABASE_URL", "ODDS_API_KEY", "CFBD_API_KEY"):
        env.pop(k, None)                                        # the app reads them from secrets, like the cloud
    log = open("/tmp/h2_server.log", "w")
    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "streamlit_app_discord.py",
                               "--server.headless", "true", "--server.port", str(PORT),
                               "--browser.gatherUsageStats", "false"], cwd=HERE, env=env, stdout=log,
                              stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            urllib.request.urlopen(BASE + "/_stcore/health", timeout=5)
            break
        except Exception:                                       # noqa: BLE001
            time.sleep(2)
    return server


def tour_once(paths, settle=SETTLE):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        for path in paths:
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            pg = ctx.new_page()
            try:
                pg.goto(f"{BASE}/{path}", wait_until="domcontentloaded", timeout=120000)
                pg.wait_for_timeout(settle * 1000)
            except Exception:  # noqa: BLE001
                pass
            ctx.close()
        b.close()


def main() -> int:
    try:
        return _main()
    finally:
        print("\n=== tracemalloc")
        try:
            print(open(TRACE_OUT).read()[:30000])
        except OSError:
            print("(no trace)")


def _main() -> int:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright

    server = start_server(trace=os.environ.get("H2_TRACE", "1") == "1")
    pid = server.pid
    rows = []

    def note(phase, what):
        r = rss(pid)
        rows.append((phase, what, r))
        print(f"{phase:10s} {what:28s} {r:7.0f} MB  threads {threads(pid)}", flush=True)

    note("start", "server up")
    with sync_playwright() as p:
        b = p.chromium.launch()

        def visit(path):
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            pg = ctx.new_page()
            try:
                pg.goto(f"{BASE}/{path}", wait_until="domcontentloaded", timeout=120000)
                pg.wait_for_timeout(SETTLE * 1000)
            except Exception as e:                              # noqa: BLE001
                print(f"  ({path or 'today'}: {type(e).__name__})")
            ctx.close()

        for rnd in range(1, TOURS + 1):
            for path in PAGES:
                visit(path)
                note(f"tour {rnd}", path or "today")
            time.sleep(10)
            note(f"tour {rnd}", "idle 10s")
            mark(server, f"end of tour {rnd}" + (" (baseline)" if rnd == 1 else ""))
            note(f"tour {rnd}", "after snapshot")
        for i in range(1, RELOADS + 1):
            os.utime(os.path.join(HERE, "views", "57_Today.py"))  # what a merge looks like to deploy_reload
            time.sleep(25)
            for path in RELOAD_PAGES:
                visit(path)
            note("reloads", f"after reload {i}")
        if RELOADS:
            mark(server, f"after {RELOADS} reloads")
        ctx = b.new_context(viewport={"width": 1280, "height": 900})
        tabs = []
        for path in (SOAK_PAGES if SOAK_MIN else []):
            pg = ctx.new_page()
            pg.goto(f"{BASE}/{path}", wait_until="domcontentloaded", timeout=120000)
            tabs.append(pg)
        for m in range(1, SOAK_MIN + 1):
            time.sleep(60)
            note("soak", f"minute {m} (3 tabs open)")
        if SOAK_MIN:
            mark(server, f"after {SOAK_MIN}-minute soak")
        ctx.close()
        b.close()
    time.sleep(15)
    note("end", "all visitors gone")
    server.terminate()
    print("\n=== summary (server memory)")
    first = rows[0][2] or 0
    for phase, what, r in rows:
        print(f"  {phase:10s} {what:28s} {r:7.0f} MB  ({r - first:+.0f})")
    print("\n=== server log (errors only)")
    for line in open("/tmp/h2_server.log"):
        if any(w in line for w in ("Error", "Traceback", "MemoryError", "Killed")):
            print("  " + line.rstrip()[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
