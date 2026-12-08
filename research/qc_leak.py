"""research/qc_leak.py -- Dec 8. Can a member reach owner-only pages or data on the members build by typing an address?
Starts the members build (H2_QC set) and opens every owner-only page's address directly, plain and with ?sport=NBA /
?office=1 / ?audience=owner, then records where it landed and whether owner-only markers show. Then scans the repo's
full git history for committed secrets with gitleaks (redacted: rule, file and commit only, never the value)."""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402

HERE = qc_core.HERE
MARKERS = ("Bet Log", "Owner Office", "Owner's card", "Book Accounts", "bankroll", "Log this bet", "Morning brief",
           "Options for you", "CTO Picks", "Records Scoreboard", "Coach")


def owner_slugs():
    src = open(os.path.join(HERE, "streamlit_app.py")).read()
    meta = {k: (t, s_) for k, t, s_ in re.findall(r'"(\d+)":\s*\("([^"]+)",\s*"[^"]*",\s*"([a-z0-9_]+)"\)', src)}
    owner_titles = set(re.findall(r'"([^"]+)"', src[src.index("owner_only_titles = {"):
                                                     src.index("}", src.index("owner_only_titles = {"))]))
    sys.path.insert(0, HERE)
    import office as OF
    slugs = {sl for k, (t, sl) in meta.items() if t in owner_titles or OF.is_office_page(k)}
    return sorted(slugs | {"owner_office", "maintenance", "league_schedules", "today"})


def main():
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    slugs = owner_slugs()
    print("OWNER-SLUGS", len(slugs), " ".join(slugs), flush=True)
    srv = qc_core.start("streamlit_app_discord.py", 8611, "public")
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1400, "height": 1000})
        pg = ctx.new_page()
        pg.goto("http://localhost:8611/", wait_until="domcontentloaded", timeout=120000)
        qc_core.settle(pg)
        home = pg.inner_text("[data-testid=stMain]")[:60]
        for slug in slugs:
            for q in ("", "?office=1", "?audience=owner"):
                try:
                    pg.goto(f"http://localhost:8611/{slug}{q}", wait_until="domcontentloaded", timeout=120000)
                    qc_core.settle(pg, cap=40)
                    main_txt = pg.inner_text("[data-testid=stMain]")
                    side = pg.inner_text("[data-testid=stSidebar]") if pg.query_selector("[data-testid=stSidebar]") else ""
                    hits = [m for m in MARKERS if m.lower() in (main_txt + " " + side).lower()]
                    print("LEAK " + json.dumps({"slug": slug, "q": q, "landed": pg.url.split("8611")[-1],
                                                "page": re.sub(r"\s+", " ", main_txt)[:60],
                                                "is_today": main_txt[:60] == home, "owner_markers": hits},
                                               ensure_ascii=False), flush=True)
                except Exception as e:                          # noqa: BLE001
                    print("LEAK-ERR", slug, q, type(e).__name__, flush=True)
        ctx.close()
    srv.terminate()

    # committed secrets anywhere in history (redacted)
    try:
        subprocess.run("cd /tmp && curl -sSL -o gl.tgz https://github.com/gitleaks/gitleaks/releases/download/v8.18.4/"
                       "gitleaks_8.18.4_linux_x64.tar.gz && tar xzf gl.tgz gitleaks", shell=True, check=True)
        subprocess.run(["git", "-C", HERE, "fetch", "-q", "--unshallow"], check=False)
        r = subprocess.run(["/tmp/gitleaks", "detect", "--source", HERE, "--redact", "--no-banner", "--exit-code", "0",
                            "--report-format", "json", "--report-path", "/tmp/gl.json", "--log-level", "error"],
                           capture_output=True, text=True)
        found = json.load(open("/tmp/gl.json")) if os.path.exists("/tmp/gl.json") else []
        commits = subprocess.run(["git", "-C", HERE, "rev-list", "--all", "--count"], capture_output=True, text=True).stdout.strip()
        print("SECRETS-SCAN " + json.dumps({"commits_scanned": commits, "findings": len(found)}), flush=True)
        for f in found[:60]:
            print("SECRET " + json.dumps({"rule": f.get("RuleID"), "file": f.get("File"), "line": f.get("StartLine"),
                                          "commit": (f.get("Commit") or "")[:8], "date": (f.get("Date") or "")[:10]}),
                  flush=True)
        if r.returncode not in (0, 1):
            print("SECRETS-SCAN-ERR", r.returncode, (r.stderr or "")[:300])
    except Exception as e:                                      # noqa: BLE001
        print("SECRETS-SCAN-ERR", type(e).__name__, str(e)[:200])


if __name__ == "__main__":
    main()
