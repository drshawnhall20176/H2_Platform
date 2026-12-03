"""Dec 3: memory heartbeats (sizes and counts only)."""
import json
import model_store as MS
for a in ("public", "owner"):
    v = MS.get_setting("memory:" + a, None)
    print(a, json.dumps(v, default=str)[:1500])
for k in ("memory:public:log", "memory:public:history", "cache_guard:public", "memory:events"):
    v = MS.get_setting(k, None)
    if v: print(k, json.dumps(v, default=str)[:1500])
