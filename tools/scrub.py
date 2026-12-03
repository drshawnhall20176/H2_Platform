"""Dec 3: memory detail heartbeats (names, sizes and counts only)."""
import json
import model_store as MS
for a in ("public", "owner"):
    print(a, json.dumps(MS.get_setting("memory:" + a, None), default=str)[:400])
    print(a, "DETAIL", json.dumps(MS.get_setting("memory_detail:" + a, None), default=str)[:3000])
