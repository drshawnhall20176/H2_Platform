"""
live_profile.py -- where a page's load time goes ON STREAMLIT'S OWN SERVERS (Nov 30, owner: "it is unacceptable for
speed to be below an A").

The runner profiles (tools/speed_profile.py) run ~3x faster than Streamlit Community Cloud, so a page that loads in
2.9 s there took 10.5 s live. Add ?profile=1 to any owner-site URL: the whole run (menu, sport picker and the page) is
sampled every 25 ms across every thread, and an owner-only expander at the bottom lists the slowest functions -- "in"
counts time inside a function and everything it calls; "at" counts where the code itself was.

Owner deployment only; off unless asked for in the URL; never raises.
"""
from __future__ import annotations

import collections
import os
import sys
import threading
import time
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 0.025


class Sampler:
    def __init__(self, dt: float = DT):
        self.dt = dt
        self.cum: collections.Counter = collections.Counter()
        self.own: collections.Counter = collections.Counter()
        self.n = 0
        self._stop = threading.Event()
        self._th: Optional[threading.Thread] = None
        self.t0 = time.perf_counter()
        self.t1: Optional[float] = None

    def _loop(self):
        me = threading.get_ident()
        while not self._stop.is_set():
            for tid, fr in list(sys._current_frames().items()):
                if tid == me:
                    continue
                seen, first, f = set(), None, fr
                while f is not None:
                    fn = f.f_code.co_filename
                    if fn.startswith(HERE) and "site-packages" not in fn:
                        rel = os.path.relpath(fn, HERE)
                        key = f"{rel}:{f.f_code.co_firstlineno} {f.f_code.co_name}"
                        if first is None:
                            first = f"{rel}:{f.f_lineno} {f.f_code.co_name}"
                        if key not in seen:
                            seen.add(key)
                            self.cum[key] += 1
                    f = f.f_back
                if first:
                    self.own[first] += 1
            self.n += 1
            time.sleep(self.dt)

    def start(self) -> "Sampler":
        self._th = threading.Thread(target=self._loop, daemon=True, name="live_profile")
        self._th.start()
        return self

    def stop(self) -> "Sampler":
        self._stop.set()
        self.t1 = time.perf_counter()
        return self

    def report(self, top: int = 25) -> str:
        total = (self.t1 or time.perf_counter()) - self.t0
        lines = [f"**{total:.1f}s** this run · {self.n} samples every {int(self.dt * 1000)} ms", "", "**Time in** "
                 "(a function and everything it calls)"]
        lines += [f"- {c * self.dt:5.2f}s  `{k}`" for k, c in self.cum.most_common(top)]
        lines += ["", "**Time at** (the line running)"]
        lines += [f"- {c * self.dt:5.2f}s  `{k}`" for k, c in self.own.most_common(12)]
        return "\n".join(lines)


def wanted() -> bool:
    try:
        import streamlit as st
        if st.secrets.get("AUDIENCE", "owner") != "owner":
            return False
        # Nov 30: sticky for the session -- page links, row ticks and card clicks drop the URL's ?profile=1, so once a
        # run sees it every later run in the session is profiled too, until ?profile=0
        q = str(st.query_params.get("profile", ""))
        if q in ("0", "1"):
            st.session_state["_h2_profile"] = q == "1"
        return bool(st.session_state.get("_h2_profile"))
    except Exception:                                           # noqa: BLE001
        return False


_LAST: dict = {}                    # page -> the last profiled load's report (pages that end with st.stop() can't
                                    # draw after it, so their report shows on the next profiled load)


def _page() -> str:
    try:
        import streamlit as st
        return str(getattr(st.context, "url", "") or "").split("?")[0].rstrip("/").split("/")[-1] or "today"
    except Exception:                                           # noqa: BLE001
        return "?"


def begin() -> Optional[Sampler]:
    try:
        if not wanted():
            return None
        prev = _LAST.get(_page())
        if prev:
            import streamlit as st
            with st.expander("🔬 Live profile of the previous load of this page (only you see this)", expanded=False):
                st.markdown(prev)
        return Sampler().start()
    except Exception:                                           # noqa: BLE001
        return None


def end(s: Optional[Sampler]) -> None:
    if s is None:
        return
    try:
        s.stop()
        rep = s.report()
        if len(_LAST) > 40:
            _LAST.pop(next(iter(_LAST)))
        _LAST[_page()] = rep
        import streamlit as st
        with st.expander("🔬 Live profile of this load (only you see this)", expanded=True):
            st.markdown(rep)
    except Exception:                                           # noqa: BLE001
        pass


import contextlib


@contextlib.contextmanager
def section(label: str):
    """Nov 30 (owner: "how long it takes the cards to open"): profile one part of a run -- a player or game card --
    and show it at the bottom of that part. Owner + ?profile=1 only; otherwise does nothing. Never raises."""
    s = None
    try:
        if wanted():
            s = Sampler().start()
    except Exception:                                           # noqa: BLE001
        s = None
    try:
        yield
    finally:
        if s is not None:
            try:
                s.stop()
                import streamlit as st
                with st.expander(f"🔬 Live profile of this {label} (only you see this)", expanded=False):
                    st.markdown(s.report())
            except Exception:                                   # noqa: BLE001
                pass

