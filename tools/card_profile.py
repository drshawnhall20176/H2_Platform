"""Read-only (Nov 30): time player cards as Best prices opens them -- the first card of a game, then another player
from the same game -- against the real database, with where the time goes. Names of functions and seconds only."""
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)


def script():
    import os, sys, time, collections, threading
    sys.path.insert(0, os.getcwd())
    import streamlit as st
    import today_visual as TV
    HERE = os.getcwd()
    import nav_layout as NL
    st.session_state[NL.PREVIEW_KEY] = True                     # the customer layout's card extras, as the owner sees
    rows = TV.all_props("NBA")
    games = []
    for r in rows:
        g = r.get("game") or r.get("Game")
        if g and g not in games:
            games.append(g)
    print(f"CARD rows={len(rows)} games={len(games)}", flush=True)

    def sample(fn):
        cum = collections.Counter(); stop = threading.Event(); me = []
        def loop():
            me.append(threading.get_ident())
            while not stop.is_set():
                for tid, fr in sys._current_frames().items():
                    if me and tid == me[0]:
                        continue
                    seen = set(); f = fr
                    while f is not None:
                        fn_ = f.f_code.co_filename
                        if fn_.startswith(HERE) and "site-packages" not in fn_ and "/tools/" not in fn_:
                            k = f"{os.path.relpath(fn_, HERE)}:{f.f_code.co_firstlineno} {f.f_code.co_name}"
                            if k not in seen:
                                seen.add(k); cum[k] += 1
                        f = f.f_back
                time.sleep(0.02)
        th = threading.Thread(target=loop, daemon=True); th.start()
        t0 = time.time()
        try:
            fn()
        except Exception as e:
            print("   EXC", type(e).__name__, str(e)[:150], flush=True)
        dt = time.time() - t0
        stop.set()
        return dt, cum

    for g in games[:2]:
        ps = []
        for r in rows:
            if (r.get("game") or r.get("Game")) == g and TV.player_of(r) not in [TV.player_of(x) for x in ps]:
                ps.append(r)
            if len(ps) >= 3:
                break
        for i, r in enumerate(ps):
            dt, cum = sample(lambda: TV.player_view(r, "NBA", rows, key=f"k{i}_{abs(hash(g))}"))
            print(f"CARD game#{games.index(g)} player#{i} {dt:.2f}s", flush=True)
            if i <= 1:
                for k, n in cum.most_common(30):
                    print(f"   {n * 0.02:6.2f}s in {k}", flush=True)


if __name__ == "__main__":
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_function(script, default_timeout=600)
    at.secrets["AUDIENCE"] = "owner"
    at.run()
    for e in at.exception or []:
        print("EXC", str(getattr(e, "message", e))[:300])
