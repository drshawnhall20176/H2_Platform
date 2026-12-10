"""
cache_guard.py — keep the app inside Streamlit Community Cloud's memory (Nov 20).

Owner: "my platform loves to crash Streamlit's resource requirements." Streamlit restarts an app that runs out of memory.
Most of what this platform holds in memory is st.cache_data results -- 228 cached functions, nearly all keyed by
sport x date x book x settings, and (until now) all but a few with no limit on how many results they keep. Results past
their ttl are only dropped when that same function is called again, so a busy day piles up boards, slates and game
logs for every combination anyone opened.

Two guards, installed by streamlit_app.py before anything else is imported:
  1. install(): every st.cache_data without its own max_entries keeps at most DEFAULT_MAX_ENTRIES results (oldest
     dropped first) -- the same answer for the next visitor, a ceiling on the pile.
  2. watchdog(): before each page run, if the process is using more than the limit (H2_MEM_LIMIT_MB, default 1300 MB),
     clear the data caches and collect garbage -- the next visitor waits for a rebuild instead of everyone getting the
     "Oh no" page. At most once a minute; each clear is printed to the app log with the memory before and after.
"""
from __future__ import annotations

import gc
import os
import time

LIMIT_MB = 2000                    # Nov 30: both sites sit ~850 MB in normal use after a restart (heartbeat), so
                                   # 1000 cleared every cache all day; the outages were the reload leak (fixed)
                                   # Dec 2: 1500 -> 2000. A page-by-page probe (fresh process per page) found no leak:
                                   # each page costs 175-400 MB alone, mostly libraries (pandas 120, plotly 128,
                                   # scipy.stats 93, pyarrow 77, polars 57), and a site that has served the main pages
                                   # settles at 1.2-1.4 GB with only ~14 MB in Streamlit's caches. Streamlit Community
                                   # Cloud allows up to 2.7 GB, so 1500 flagged a normal morning red; 2000 still clears
                                   # with 700 MB to spare.
DEFAULT_MAX_ENTRIES = 150          # Nov 25: 300 -> 150 after the Nov 24 out-of-memory restart (30+ in-place reloads)
_STATE = {"last": 0.0, "clears": 0, "trimmed": 0.0, "arenas": None, "beat": 0.0, "peak": 0.0}
BEAT_EVERY = 60                    # seconds between memory heartbeats saved to the database
BACKOFF_S = 900                    # a clear that didn't help: no more clears for 15 minutes
DETAIL_EVERY = 300                 # seconds between the heartbeat's "what holds the memory" detail
BEAT_KEY = "memory:{audience}"
DETAIL_KEY = "memory_detail:{audience}"
HISTORY_KEY = "memory_history:{audience}"      # Dec 3: the flight recorder -- one point per DETAIL_EVERY, 48 hours
HISTORY_MAX = 576
TRIM_EVERY = 60                    # seconds between hand-backs of freed memory (tidy)
ARENAS = 2
# Dec 10 (members' site at 2.5-2.7 GB, Streamlit's ceiling; 31 cache clears that freed nothing): big temporary blocks
# (odds feeds decoded, the day's line snapshots read) are now taken straight from the system and handed back when freed,
# instead of staying in the heap. A/B on the runner, 14 Pick'em visits each (research/pickem_leak.py): 1,266 MB with
# glibc's defaults vs 978 MB with these, both flat after the second visit.
MMAP_THRESHOLD = 65536             # M_MMAP_THRESHOLD (-3): blocks this big or bigger come from mmap
TRIM_THRESHOLD = 131072            # M_TRIM_THRESHOLD (-1): hand back a freed heap top past this size


# --------------------------------------------------------------------------- the C heap (Nov 29)
# Nov 28-29: the members' site went over its memory limit twice. A probe (research/memory_probe.py: Today, Long Shots,
# Pick'em and Live opened as fresh visitors, four rounds) found Python itself holding ~190 MB while the process held
# ~1.1-1.4 GB: the rest was memory Python had already freed but the C allocator kept -- one heap ("arena") per thread
# (Pick'em and Live read their feeds in parallel threads), never handed back. Clearing the data caches can't shrink
# that, so the watchdog cleared caches over and over while memory kept climbing. Two fixes: at most ARENAS heaps, and
# freed memory handed back to the system (malloc_trim) after a page runs and after every clear.
def _libc():
    try:
        import ctypes
        return ctypes.CDLL("libc.so.6")
    except Exception:                                           # noqa: BLE001 -- not glibc (Mac, Windows)
        return None


def cap_arenas(n: int = ARENAS, libc=None) -> bool:
    if _STATE["arenas"] is not None:
        return _STATE["arenas"]
    lib = libc or _libc()
    ok = False
    try:
        ok = bool(lib and lib.mallopt(-8, int(n)))              # -8 = M_ARENA_MAX
        if ok:
            lib.mallopt(-3, MMAP_THRESHOLD)                     # -3 = M_MMAP_THRESHOLD
            lib.mallopt(-1, TRIM_THRESHOLD)                     # -1 = M_TRIM_THRESHOLD
    except Exception:                                           # noqa: BLE001
        ok = False
    _STATE["arenas"] = ok
    return ok


def trim(libc=None) -> bool:
    """Hand the memory Python has freed back to the system. True when it ran."""
    lib = libc or _libc()
    try:
        if not lib:
            return False
        lib.malloc_trim(0)
        return True
    except Exception:                                           # noqa: BLE001
        return False


def tidy(now: float | None = None, libc=None) -> bool:
    """After a page run: trim at most once every TRIM_EVERY seconds. True when it trimmed."""
    now = time.time() if now is None else now
    if now - _STATE["trimmed"] < TRIM_EVERY:
        return False
    _STATE["trimmed"] = now
    return trim(libc)


def install() -> None:
    cap_arenas()
    import streamlit as st
    if getattr(st.cache_data, "_h2_guard", False):
        return
    orig = st.cache_data

    class _Guarded:
        _h2_guard = True

        def __call__(self, func=None, **kw):
            kw.setdefault("max_entries", DEFAULT_MAX_ENTRIES)
            return orig(func, **kw) if func is not None else orig(**kw)

        def clear(self):                                        # Nov 30: Refresh buttons and the watchdog also
            orig.clear()                                        # empty the engines' and the odds' own caches
            clear_module_caches()

        def __getattr__(self, name):                            # anything else
            return getattr(orig, name)

    st.cache_data = _Guarded()


def rss_mb() -> float | None:
    """The process's resident memory in MB (Linux), or None."""
    try:
        with open("/proc/self/statm") as fh:
            pages = int(fh.read().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE") / 1e6
    except Exception:                                           # noqa: BLE001 -- not Linux
        return None


def limit_mb() -> float:
    try:
        return float(os.environ.get("H2_MEM_LIMIT_MB") or LIMIT_MB)
    except ValueError:
        return float(LIMIT_MB)


def clear_module_caches() -> int:
    """Nov 21 (page audit): the engines' own in-process response caches (ncaamb_engine._response_cache grew past 1 GB
    on one college basketball page) -- emptied with the data caches."""
    import sys
    n = 0
    for name in ("nba_engine", "ncaamb_engine", "wnba_engine", "nhl_engine", "nfl_engine", "ncaaf_engine",
                 "basketball_engine"):
        m = sys.modules.get(name)
        c = getattr(m, "_response_cache", None) if m else None
        if isinstance(c, dict):
            n += len(c)
            c.clear()
    ds = sys.modules.get("day_store")                           # Nov 30: Model Record's parsed sections
    dm = getattr(ds, "_MEMO", None) if ds else None
    if isinstance(dm, dict):
        n += len(dm)
        dm.clear()
    glr = sys.modules.get("game_line_recap")                    # Nov 30: the recap's day grades
    gm = getattr(glr, "_GRADE_MEMO", None) if glr else None
    if isinstance(gm, dict):
        n += len(gm)
        gm.clear()
    al = sys.modules.get("analyst_ledger")                      # Nov 30: the analyst ledger's minute-long copy
    memo = getattr(al, "_CALLS_MEMO", None) if al else None
    if isinstance(memo, dict):
        n += len(memo)
        memo.clear()
    for mod, attr in (("pick_records", "_TAG_MEMO"), ("pick_records", "_LEAN_MEMO"), ("model_record", "_LH_MEMO"),
                      ("grading_history", "_RECORDED_MEMO"), ("betlog", "_BETS_MEMO"), ("model_store", "_READ_MEMO"),
                      ("line_history", "_INDEX_MEMO"), ("shown_cal", "_CACHE"), ("bet_timing", "_MEMO"),
                      ("nfl_engine", "_WEEKLY"), ("position_data", "_FOOTBALL_PGAMES"),   # Dec 3: one season each
                      ("position_data", "_NFL_PRIOR")):   # Nov 30: morning-review reads
        m = sys.modules.get(mod)
        c = getattr(m, attr, None) if m else None
        if isinstance(c, dict):
            n += len(c)
            c.clear()
    bbd = sys.modules.get("best_bets_data")                     # Nov 30: the odds feed's kept copies
    odds = getattr(bbd, "_ODDS", None) if bbd else None
    if isinstance(odds, dict):
        n += len(odds)
        odds.clear()
    return n


def watchdog(now: float | None = None, rss=None, clear=None) -> bool:
    """Clear the data caches if memory is over the limit. True when it cleared."""
    now = time.time() if now is None else now
    used = rss_mb() if rss is None else rss
    if used is None or used < limit_mb() or now - _STATE["last"] < 60 or now < _STATE.get("backoff_until", 0.0):
        return False
    if clear is None:
        import streamlit as st
        clear = st.cache_data.clear
    clear()
    clear_module_caches()
    gc.collect()
    trim()
    _STATE["last"] = now
    _STATE["clears"] += 1
    after = rss_mb()
    # Nov 30 (live heartbeat: both sites sat near 2 GB and the clears didn't move them -- the memory wasn't in the
    # caches -- so every page was rebuilt cold once a minute for nothing): a clear that leaves memory over the limit
    # backs the watchdog off for BACKOFF_S.
    if after is not None and after > limit_mb() * 0.95:
        _STATE["backoff_until"] = now + BACKOFF_S
    print(f"[cache_guard] memory {used:.0f} MB over {limit_mb():.0f} MB: data caches cleared"
          + (f", now {after:.0f} MB" if after is not None else "") + f" (clear #{_STATE['clears']})")
    return True


# --------------------------------------------------------------------------- the reload race (Nov 20)
# Streamlit Cloud reloads the code in place when a change is pushed ("Updated app!"). A page that is importing a module
# at that instant can find it half-replaced and crash -- the owner's log: "'NoneType' object has no attribute
# '__dict__'" importing sports.py right after an update. That's a timing accident, not a bug in the page, so the page
# is simply run again once.
def is_reload_race(exc: BaseException) -> bool:
    msg = str(exc)
    return (isinstance(exc, AttributeError) and "'NoneType' object has no attribute '__dict__'" in msg) or \
        (isinstance(exc, ImportError) and "partially initialized module" in msg)


def safe_import(name: str, tries: int = 3):
    """importlib.import_module, retried when a code reload catches it half-way."""
    import importlib
    import sys
    for i in range(tries):
        try:
            return importlib.import_module(name)
        except (AttributeError, ImportError) as exc:
            if not is_reload_race(exc) or i == tries - 1:
                raise
            sys.modules.pop(name, None)
            time.sleep(0.3 * (i + 1))


# --------------------------------------------------------------------------- the heartbeat (Nov 30)
# Owner: "it is unacceptable for functionality to be below an A." The members' site went over its memory limit twice
# without anyone seeing it coming. Each site now saves its memory use once a minute (and the day's peak), so Data Health
# and the audits can see the trend -- before Streamlit shows its over-limit page.
def record_history(audience: str, d: dict, win_peak: float, save=None, get=None) -> None:
    """Dec 3 (owner: "find the cause and fix it, not patch it"): the members' site went over its limit from 10 PM to
    1 AM and the heartbeat only kept the latest minute, so nothing showed what climbed. One compact point per detail
    (every 5 minutes) for the last 48 hours: memory now and the highest since the last point, sessions, threads, the
    biggest in-process tables (module_tables) and Streamlit's caches. Never raises."""
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        if "hist" not in _STATE:                                # once per process: continue the saved series
            _STATE["hist"] = list(get(HISTORY_KEY.format(audience=audience), None) or [])
        point = {"at": d.get("at"), "rss": d.get("rss_mb"), "peak": win_peak, "sess": d.get("sessions"),
                 "active": d.get("active_sessions"), "thr": d.get("threads"), "cache": d.get("cache_mb_total"),
                 "tables": d.get("module_tables"), "pid": os.getpid(),
                 "grew": sorted(([p, n, round(mb)] for p, (n, mb) in (_STATE.get("grow") or {}).items()),
                                key=lambda x: -x[2])[:6]}       # since the last point: page, runs, MB gained
        _STATE["grow"] = {}
        _STATE["hist"] = (_STATE["hist"] + [point])[-HISTORY_MAX:]
        save(HISTORY_KEY.format(audience=audience), _STATE["hist"])
    except Exception:                                           # noqa: BLE001
        pass


def module_tables(n: int = 8, floor: int = 2000) -> list:
    """The project's biggest in-process tables: module-level dicts/lists with at least `floor` entries, counting one
    level down (a memo of {key: (time, rows)} counts the rows). Names and counts only -- cheap (len, no sizing)."""
    import sys
    out = []
    try:
        root = os.path.dirname(os.path.abspath(__file__))
        for name, mod in list(sys.modules.items()):
            f = getattr(mod, "__file__", None) or ""
            if not f.startswith(root) or "site-packages" in f:
                continue
            for attr, v in list(vars(mod).items()):
                if attr.startswith("__") or not isinstance(v, (dict, list)):
                    continue
                total = len(v)
                try:
                    for x in list(v.values() if isinstance(v, dict) else v)[:50]:
                        for y in (x if isinstance(x, tuple) else (x,)):
                            if isinstance(y, (dict, list)):
                                total += len(y)
                except Exception:                               # noqa: BLE001
                    pass
                if total >= floor:
                    out.append([f"{name}.{attr}", total])
    except Exception:                                           # noqa: BLE001
        pass
    return sorted(out, key=lambda x: -x[1])[:n]


def heartbeat(now: float | None = None, save=None, audience: str | None = None, get=None) -> bool:
    """Save {"at", "rss_mb", "peak_mb", "limit_mb", "clears"} at most once a minute. True when it saved."""
    now = time.time() if now is None else now
    used = rss_mb()
    if used is not None:
        _STATE["peak"] = max(_STATE["peak"], used)
        _STATE["win_peak"] = max(_STATE.get("win_peak", 0.0), used)   # the highest since the last history point
    if now - _STATE["beat"] < BEAT_EVERY or used is None:
        return False
    _STATE["beat"] = now
    try:
        if audience is None:
            import streamlit as st
            audience = st.secrets.get("AUDIENCE", "owner")
    except Exception:                                           # noqa: BLE001
        audience = audience or "owner"
    try:
        if save is None:
            import model_store as MS
            save = MS.save_setting
        from datetime import datetime, timezone
        rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rss_mb": round(used),
               "peak_mb": round(_STATE["peak"]), "limit_mb": round(limit_mb()), "clears": _STATE["clears"]}
        save(BEAT_KEY.format(audience=audience), rec)
        if now - _STATE.get("detail", 0.0) >= DETAIL_EVERY:     # its own key: the minute's beat would overwrite it
            _STATE["detail"] = now
            d = dict(detail(), at=rec["at"], rss_mb=rec["rss_mb"])
            save(DETAIL_KEY.format(audience=audience), d)
            record_history(audience, d, round(_STATE.get("win_peak") or used), save=save, get=get)
            _STATE["win_peak"] = used
        return True
    except Exception:                                           # noqa: BLE001
        return False


def note_run(page: str, before, after) -> None:
    """Dec 3 (the members' site climbed ~240 MB an hour with one visitor, and no lab run reproduced it): count, per page,
    the runs and the memory each left behind (after - before, gains only), so the flight recorder names the page that
    climbs. Never raises."""
    try:
        if before is None or after is None:
            return
        g = _STATE.setdefault("grow", {})
        n, mb = g.get(page, (0, 0.0))
        g[page] = (n + 1, mb + max(0.0, float(after) - float(before)))
    except Exception:                                           # noqa: BLE001
        pass


def after_run() -> None:
    """After every page run: clear caches if this run pushed memory over the limit (the next visitor gets a clean
    process, not the over-limit page), then the heartbeat. Never raises."""
    try:                                                        # Dec 3: every run feeds the recorder's peak
        used = rss_mb()
        if used is not None:
            _STATE["peak"] = max(_STATE["peak"], used)
            _STATE["win_peak"] = max(_STATE.get("win_peak", 0.0), used)
    except Exception:                                           # noqa: BLE001
        pass
    try:
        watchdog()
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # off the page's thread: never holds up a visitor
        if time.time() - _STATE["beat"] >= BEAT_EVERY and not _STATE.get("beating"):
            import threading
            _STATE["beating"] = True

            def _beat():
                try:
                    heartbeat()
                except Exception:                               # noqa: BLE001
                    pass
                finally:
                    _STATE["beating"] = False
            threading.Thread(target=_beat, daemon=True, name="memory-heartbeat").start()
    except Exception:                                           # noqa: BLE001
        pass


def detail() -> dict:
    """What holds the memory -- names and sizes only: open sessions, the biggest Streamlit caches, the engines' and
    the odds' own caches, and the most numerous object types. Never raises."""
    out: dict = {}
    try:
        from streamlit.runtime import Runtime
        rt = Runtime.instance()
        try:
            sm = rt._session_mgr
            out["sessions"] = len(sm.list_sessions()) if hasattr(sm, "list_sessions") else None
            out["active_sessions"] = len(sm.list_active_sessions()) if hasattr(sm, "list_active_sessions") else None
        except Exception:                                       # noqa: BLE001
            pass
        try:
            stats = rt.stats_mgr.get_stats()
            stats = [x for v in stats.values() for x in v] if isinstance(stats, dict) else list(stats)
            by: dict = {}
            for st_ in stats:
                k = f"{getattr(st_, 'category_name', '')}:{getattr(st_, 'cache_name', '')}"
                by[k] = by.get(k, 0) + int(getattr(st_, "byte_length", 0) or 0)
            out["cache_mb_total"] = round(sum(by.values()) / 1e6, 1)
            out["caches_top"] = [[k[-60:], round(v / 1e6, 1)] for k, v in sorted(by.items(), key=lambda kv: -kv[1])[:12]]
        except Exception as e:                                  # noqa: BLE001
            out["cache_err"] = type(e).__name__
    except Exception as e:                                      # noqa: BLE001
        out["runtime_err"] = type(e).__name__
    try:
        import sys
        mods = {}
        for name, attr in (("best_bets_data", "_ODDS"), ("nba_engine", "_response_cache"),
                           ("ncaamb_engine", "_response_cache"), ("nhl_engine", "_response_cache"),
                           ("analyst_ledger", "_CALLS_MEMO"), ("model_store", "_SETTING_MEMO")):
            m = sys.modules.get(name)
            c = getattr(m, attr, None) if m else None
            if isinstance(c, dict):
                mods[f"{name}.{attr}"] = len(c)
        out["module_caches"] = mods
        out["module_tables"] = module_tables()
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # (no object census: walking a 2 GB heap took
        out["threads"] = __import__("threading").active_count()  # seconds inside a visitor's page)
        out["gc_counts"] = list(gc.get_count())
    except Exception:                                           # noqa: BLE001
        pass
    return out
