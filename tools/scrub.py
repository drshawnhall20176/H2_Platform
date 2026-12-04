"""Dec 4 (after the tennis fix + reboot): the members' recorder around the live crowd test (sizes, counts, page names only)."""
import model_store as MS
h = MS.get_setting("memory_history:public", None) or []
tot = {}
for p in h:
    if str(p.get("at")) >= "2026-12-04T12:55":
        print(p.get("at"), "rss", p.get("rss"), "peak", p.get("peak"), "sess", p.get("sess"), "pid", p.get("pid"), "grew", p.get("grew"))
        for page, n, mb in p.get("grew") or []:
            a = tot.setdefault(page, [0, 0]); a[0] += n; a[1] += mb
print("=== by page")
for page, (n, mb) in sorted(tot.items(), key=lambda x: -x[1][1]):
    print(f"  {page:22s} {n:4d} runs {mb:6.0f} MB ({mb / max(n, 1):.1f}/run)")
