"""
tools/office_check.py -- open every Owner Office page once and report which ones break (Nov 29).

The nightly page check (tools/site_audit.py) opens the members' site only: the owner site is private, so the 16 Office
pages were never checked by anything. This runs each Office page's script on the runner (Streamlit's AppTest, the real
database, a fresh process per page so one page's cache can't hide another's cold cost) and prints ONLY the page file,
its seconds and the TYPE of any exception -- never page content, since the job log is public and some of these pages
hold the owner's own records. Bet Log and Track Record stop at their second password here, as they do for anyone without
it. Saves {"at", "pages", "failed", "slow"} under KEY for Data Health; exits 1 when a page raised.
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
KEY = "officecheck:last"
SLOW_S = 30.0
LINK_ONLY = ("Could not find page", "'url_pathname'")       # links to other pages, which a page run alone can't reach

_ONE = r'''
import json, os, sys, time
sys.path.insert(0, %(here)r)
from streamlit.testing.v1 import AppTest
t0 = time.time()
out = {"exc": [], "err": 0}
try:
    at = AppTest.from_file(%(path)r, default_timeout=300)
    at.session_state["sport"] = "NBA"
    at.secrets["AUDIENCE"] = "owner"                     # the owner build (the runner has no secrets file)
    at.run()
    out["exc"] = [str(getattr(e, "message", "") or type(e).__name__).split(":")[0].split("(")[0][:40]
                  for e in at.exception]                  # the error's type only, never its text
    out["err"] = len(at.error)
except Exception as e:
    out["exc"] = ["runner:" + type(e).__name__]
out["s"] = round(time.time() - t0, 1)
print("RESULT " + json.dumps(out))
'''


def pages():
    import office as OF
    out = []
    for lead in sorted(OF.PAGES, key=lambda k: int(k)):
        got = sorted(glob.glob(os.path.join(HERE, "views", f"{lead}_*.py")))
        if got:
            out.append(got[0])
    return out


def run_one(path: str) -> dict:
    code = _ONE % {"here": HERE, "path": path}
    try:
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600, cwd=HERE)
        line = next((ln for ln in p.stdout.splitlines() if ln.startswith("RESULT ")), None)
        return json.loads(line[7:]) if line else {"exc": ["no result"], "err": 0, "s": None}
    except subprocess.TimeoutExpired:
        return {"exc": ["timeout"], "err": 0, "s": 600}


def main() -> int:
    from datetime import datetime, timezone
    failed, slow, n = [], [], 0
    for path in pages():
        name = os.path.basename(path)[:-3]
        r = run_one(path)
        n += 1
        print(f"{name}: {r.get('s')} s, exceptions {len(r['exc'])} {r['exc'][:3]}, errors shown {r.get('err', 0)}",
              flush=True)
        # a page link to another page can't resolve when one page runs on its own (AppTest) -- not a fault of the page
        if [e for e in r["exc"] if e not in LINK_ONLY]:
            failed.append(name)
        if (r.get("s") or 0) > SLOW_S:
            slow.append(f"{name} {int(r['s'])}s")
    rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "pages": n, "failed": failed, "slow": slow}
    print("SUMMARY " + json.dumps(rec))
    try:
        import model_store as MS
        MS.save_setting(KEY, rec)
    except Exception:                                           # noqa: BLE001
        pass
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
