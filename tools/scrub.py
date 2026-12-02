"""Memory check (Dec 2, after two restarts): each site's heartbeat and what holds the memory. Sizes/counts only."""
import json
import model_store as MS
for aud in ("public", "owner"):
    for k in ("memory:", "memory_detail:"):
        v = MS.get_setting(k + aud, None)
        print(k + aud, json.dumps(v, default=str)[:2500])
