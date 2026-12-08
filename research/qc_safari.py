"""research/qc_safari.py -- Dec 8. The members build in Apple's browser engine (WebKit, as Safari on iPhone), on an
iPhone 13 screen: every page loads, no errors or raw values, no sideways scroll, and a row tick opens the player card.
H2_QC set (no usage counted). Read-only."""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402


def client():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.webkit.launch()
        ctx = b.new_context(**p.devices["iPhone 13"])
        pg = ctx.new_page()
        pg.goto("http://localhost:8611/", wait_until="domcontentloaded", timeout=120000)
        qc_core.settle(pg)
        print("SAFARI-UA", pg.evaluate("navigator.userAgent")[:120], flush=True)
        for slug in [""] + list(qc_core.SLUGS):
            try:
                pg.goto(f"http://localhost:8611/{slug}", wait_until="domcontentloaded", timeout=120000)
                secs = qc_core.settle(pg)
                info = pg.evaluate(qc_core.JS)
                print("SAFARI " + json.dumps({"slug": slug or "(home)", "secs": secs, "h1": info["h1"][:50],
                                              "exception": info["exception"][:1], "raw": info["raw"][:3],
                                              "errs": info["errs"][:2], "sidescroll": info["width"],
                                              "tables": len(info["tables"]), "chars": info["chars"]},
                                             ensure_ascii=False), flush=True)
            except Exception as e:                              # noqa: BLE001
                print(f"SAFARI-ERR {slug}: {type(e).__name__}", flush=True)
        try:
            pg.goto("http://localhost:8611/official_record", wait_until="domcontentloaded", timeout=120000)
            qc_core.settle(pg)
            dfs = pg.locator("[data-testid=stMain] [data-testid=stDataFrame]")
            opened = None
            for i in range(dfs.count()):
                d = dfs.nth(i)
                if not d.is_visible():
                    continue
                d.scroll_into_view_if_needed()
                box = d.bounding_box()
                pg.mouse.click(box["x"] + 16, box["y"] + 35 + 17)
                for _ in range(30):
                    pg.wait_for_timeout(500)
                    dl = pg.query_selector("[role=dialog]")
                    if dl and dl.inner_text().strip():
                        opened = re.sub(r"\s+", " ", dl.inner_text())[:100]
                        break
                if opened:
                    break
            print("SAFARI-CARD " + json.dumps({"tables": dfs.count(), "opened": opened}, ensure_ascii=False))
        except Exception as e:                                  # noqa: BLE001
            print("SAFARI-CARD-ERR", type(e).__name__, str(e)[:120])
        ctx.close()


def main():
    if os.environ.get("IN_PW_DOCKER"):
        client()
        return
    srv = qc_core.start("streamlit_app_discord.py", 8611, "public")
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run(["docker", "run", "--rm", "--network", "host", "--ipc", "host", "-e", "IN_PW_DOCKER=1",
                    "-v", f"{here}:/w", "-w", "/w", "mcr.microsoft.com/playwright/python:v1.48.0-noble",
                    "bash", "-lc", "python3 -m pip install -q playwright==1.48.0 2>/dev/null || pip install -q playwright==1.48.0; "
                    "python3 /w/qc_safari.py"], check=False)
    srv.terminate()
    log = open("/tmp/h2_8611.log").read()
    print("SERVER-ERRORS", len(re.findall(r"Traceback", log)))


if __name__ == "__main__":
    main()
