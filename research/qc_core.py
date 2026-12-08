"""research/qc_core.py -- Dec 8 (owner: "a pre go-live QC and Technical Readiness check"). Runs a build on the runner
and walks every page and tab, recording what a member sees: title, header, how-to, sport bar, metrics (label=value),
alerts, every table's headers and its first visible cells, raw None/nan/undefined anywhere, errors, load time.
Public-facing data only: the Owner Office stays locked."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = ("DATABASE_URL", "ODDS_API_KEY", "CFBD_API_KEY")
SLUGS = ("best_bets pickem_board live_games long_shots price_edge edge_reports promotions players hot_hand_engine "
         "analyst_desk analyst_record soft_spots alt_lines market_guide official_record dmv_daily discord_picks trends "
         "model_record league_schedules nba_game_lab?sport=NBA nhl_game_lab?sport=NHL ncaamb_game_lab?sport=NCAAMB "
         "nfl_game_lab?sport=NFL ncaaf_game_lab?sport=NCAAF intl_hoops?sport=INTL soccer_lab?sport=SOCCER "
         "tennis_lab?sport=TENNIS nfl_hot_hand_engine?sport=NFL ncaaf_hot_hand_engine?sport=NCAAF "
         "players?sport=NBA players?sport=NHL players?sport=NCAAMB players?sport=NFL soft_spots?sport=NHL "
         "alt_lines?sport=NHL trends?sport=NHL long_shots?sport=NBA price_edge?sport=NBA pickem_board?sport=NBA "
         "best_bets?sport=NBA best_bets?sport=NHL live_games?sport=NBA official_record?sport=NBA").split()
JS = r"""
() => {
  const main = document.querySelector('[data-testid=stMain]') || document.body;
  const txt = e => (e.innerText || '').trim().replace(/\s+/g, ' ');
  const out = {};
  const h = main.querySelector('h1, h2'); out.h1 = h ? txt(h).slice(0, 90) : txt(main).slice(0, 90);
  out.howto = [...main.querySelectorAll('[data-testid=stExpander] summary')].some(s => /How to read/i.test(s.innerText));
  out.sportbar = [...main.querySelectorAll('button')].filter(b => /^(🌐|🏈|🏀|🏒|🌍|⚽|🎾|🥊)/.test(txt(b))).length;
  out.metrics = [...main.querySelectorAll('[data-testid=stMetric]')].map(m => txt(m).slice(0, 80)).slice(0, 14);
  out.alerts = [...main.querySelectorAll('[data-testid=stAlert]')].map(a => txt(a).slice(0, 110)).slice(0, 8);
  out.tables = [...main.querySelectorAll('[data-testid=stDataFrame]')].map(df => ({
      h: [...df.querySelectorAll('[role=columnheader]')].map(c => txt(c) || c.getAttribute('aria-label') || '').filter(x => x).slice(0, 14),
      c: [...df.querySelectorAll('[role=gridcell]')].map(c => txt(c)).slice(0, 60)}));
  out.tabs = [...main.querySelectorAll('[role=tab]')].map(t => txt(t).slice(0, 30));
  out.exception = [...main.querySelectorAll('[data-testid=stException]')].map(e => txt(e).slice(0, 160));
  const body = txt(main);
  out.raw = (body.match(/(?<![A-Za-z])(None|nan|NaN|NaT|undefined|null|Infinity|\$nan|nan%)(?![A-Za-z])/g) || []).slice(0, 8);
  out.errs = (body.match(/(Traceback|KeyError|TypeError|ValueError|AttributeError|Exception:|could not load|failed to load)[^.]{0,80}/gi) || []).slice(0, 4);
  out.times = (body.match(/\b\d{1,2}:\d{2}\s?(AM|PM|am|pm)?( ET| EST)?/g) || []).slice(0, 6);
  out.pcts = (body.match(/\b0\.\d{2,3}\b|\b\d{1,3}(\.\d)?%/g) || []).slice(0, 6);
  out.width = document.documentElement.scrollWidth > window.innerWidth + 4;
  out.chars = body.length;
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
    env["H2_QC"] = "1"                                          # QC page views never count as member usage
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


def settle(pg, cap=80):
    t0 = time.time()
    pg.wait_for_timeout(3000)
    while time.time() - t0 < cap:
        if not pg.query_selector('[data-testid=stStatusWidgetRunningIcon]') and \
                not pg.query_selector('[data-testid=stSkeleton]'):
            pg.wait_for_timeout(2000)
            if not pg.query_selector('[data-testid=stStatusWidgetRunningIcon]'):
                break
        pg.wait_for_timeout(1000)
    return round(time.time() - t0, 1)


def run(build, app, audience, viewport, slugs=SLUGS):
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.48.0"], check=True)
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True,
                   stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    srv = start(app, 8611, audience)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport=viewport)
        pg = ctx.new_page()
        pg.goto("http://localhost:8611/", wait_until="domcontentloaded", timeout=120000)
        settle(pg)
        nav = pg.eval_on_selector_all('[data-testid=stSidebar] a[href]',
                                      'as => as.map(a => [a.innerText.trim().replace(/\\s+/g," "), a.getAttribute("href").split("/").pop()])')
        names = {s: n for n, s in nav}
        print("NAV " + json.dumps(nav, ensure_ascii=False), flush=True)
        for slug in [""] + list(slugs):
            try:
                pg.goto(f"http://localhost:8611/{slug}", wait_until="domcontentloaded", timeout=120000)
                secs = settle(pg)
                info = pg.evaluate(JS)
                info["tab_tables"] = {}
                for i, t in enumerate(info.get("tabs") or []):
                    try:
                        pg.locator('[data-testid=stMain] [role=tab]').nth(i).click(timeout=5000)
                        pg.wait_for_timeout(2500)
                        info["tab_tables"][t] = pg.evaluate(JS)["tables"]
                    except Exception:                           # noqa: BLE001
                        pass
                print("QC " + json.dumps({"build": build, "slug": slug or "(home)", "nav": names.get(slug.split("?")[0]),
                                          "secs": secs, **info}, ensure_ascii=False), flush=True)
            except Exception as e:                              # noqa: BLE001
                print(f"QC-ERR {build} {slug}: {type(e).__name__}", flush=True)
        ctx.close()
    srv.terminate()
    log = open("/tmp/h2_8611.log").read()
    print("SERVER-ERRORS", len(re.findall(r"Traceback", log)), "|",
          " / ".join(sorted({m.strip()[:120] for m in re.findall(r"\n(\w*Error: [^\n]*)", log)}))[:1500])
