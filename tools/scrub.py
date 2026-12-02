"""Memory heartbeat history (Dec 2) + h2 line win check. Sizes/counts only."""
import json
import model_store as MS
for aud in ("public", "owner"):
    v = MS.get_setting("memory:" + aud, None)
    print(aud, json.dumps(v, default=str)[:1500])
try:
    hist = MS.get_setting("memory:history", None)
    print("history", json.dumps(hist, default=str)[-2500:] if hist else None)
except Exception as e:  # noqa: BLE001
    print("no history", type(e).__name__)
