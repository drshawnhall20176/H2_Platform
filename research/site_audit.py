"""research/site_audit.py -- Dec 8 (owner: "every page is a new discovery"): run the members build and the owner build
on the runner and walk every page and tab, printing each page's layout: header, sport bar, record metrics, how-to-read,
alerts' first words, and every table's column headers. Layout only -- no table contents, no owner data (the Office
stays locked)."""
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = ("DATABASE_URL", "ODDS_API_KEY", "CFBD_API_KEY")
JS = r"""
() => {
  const main = document.querySelector('[data-testid=stMain]') || document.body;
  const txt = e => (e.innerText || '').trim().replace(/\s+/g, ' ');
  const out = {};
  const h = main.querySelector('h1, h2'); out.h1 = h ? txt(h).slice(0, 80) : txt(main).slice(0, 80);
  out.howto = [...main.querySelectorAll('[data-testid=stExpander] summary')].some(s => /How to read/i.test(s.innerText));
  out.expanders = [...main.querySelectorAll('[data-testid=stExpander] summary')].map(s => txt(s).slice(0, 50)).slice(0, 12);
  out.sportbar = [...main.querySelectorAll('button')].filter(b => /^(🌐|🏈|🏀|🏒|🌍|⚽|🎾|🥊)/.test(txt(b))).length;
  out.metrics = [...main.querySelectorAll('[data-testid=stMetricLabel]')].map(m => txt(m).slice(0, 40)).slice(0, 10);
  out.alerts = [...main.querySelectorAll('[data-testid=stAlert]')].map(a => txt(a).slice(0, 70)).slice(0, 6);
  out.tables = [...main.querySelectorAll('[data-testid=stDataFrame]')].map(df =>
      [...df.querySelectorAll('[role=columnheader]')].map(c => txt(c) || c.getAttribute('aria-label') || '').filter(x => x).slice(0, 12));
  out.tabs = [...main.querySelectorAll('[role=tab]')].map(t => txt(t).slice(0, 30));
  out.exception = [...main.querySelectorAll('[data-testid=stException]')].map(e => txt(e).slice(0, 120));
  return out;
}"""


def start(app, port, audience):
    os.makedirs(os.path.join(HERE, ".streamlit"), exist_ok=True)
    with open(os.path.join(HERE, ".streamlit", "secrets.toml"), "w") as f:       # never printed
        if audience:
            f.write(f'AUDIENCE = "{audience}"\n')
        for k in SECRETS:
            if os.environ.get(k):
                f.write(f'{k} = "{os.environ[k]}"\n')
    env = {k: v for k, v in os.environ.items() if k not in SECRETS}
    srv = subprocess.Popen([sys.executable, "-m", "streamlit", "run", app, "--server.headless", "true",
                            "--server.port", str(port), "--browser.gatherUsageStats", "false"], cwd=HERE, env=env,
                           stdout=open(f"/tmp/h2_{port}.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(90):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=5)
            break
        except Exception:                                       # noqa: BLE001
            time.sleep(2)
    time.sleep(3)
    return srv


def settle(pg, cap=75):
    t0 = time.time()
    pg.wait_for_timeout(4000)
    while time.time() - t0 < cap:
        if not pg.query_selector('[data-testid=stStatusWidget] [data-testid=stStatusWidgetRunningIcon]') and \
                not pg.query_selector('[data-testid=stSkeleton]'):
            pg.wait_for_timeout(2500)
            if not pg.query_selector('[data-testid=stStatusWidget] [data-testid=stStatusWidgetRunningIcon]'):
                return
        pg.wait_for_timeout(1500)


SLUGS = ("command_center best_bets graded_picks suggested_parlays slip_lab hot_hand_engine matchup_lab nfl_matchup_lab "
         "anytime_td_engine qb_lab edge_board league_schedules ncaaf_qb_lab ncaaf_matchup_lab ncaaf_player_lines "
         "ncaaf_game_lab nfl_player_lines nfl_game_lab ncaaf_hot_hand_engine ncaaf_anytime_td_engine nfl_hot_hand_engine "
         "position_matchups analyst_desk analyst_record tennis_lab intl_hoops soccer_lab ncaamb_game_lab nba_game_lab "
         "nhl_game_lab game_script pickem_board soft_spots alt_lines price_edge market_guide official_record dmv_daily "
         "edge_reports discord_picks trends promotions players model_record live_games long_shots").split()
SPORT_OF = {"nfl_": "NFL", "ncaaf_": "NCAAF", "nba_": "NBA", "nhl_": "NHL", "ncaamb_": "NCAAMB", "qb_lab": "NFL",
            "anytime_td": "NFL", "tennis": "TENNIS", "intl_": "INTL", "soccer": "SOCCER"}


def crawl(build, port, b):
    ctx = b.new_context(viewport={"width": 2400, "height": 1400})
    pg = ctx.new_page()
    pg.goto(f"http://localhost:{port}/", wait_until="domcontentloaded", timeout=120000)
    settle(pg)
    for _ in range(3):                                          # the sidebar folds pages under "View more"
        try:
            more = pg.get_by_text("View more", exact=False)
            if more.count():
                more.first.click(timeout=4000)
                pg.wait_for_timeout(1500)
        except Exception:                                       # noqa: BLE001
            break
    links = pg.eval_on_selector_all('[data-testid=stSidebar] a[href]', 'as => as.map(a => [a.innerText.trim(), a.getAttribute("href")])')
    seen = []
    for name, href in links:
        path = href.split("/")[-1]
        if path in [s for _, s in seen]:
            continue
        seen.append((name, path))
    for slug in SLUGS:                                          # every page, not just the sidebar's first ten
        if slug not in [s for _, s in seen]:
            seen.append((slug, slug))
    for slug in ("players", "pickem_board", "price_edge", "alt_lines", "soft_spots", "long_shots", "trends"):
        for sk in ("NBA", "NHL", "NCAAMB"):                     # the cross-sport pages, one sport at a time
            seen.append((f"{slug}·{sk}", f"{slug}?sport={sk}"))
    print(f"\n######## {build}: {len(seen)} pages", flush=True)
    for name, path in seen:
        if "?" not in path:
            sk = next((v for k, v in SPORT_OF.items() if path.startswith(k)), None)
            if sk:
                path = f"{path}?sport={sk}"
        try:
            pg.goto(f"http://localhost:{port}/{path}", wait_until="domcontentloaded", timeout=120000)
            settle(pg)
            info = pg.evaluate(JS)
            info["tab_tables"] = {}
            for i, t in enumerate(info.get("tabs") or []):
                try:
                    pg.locator('[data-testid=stMain] [role=tab]').nth(i).click(timeout=5000)
                    pg.wait_for_timeout(2500)
                    info["tab_tables"][t] = pg.evaluate(JS)["tables"]
                except Exception:                               # noqa: BLE001
                    pass
            print("PAGE " + json.dumps({"build": build, "nav": " ".join(name.split()), "path": path, **info},
                                       ensure_ascii=False), flush=True)
        except Exception as e:                                  # noqa: BLE001
            print(f"PAGE-ERR {build} {path}: {type(e).__name__}", flush=True)
    ctx.close()


def main():
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        srv = start("streamlit_app_discord.py", 8601, "public")
        crawl("members", 8601, b)
        srv.terminate()
        srv.wait(30)
        srv = start("streamlit_app.py", 8602, None)
        crawl("owner", 8602, b)
        srv.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
