"""Dec 2 memory: what each page costs on its own (fresh process per page) and which third-party packages it pulls in,
plus each heavy package's own import cost. Sizes and module names only."""
import os, subprocess, sys, json
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHILD = r'''
import os, sys, json, gc
sys.path.insert(0, os.getcwd())
def rss():
    for l in open("/proc/self/status"):
        if l.startswith("VmRSS"): return int(l.split()[1]) / 1024
mode, arg = sys.argv[1], sys.argv[2]
base = rss(); before = set(m.split(".")[0] for m in sys.modules)
if mode == "pkg":
    __import__(arg)
else:
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(arg, default_timeout=240); at.secrets["AUDIENCE"] = "public"; at.session_state["sport"] = "NBA"
    try: at.run()
    except Exception as e: print("ERR", type(e).__name__)
    del at; gc.collect()
after = set(m.split(".")[0] for m in sys.modules)
std = set(sys.stdlib_module_names)
new = sorted(m for m in after - before if m not in std and not m.startswith("_") and not os.path.exists(os.path.join(os.getcwd(), m + ".py")))
print(json.dumps({"rss0": round(base), "rss1": round(rss()), "new3p": new}))
'''
def run(mode, arg):
    r = subprocess.run([sys.executable, "-c", CHILD, mode, arg], cwd=HERE, capture_output=True, text=True, timeout=600)
    line = [l for l in r.stdout.splitlines() if l.startswith("{")]
    return json.loads(line[-1]) if line else {"err": (r.stderr or "")[-300:]}
print("== packages (fresh process each) ==")
for pkg in ("streamlit", "pandas", "numpy", "scipy", "scipy.stats", "sklearn", "polars", "pyarrow", "matplotlib.pyplot",
            "plotly.express", "plotly.graph_objects", "statsmodels.api", "lxml", "curl_cffi", "psycopg2"):
    d = run("pkg", pkg); print(f"{pkg:22s} {d.get('rss1', 0) - d.get('rss0', 0):7.0f} MB", d.get("err", ""), flush=True)
print("== pages (fresh process each) ==")
for page in ("Today.py", "views/57_Today.py", "views/1_#U2b50_Best_Bets.py", "views/32_NCAAF_Game_Lab.py",
             "views/59_Promotions.py", "views/62_Soft_Spots.py", "views/46_NBA_Game_Lab.py", "views/54_Live_Games.py",
             "views/61_Pickem_Board.py", "views/53_Long_Shots.py"):
    d = run("page", page)
    print(f"{page:34s} total {d.get('rss1', 0):6.0f} MB  third-party: {','.join(d.get('new3p') or [])[:300]}", d.get("err", ""), flush=True)
