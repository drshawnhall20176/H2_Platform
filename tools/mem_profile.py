"""Read-only memory profile (Nov 30): open each members' page in ONE process, as the live site does, and print the
process memory after each page, then the biggest Streamlit caches by bytes. Sizes and function names only."""
import gc
import glob
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)


def rss_mb():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) / 1024
    return 0.0


def main():
    import office as OF
    from streamlit.testing.v1 import AppTest
    files = [os.path.join(HERE, "Today.py"), os.path.join(HERE, "Home.py")]
    for f in sorted(glob.glob(os.path.join(HERE, "views", "*.py"))):
        lead = os.path.basename(f).split("_")[0]
        if os.environ.get("AUDIENCE", "public") == "owner" or not OF.is_office_page(lead):
            files.append(f)
    only = os.environ.get("PAGES")
    if only:
        files = [f for f in files if any(k in os.path.basename(f) for k in only.split(","))]
    print(f"start {rss_mb():.0f} MB, {len(files)} pages", flush=True)
    last = rss_mb()
    trace = os.environ.get("TRACE") == "1"
    if trace:
        import tracemalloc
        tracemalloc.start(int(os.environ.get('FRAMES', '1')))
    for f in files:
        snap0 = tracemalloc.take_snapshot() if trace else None
        t = time.time()
        try:
            at = AppTest.from_file(f, default_timeout=240)
            at.secrets["AUDIENCE"] = os.environ.get("AUDIENCE", "public")
            at.session_state["sport"] = "NBA"
            at.run()
            ok = "exc" if at.exception else "ok"
        except Exception as e:                                  # noqa: BLE001
            ok = "runner:" + type(e).__name__
        del at
        gc.collect()
        now = rss_mb()
        print(f"{os.path.basename(f):40s} {time.time() - t:6.1f}s  +{now - last:7.1f} MB  = {now:7.0f} MB  {ok}", flush=True)
        last = now
        if trace:
            snap1 = tracemalloc.take_snapshot()
            mode = "traceback" if int(os.environ.get("FRAMES", "1")) > 1 else "lineno"
            if now - (last_before if 'last_before' in dir() else 0) < 0:
                pass
            for st_ in snap1.compare_to(snap0, mode)[:(3 if mode == "traceback" else 6)]:
                if abs(st_.size_diff) < 15e6:
                    continue
                if mode == "lineno":
                    fr = st_.traceback[0]
                    print(f"      {st_.size_diff / 1e6:8.1f} MB  {os.path.relpath(fr.filename, HERE)[:60]}:{fr.lineno}", flush=True)
                    continue
                print(f"      {st_.size_diff / 1e6:8.1f} MB  traceback:", flush=True)
                for fr in st_.traceback:
                    fn = os.path.relpath(fr.filename, HERE)
                    if not fn.startswith("..") and "frozen" not in fn:
                        print(f"            {fn}:{fr.lineno}", flush=True)
    try:
        from streamlit.runtime.caching import cache_data_api, cache_resource_api
        def _flat(x):
            x = x.values() if isinstance(x, dict) else x
            out = []
            for s in x:
                out.extend(_flat(s) if isinstance(s, (list, tuple, dict)) else [s])
            return out
        stats = [s for s in _flat(cache_data_api._data_caches.get_stats()) + _flat(cache_resource_api._resource_caches.get_stats())
                 if hasattr(s, "cache_name")]
        tot = {}
        for s in stats:
            tot[s.cache_name] = tot.get(s.cache_name, [0, 0])
            tot[s.cache_name][0] += s.byte_length
            tot[s.cache_name][1] += 1
        print(f"caches: {len(tot)} functions, {sum(v[0] for v in tot.values()) / 1e6:.0f} MB measured")
        for name, (b, n) in sorted(tot.items(), key=lambda kv: -kv[1][0])[:30]:
            print(f"  {b / 1e6:8.1f} MB  {n:4d} entries  {name}")
    except Exception as e:                                      # noqa: BLE001
        print("cache stats failed:", type(e).__name__, str(e)[:120])
    print(f"end {rss_mb():.0f} MB")


if __name__ == "__main__":
    main()
