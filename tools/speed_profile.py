"""Read-only speed profile (Nov 30): open each slow page COLD (a fresh process per page, as a first visitor after a
restart) against the real database, and print where the time goes -- function names and seconds only."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_ONE = r'''
import collections, os, sys, threading, time
sys.path.insert(0, %(here)r)
os.chdir(%(here)r)
from streamlit.testing.v1 import AppTest
HERE = %(here)r
cum, own = collections.Counter(), collections.Counter()
stop = threading.Event()
DT = 0.05
def sample():
    me = threading.get_ident()
    while not stop.is_set():
        for tid, fr in sys._current_frames().items():
            if tid == me:
                continue
            seen, first = set(), None
            f = fr
            while f is not None:
                fn = f.f_code.co_filename
                rel = os.path.relpath(fn, HERE) if fn.startswith(HERE) else None
                if rel and not rel.startswith("tools/"):
                    key = f"{rel}:{f.f_code.co_firstlineno} {f.f_code.co_name}"
                    if first is None:
                        first = f"{rel}:{f.f_lineno} {f.f_code.co_name}"
                    if key not in seen:
                        seen.add(key)
                        cum[key] += 1
                f = f.f_back
            if first:
                own[first] += 1
        time.sleep(DT)
SETS = []
if os.environ.get("TRACE_SETTINGS") == "1":
    import model_store as _MS, json as _json, re as _re
    _orig = _MS.get_setting
    def _traced(key, default=None, db_path=None):
        t = time.time()
        v = _orig(key, default, db_path)
        try:
            n = len(_json.dumps(v, default=str)) if v is not None else 0
        except Exception:
            n = -1
        SETS.append((time.time() - t, n, _re.sub(r"\d{4}-\d{2}-\d{2}", "<day>", str(key))))
        return v
    _MS.get_setting = _traced
th = threading.Thread(target=sample, daemon=True)
t0 = time.time()
SHELL = os.environ.get("SHELL_APP") == "1"
at = AppTest.from_file(os.path.join(HERE, "streamlit_app.py") if SHELL else %(path)r, default_timeout=600)
at.secrets["AUDIENCE"] = %(aud)r
at.session_state["sport"] = %(sport)r
import json as _j
for _k, _v in _j.loads(os.environ.get("EXTRA_STATE") or "{}").items():
    at.session_state[_k] = _v
if SHELL:
    at.switch_page(os.path.relpath(%(path)r, HERE))
COLD = None
if os.environ.get("WARM") == "1":
    try:
        at.run()
    except Exception:
        pass
    COLD = time.time() - t0
    t0 = time.time()
th.start()
try:
    at.run()
    ok = "exc" if at.exception else "ok"
    if at.exception:
        for _e in at.exception:
            print("   EXC", str(getattr(_e, "message", _e))[:300].replace("\n", " "))
except Exception as e:
    ok = "runner:" + type(e).__name__
stop.set()
print(f"PAGE {os.path.basename(%(path)r)} sport={%(sport)r} {time.time() - t0:.1f}s {ok}" + (f" (first visit {COLD:.1f}s)" if COLD is not None else ""))
for k, n in cum.most_common(int(os.environ.get('TOP', '22'))):
    print(f"   {n * DT:7.1f}s in   {k}")
for k, n in own.most_common(int(os.environ.get('TOP_AT', '8'))):
    print(f"   {n * DT:7.1f}s at   {k}")
if SETS:
    agg = {}
    for dt, n, k in SETS:
        a = agg.setdefault(k, [0, 0.0, 0])
        a[0] += 1; a[1] += dt; a[2] = max(a[2], n)
    print(f"   settings read: {len(SETS)} in {sum(x[0] for x in SETS):.1f}s")
    for k, (c, t, n) in sorted(agg.items(), key=lambda kv: -kv[1][1])[:15]:
        print(f"   setting {t:6.2f}s x{c:3d} {n / 1e3:8.0f} KB  {k}")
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
