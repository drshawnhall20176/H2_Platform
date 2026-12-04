"""Dec 4: the members' memory flight recorder since 9 PM ET (sizes and counts only)."""
import model_store as MS
h = MS.get_setting("memory_history:public", None) or []
for p in h:
    if str(p.get("at")) >= "2026-12-04T01:50":
        print(p.get("at"), "rss", p.get("rss"), "peak", p.get("peak"), "sess", p.get("sess"), "pid", p.get("pid"))
