"""research/qc_flows.py -- Dec 8 (owner: "the handoffs and interactions between pages"). Click-through journeys a member
takes, run against a build on the runner. Read-only: nothing here logs a bet, posts, or saves; the pick'em slip lives
in the session only. Each journey prints one FLOW line: name, PASS/FAIL/INFO, and what it saw.
Usage: python research/qc_flows.py [members|owner]"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qc_core  # noqa: E402

BUILD = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("QC_BUILD", "members")).strip()
APP, AUD = (("streamlit_app_discord.py", "public") if BUILD == "members" else ("streamlit_app.py", ""))
BASE = "http://localhost:8611"
MAIN = "[data-testid=stMain]"


def out(name, verdict, **seen):
    print("FLOW " + json.dumps({"build": BUILD, "flow": name, "verdict": verdict, **seen}, ensure_ascii=False),
          flush=True)


def page_state(pg):
    return pg.evaluate("""() => {
      const m = document.querySelector('[data-testid=stMain]') || document.body;
      const t = e => (e.innerText || '').trim().replace(/\\s+/g, ' ');
      const h = m.querySelector('h1, h2');
      const act = [...m.querySelectorAll('button')].filter(b => /Active|primary/i.test(b.getAttribute('data-testid') || '')
                     && /^(🌐|🏈|🏀|🏒|🌍|⚽|🎾|🥊)/.test(t(b))).map(t);
      return {url: location.pathname + location.search, h1: h ? t(h).slice(0, 70) : '', active: act,
              exc: m.querySelectorAll('[data-testid=stException]').length,
              errs: (t(m).match(/(Traceback|KeyError|TypeError|ValueError|AttributeError)[^.]{0,60}/g) || []).slice(0, 2)};
    }""")


def goto(pg, slug):
    pg.goto(f"{BASE}/{slug}", wait_until="domcontentloaded", timeout=120000)
    qc_core.settle(pg)


def side(pg, label):
    """In-app navigation: click the sidebar link, as a member does (keeps the session)."""
    a = pg.locator("[data-testid=stSidebar] a", has_text=label).first
    a.click(timeout=15000)
    qc_core.settle(pg)


def pill(pg, text):
    b = pg.locator(f"{MAIN} button", has_text=text).first
    b.click(timeout=10000)
    qc_core.settle(pg)


def grid_cells(pg, n=0):
    return pg.evaluate("""(n) => {
      const d = [...document.querySelectorAll('[data-testid=stMain] [data-testid=stDataFrame]')][n];
      if (!d) return null;
      const t = e => (e.innerText || '').trim();
      return {h: [...d.querySelectorAll('[role=columnheader]')].map(t).filter(x => x),
              c: [...d.querySelectorAll('[role=gridcell]')].map(t).slice(0, 40)};
    }""", n)


def tick_first_row(pg, n=0):
    """Tick the box at the left of the table's first row; return the dialog's text (or None)."""
    df = pg.locator(f"{MAIN} [data-testid=stDataFrame]").nth(n)
    df.scroll_into_view_if_needed(timeout=10000)
    box = df.bounding_box()
    pg.mouse.click(box["x"] + 16, box["y"] + 35 + 17)
    for _ in range(40):
        pg.wait_for_timeout(500)
        dl = pg.query_selector("[role=dialog]")
        if dl and (dl.inner_text() or "").strip():
            pg.wait_for_timeout(2500)
            return re.sub(r"\s+", " ", pg.query_selector("[role=dialog]").inner_text())[:300]
    return None


def close_dialog(pg):
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(1500)


def wl(text):
    m = re.search(r"(\d+)\s*[–-]\s*(\d+)", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def flows(pg):
    # 1. Today's date arrows and the Today button
    try:
        goto(pg, "")
        d0 = pg.locator(f"{MAIN} input").first.input_value()
        pg.locator(f"{MAIN} button", has_text="◄").first.click()
        qc_core.settle(pg)
        d1 = pg.locator(f"{MAIN} input").first.input_value()
        s1 = page_state(pg)
        pg.locator(f"{MAIN} button", has_text="Today").first.click()
        qc_core.settle(pg)
        d2 = pg.locator(f"{MAIN} input").first.input_value()
        ok = d0 != d1 and d2 == d0 and not s1["exc"]
        out("today_date_arrows", "PASS" if ok else "FAIL", start=d0, back=d1, today=d2, exc=s1["exc"])
    except Exception as e:                                      # noqa: BLE001
        out("today_date_arrows", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 2. Every in-page link on Today, Promotions and the Official record lands on a working page
    for src in ("", "promotions", "official_record"):
        try:
            goto(pg, src)
            links = pg.eval_on_selector_all(f"{MAIN} a[href]", "as => as.map(a => [a.innerText.trim().slice(0,40), a.getAttribute('href')])")
            internal = [(t, h) for t, h in links if h and (h.startswith("/") or "localhost" in h) and t]
            seen = []
            for t, h in internal[:8]:
                goto(pg, src)
                try:
                    pg.locator(f"{MAIN} a[href='{h}']").first.click(timeout=8000)
                    qc_core.settle(pg)
                    s = page_state(pg)
                    seen.append({"link": t, "to": s["url"], "h1": s["h1"][:40], "exc": s["exc"]})
                except Exception as e:                          # noqa: BLE001
                    seen.append({"link": t, "error": type(e).__name__})
            bad = [x for x in seen if x.get("exc") or x.get("error")]
            out(f"links_on_{src or 'today'}", "FAIL" if bad else ("PASS" if seen else "INFO"), n=len(seen), links=seen)
        except Exception as e:                                  # noqa: BLE001
            out(f"links_on_{src or 'today'}", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 3. A sport chosen on one page follows the member to the next (in-app navigation)
    try:
        goto(pg, "")
        pill(pg, "NHL")
        trail = [dict(page="Today", **{k: v for k, v in page_state(pg).items() if k in ("url", "active", "exc")})]
        for lab in ("All picks", "Long shots", "Players", "Alt-line hit rates", "Official record", "Today"):
            side(pg, lab)
            s = page_state(pg)
            trail.append({"page": lab, "url": s["url"], "active": s["active"], "exc": s["exc"]})
        kept = [t for t in trail if any("NHL" in a for a in t["active"])]
        out("sport_follows_member", "PASS" if len(kept) == len(trail) else "INFO", kept=len(kept), of=len(trail),
            trail=trail)
    except Exception as e:                                      # noqa: BLE001
        out("sport_follows_member", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 4. Games: switching the sport switches the lab
    try:
        goto(pg, "")
        side(pg, "Games")
        a = page_state(pg)
        pill(pg, "NHL")
        b = page_state(pg)
        ok = "nhl" in b["url"].lower() and not b["exc"]
        out("games_switch_sport", "PASS" if ok else "FAIL", before=a["url"], after=b["url"], h1=b["h1"][:50],
            exc=b["exc"])
    except Exception as e:                                      # noqa: BLE001
        out("games_switch_sport", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 5. Ticking a row opens that row's card, on every table that offers it
    for slug in ("official_record", "long_shots", "alt_lines?sport=NBA", "pickem_board?sport=NBA", "trends?sport=NBA",
                 "soft_spots?sport=NBA", "hot_hand_engine", "best_bets?sport=NBA", "analyst_desk"):
        try:
            goto(pg, slug)
            n = pg.locator(f"{MAIN} [data-testid=stDataFrame]").count()
            done = []
            for i in range(min(n, 3)):
                cells = grid_cells(pg, i) or {"h": [], "c": []}
                if "Player" not in cells["h"] and "Game" not in cells["h"] and "Match" not in cells["h"]:
                    continue
                col = "Player" if "Player" in cells["h"] else ("Game" if "Game" in cells["h"] else "Match")
                ncol = len(cells["h"])
                name = cells["c"][cells["h"].index(col)] if ncol and len(cells["c"]) > cells["h"].index(col) else ""
                txt = tick_first_row(pg, i)
                match = bool(txt and name and name.split(" @ ")[0].split(" vs ")[0][:12].lower() in txt.lower())
                done.append({"table": i, "row": name[:40], "card": (txt or "")[:120], "matches": match})
                if txt:
                    close_dialog(pg)
                break                                           # one table per page is enough to prove the path
            bad = [d for d in done if not d["card"]]
            out(f"card_from_row:{slug}", "INFO" if not done else ("FAIL" if bad else
                                                                   ("PASS" if all(d["matches"] for d in done) else "CHECK")),
                tables=n, tried=done)
        except Exception as e:                                  # noqa: BLE001
            out(f"card_from_row:{slug}", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 6. Pick'em: the suggested entry fills the slip (session only -- nothing is saved or logged)
    try:
        goto(pg, "pickem_board")
        btn = pg.locator(f"{MAIN} button", has_text="Use this entry")
        if btn.count():
            btn.first.click()
            qc_core.settle(pg)
            s = page_state(pg)
            body = pg.inner_text(MAIN)
            m = re.search(r"(\d)\s*(?:of\s*\d\s*)?(?:legs?|picks?) in (?:your|the) entry", body, re.I)
            out("pickem_use_entry", "PASS" if not s["exc"] else "FAIL", slip=m.group(0) if m else None, exc=s["exc"],
                snippet=re.sub(r"\s+", " ", body[body.find("Your entry"):body.find("Your entry") + 200])
                if "Your entry" in body else None)
        else:
            out("pickem_use_entry", "INFO", note="no suggested entry on the board right now")
    except Exception as e:                                      # noqa: BLE001
        out("pickem_use_entry", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 7. Best prices: choosing a sport filters the board to that league
    try:
        goto(pg, "price_edge")
        pill(pg, "NBA")
        c = grid_cells(pg, 0) or {"h": [], "c": []}
        if c["h"] and "League" in c["h"]:
            k, w = c["h"].index("League"), len(c["h"])
            leagues = sorted({c["c"][j] for j in range(k, len(c["c"]), w)})
            out("best_prices_filter", "PASS" if leagues and set(leagues) <= {"NBA"} else "FAIL", leagues=leagues,
                headers=c["h"][:5])
        else:
            out("best_prices_filter", "INFO", headers=c["h"][:6], note="no table to read")
    except Exception as e:                                      # noqa: BLE001
        out("best_prices_filter", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 8. Official record: the sport pages add up to the all-sports record
    try:
        def rec(slug):
            goto(pg, slug)
            ms = pg.eval_on_selector_all(f"{MAIN} [data-testid=stMetric]", "ms => ms.map(m => m.innerText.replace(/\\s+/g,' '))")
            hit = [m for m in ms if m.lower().startswith("record")]
            return (hit[0] if hit else None)
        tot = rec("official_record")
        parts = {sp: rec(f"official_record?sport={sp}") for sp in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF")}
        tw = wl(tot.split(")", 1)[-1] if tot else "")
        sw = [wl(v.split(")", 1)[-1]) for v in parts.values() if v]
        summed = (sum(x[0] for x in sw if x), sum(x[1] for x in sw if x))
        out("official_record_adds_up", "PASS" if tw and tw == summed else "CHECK", all_sports=tot, by_sport=parts,
            summed=f"{summed[0]}–{summed[1]}")
    except Exception as e:                                      # noqa: BLE001
        out("official_record_adds_up", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")

    # 9. Players: choosing a player opens the player's view
    try:
        goto(pg, "players?sport=NBA")
        cb = pg.locator(f"{MAIN} [data-baseweb=select]").first
        cb.click(timeout=10000)
        pg.wait_for_timeout(1500)
        opt = pg.locator("[role=option]").nth(1)
        pick = opt.inner_text()[:40]
        opt.click(timeout=10000)
        qc_core.settle(pg)
        s = page_state(pg)
        dl = pg.query_selector("[role=dialog]")
        body = re.sub(r"\s+", " ", (dl.inner_text() if dl else pg.inner_text(MAIN)))
        out("players_pick", "PASS" if (pick.split(" (")[0][:10] in body and not s["exc"]) else "CHECK", picked=pick,
            dialog=bool(dl), exc=s["exc"])
    except Exception as e:                                      # noqa: BLE001
        out("players_pick", "FAIL", error=f"{type(e).__name__}: {str(e)[:120]}")


def main():
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    srv = qc_core.start(APP, 8611, AUD)
    t0 = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1600, "height": 1200})
        pg = ctx.new_page()
        pg.goto(f"{BASE}/", wait_until="domcontentloaded", timeout=120000)
        qc_core.settle(pg)
        flows(pg)
        ctx.close()
    srv.terminate()
    log = open("/tmp/h2_8611.log").read()
    print("SERVER-ERRORS", len(re.findall(r"Traceback", log)), "|",
          " / ".join(sorted({m.strip()[:120] for m in re.findall(r"\n(\w*Error: [^\n]*)", log)}))[:1500])
    print(f"DONE {BUILD} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
