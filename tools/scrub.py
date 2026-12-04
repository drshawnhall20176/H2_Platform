"""Dec 3 game night: the members' memory flight recorder (sizes and counts only)."""
import json
import model_store as MS
h = MS.get_setting("memory_history:public", None) or []
print("points", len(h))
for p in h[-40:]:
    print(p.get("at"), "rss", p.get("rss"), "peak", p.get("peak"), "sess", p.get("sess"), "act", p.get("active"),
          "thr", p.get("thr"), "cache", p.get("cache"), "pid", p.get("pid"), "tables", json.dumps(p.get("tables"))[:300])
print("now", json.dumps(MS.get_setting("memory:public", None), default=str)[:300])
