"""Dec 4 game night: members' memory recorder since the tennis-fix reboot (sizes/counts only)."""
import os, sys; sys.path.insert(0, os.getcwd())
import model_store as MS
import cache_guard as CG
h = MS.get_setting(CG.HISTORY_KEY.format(audience="public") if "{" in CG.HISTORY_KEY else CG.HISTORY_KEY + ":public", None) \
    or MS.get_setting("memory_history:public", None) or []
pts = h.get("points", h) if isinstance(h, dict) else h
pts = [p for p in pts if str(p.get("at", ""))[:16] >= "2026-12-04T13:00"]
print("POINTS", len(pts))
tot = {}
for i, p in enumerate(pts):
    if i % 3 == 0 or p.get("rss_mb", 0) >= 1700:
        print("PT", str(p.get("at"))[:16], "rss", p.get("rss_mb"), "peak", p.get("peak_mb"), "sess", p.get("sessions"), "pid", p.get("pid"))
    for g in p.get("grew") or []:
        try:
            pg, runs, mb = g
        except Exception:
            continue
        t = tot.setdefault(pg, [0, 0.0]); t[0] += runs; t[1] += mb
for pg, (runs, mb) in sorted(tot.items(), key=lambda x: -x[1][1])[:12]:
    print("GREW", pg, "runs", runs, "MB", round(mb, 1), "per run", round(mb / runs, 2) if runs else None)
m = MS.get_setting("memory:public", None) or {}
print("NOW", {k: m.get(k) for k in ("at", "rss_mb", "peak_mb", "clears", "sessions")})
