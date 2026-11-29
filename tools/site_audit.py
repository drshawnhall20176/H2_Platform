"""
tools/site_audit.py -- open every page of the members' (public) site like a visitor, desktop and phone (Nov 29).

Owner, Nov 29: "a page by page field by field pass ... commerciality, predictability, functionality, speed and
aesthetics". For each page reachable from the sidebar (every sport's menu, "View more" opened): seconds until the page
settles, any error box, how much it shows (tables, charts, metrics, buttons, words), and a screenshot at desktop and
phone size into site_audit/. Writes site_audit/report.json. No bets, no sign-in: the public build only.

    python tools/site_audit.py [BASE_URL]
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

BASE = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PUBLIC_APP_URL") or
        "https://h2discorduser.streamlit.app/").rstrip("/")
INNER = BASE + "/~/+"
OUT = "site_audit"
SPORTS = ("NBA", "NFL", "NCAAF", "NCAAMB", "NHL", "UFC", "TENNIS", "SOCCER", "INTL")

COUNT_JS = """() => {
  const q = s => document.querySelectorAll(s).length;
  const main = document.querySelector('section.main, [data-testid="stMain"]') || document.body;
  const txt = main.innerText || '';
  return {words: (txt.match(/\\S+/g) || []).length, tables: q('[data-testid="stDataFrame"], [data-testid="stTable"]'),
          charts: q('[data-testid="stVegaLiteChart"], [data-testid="stPlotlyChart"], [data-testid="stArrowVegaLiteChart"], svg.marks'),
          metrics: q('[data-testid="stMetric"]'), buttons: q('[data-testid="stButton"], [data-testid="stFormSubmitButton"]'),
          inputs: q('[data-testid="stSelectbox"], [data-testid="stMultiSelect"], [data-testid="stTextInput"], [data-testid="stNumberInput"], [data-testid="stDateInput"], [data-testid="stRadio"], [data-testid="stCheckbox"], [data-testid="stToggle"], [data-testid="stSlider"], [data-testid="stPills"]'),
          expanders: q('[data-testid="stExpander"]'), exceptions: q('[data-testid="stException"]'),
          errors: q('[data-testid="stAlertContentError"]'), warnings: q('[data-testid="stAlertContentWarning"]'),
          infos: q('[data-testid="stAlertContentInfo"]'),
          title: (main.querySelector('h1, h2') || {}).innerText || '',
          first: txt.slice(0, 400), err_text: [...document.querySelectorAll('[data-testid="stException"], [data-testid="stAlertContentError"]')].map(e => e.innerText.slice(0, 200))};
}"""
RUNNING_JS = """() => { const w = document.querySelector('[data-testid="stStatusWidget"]'); return !!w && /Stop|Running/.test(w.innerText); }"""
LINKS_JS = """() => [...document.querySelectorAll('[data-testid="stSidebarNavLink"]')].map(a => [a.innerText.trim(), a.getAttribute('href')])"""


def settle(page, t0, limit=150):
    """Seconds until the page stops running and its text stops changing (None if it never does)."""
    last, still = -1, 0
    while time.time() - t0 < limit:
        time.sleep(1)
        try:
            running = page.evaluate(RUNNING_JS)
            n = len(page.inner_text("body"))
        except Exception:                                       # noqa: BLE001
            continue
        if not running and n == last and n > 200:
            still += 1
            if still >= 2:
                return round(time.time() - t0 - 2, 1)
        else:
            still = 0
        last = n
    return None


def links(page) -> list:
    try:
        more = page.get_by_text(re.compile(r"View \d+ more"))
        if more.count():
            more.first.click(timeout=3000)
            time.sleep(1)
    except Exception:                                           # noqa: BLE001
        pass
    try:
        return page.evaluate(LINKS_JS)
    except Exception:                                           # noqa: BLE001
        return []


def main() -> int:
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    report = {"base": BASE, "pages": []}
    with sync_playwright() as p:
        b = p.chromium.launch()
        desk = b.new_page(viewport={"width": 1440, "height": 900})
        t0 = time.time()
        # Nov 29: a run right after a deploy found the site still restarting -- wait it out (up to ~8 min) before failing
        for attempt in range(4):
            try:
                desk.goto(INNER + "/", wait_until="domcontentloaded", timeout=120000)
                break
            except Exception as e:                              # noqa: BLE001
                print("home not up yet", attempt + 1, repr(e)[:100], flush=True)
                if attempt == 3:
                    raise
                time.sleep(30)
        report["home_tries"] = attempt + 1
        report["home_settle"] = settle(desk, t0, 200)
        seen = {}
        for sp in SPORTS:
            try:
                desk.goto(f"{INNER}/?sport={sp}", wait_until="domcontentloaded", timeout=60000)
                settle(desk, time.time(), 90)
                for name, href in links(desk):
                    if not href:
                        continue
                    path = href.split("/~/+/")[-1].split("?")[0] if "/~/+/" in href else href.rstrip("/").split("/")[-1]
                    seen.setdefault(path, {"name": name, "sports": []})["sports"].append(sp)
            except Exception as e:                              # noqa: BLE001
                print("menu failed", sp, repr(e)[:120], flush=True)
        report["menu"] = seen
        print(f"{len(seen)} pages in the menus", flush=True)
        phone = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        for i, (path, info) in enumerate(sorted(seen.items())):
            sp = info["sports"][0]
            url = f"{INNER}/{path}?sport={sp}"
            rec = {"path": path, "name": info["name"], "sports": info["sports"]}
            for label, pg, size in (("desktop", desk, 1440), ("phone", phone, 390)):
                try:
                    t0 = time.time()
                    pg.goto(url, wait_until="domcontentloaded", timeout=90000)
                    rec[f"{label}_s"] = settle(pg, t0, 150 if label == "desktop" else 90)
                    if label == "desktop":
                        rec.update(pg.evaluate(COUNT_JS))
                    else:
                        rec["phone_overflow"] = pg.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 4")
                    pg.screenshot(path=f"{OUT}/{i:02d}_{path or 'home'}_{label}.png", full_page=False)
                except Exception as e:                          # noqa: BLE001
                    rec[f"{label}_error"] = repr(e)[:200]
            report["pages"].append(rec)
            print(json.dumps({k: rec.get(k) for k in ("path", "desktop_s", "phone_s", "words", "tables", "charts",
                                                       "metrics", "exceptions", "errors", "phone_overflow", "err_text")}),
                  flush=True)
        b.close()
    with open(f"{OUT}/report.json", "w") as f:
        json.dump(report, f, indent=1, default=str)
    # Nov 29 (audit plan 10): the nightly check -- a page that errors or never finishes is a failure; Data Health shows
    # the last run (saved when the job has the database)
    bad = [p["path"] or "home" for p in report["pages"]
           if p.get("exceptions") or p.get("errors") or p.get("desktop_s") is None]
    slow = [f"{p['path'] or 'home'} {p['desktop_s']:.0f}s" for p in report["pages"]
            if p.get("desktop_s") is not None and p["desktop_s"] > 30]
    summary = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pages": len(report["pages"]),
               "failed": bad, "slow": slow}
    print("SUMMARY", json.dumps(summary), flush=True)
    if os.environ.get("DATABASE_URL"):
        try:
            sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            import model_store as MS
            MS.save_setting("siteaudit:last", summary)
        except Exception as e:                                  # noqa: BLE001
            print("couldn't save the summary", repr(e)[:120])
    return 1 if bad or not report["pages"] else 0


if __name__ == "__main__":
    sys.exit(main())
