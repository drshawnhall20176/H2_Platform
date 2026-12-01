import time
from playwright.sync_api import sync_playwright
URL = "https://h2discorduser.streamlit.app/hot_hand_engine?sport=NBA"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1400, "height": 1000})
    pg.goto(URL, wait_until="domcontentloaded", timeout=120000)
    fr = None
    for _ in range(120):
        for f in pg.frames:
            try:
                t = f.inner_text("body", timeout=1000)
            except Exception:
                continue
            if "get this app back up" in t:
                try: f.get_by_text("get this app back up").first.click(timeout=3000)
                except Exception: pass
            if "Tap a row to open its card" in t and "Favorite:" in t:
                fr = f
        if fr: break
        time.sleep(2)
    print("loaded", bool(fr))
    if fr:
        time.sleep(4)
        caps = fr.get_by_text("Tap a row to open its card")
        print("tap captions", caps.count())
        grids = fr.locator('[data-testid="stDataFrame"]')
        print("tables", grids.count())
        # the last big table is the main board; click its first data row's row-marker
        g = grids.nth(grids.count() - 1)
        g.scroll_into_view_if_needed()
        box = g.bounding_box()
        print("box", box)
        pg.mouse.click(box["x"] + 18, box["y"] + 36 + 17)
        time.sleep(6)
        txt = fr.inner_text("body")
        print("dialog", "Player card" in txt, "His props tonight" in txt)
        pass
    b.close()
