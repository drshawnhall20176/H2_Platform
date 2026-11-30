"""Read-only speed profile (Nov 30): open each slow page COLD (a fresh process per page, as a first visitor after a
restart) against the real database, and print where the time goes -- function names and seconds only."""
import cProfile
import json
import os
import pstats
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_ONE = r'''
import cProfile, io, os, pstats, sys, time
sys.path.insert(0, %(here)r)
os.chdir(%(here)r)
from streamlit.testing.v1 import AppTest
pr = cProfile.Profile()
t0 = time.time()
at = AppTest.from_file(%(path)r, default_timeout=600)
at.secrets["AUDIENCE"] = %(aud)r
at.session_state["sport"] = %(sport)r
pr.enable()
try:
    at.run()
    ok = "exc" if at.exception else "ok"
except Exception as e:
    ok = "runner:" + type(e).__name__
pr.disable()
print(f"PAGE {os.path.basename(%(path)r)} sport={%(sport)r} {time.time() - t0:.1f}s {ok}")
st = pstats.Stats(pr)
rows = []
for (fn, line, name), (cc, nc, tt, ct, callers) in st.stats.items():
    rel = os.path.relpath(fn, %(here)r)
    if rel.startswith("..") or rel.startswith("<") or "site-packages" in fn or rel.startswith("tools/"):
        continue
    rows.append((ct, tt, nc, f"{rel}:{line} {name}"))
for ct, tt, nc, where in sorted(rows, reverse=True)[:18]:
    print(f"   {ct:7.2f}s cum {tt:6.2f}s self {nc:6d} calls  {where}")
# the biggest non-repo costs (network, database, pandas)
ext = []
for (fn, line, name), (cc, nc, tt, ct, callers) in st.stats.items():
    if "site-packages" in fn or fn.startswith("<"):
        ext.append((tt, nc, f"{os.path.basename(fn)}:{line} {name}"))
for tt, nc, where in sorted(ext, reverse=True)[:6]:
    print(f"   ext {tt:6.2f}s self {nc:6d} calls  {where}")
'''


def main():
    pages = os.environ.get("PAGES", "Today.py").split(",")
    aud = os.environ.get("AUDIENCE", "public")
    sport = os.environ.get("SPORT", "NBA")
    for p in pages:
        path = os.path.join(HERE, p) if os.path.exists(os.path.join(HERE, p)) else os.path.join(HERE, "views", p)
        code = _ONE % {"here": HERE, "path": path, "aud": aud, "sport": sport}
        try:
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=900, cwd=HERE)
            for line in out.stdout.splitlines():
                if line.startswith("PAGE") or line.startswith("   "):
                    print(line, flush=True)
            if out.returncode:
                print("   (exit", out.returncode, ")", (out.stderr or "").strip().splitlines()[-1:][:1])
        except subprocess.TimeoutExpired:
            print(f"PAGE {p} TIMEOUT 900s")


if __name__ == "__main__":
    main()
