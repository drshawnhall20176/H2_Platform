"""research/mem_peek.py -- Dec 10: members' site over its memory limit. Heartbeat, what holds the memory, and the 48h
flight recorder (hourly samples) for both sites. Memory numbers only."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
for aud in ("public", "owner", "discord", "members"):
    beat = MS.get_setting(f"memory:{aud}", None)
    if beat is None:
        continue
    print(f"BEAT {aud}: {json.dumps(beat)[:400]}")
    det = MS.get_setting(f"memory_detail:{aud}", None)
    print(f"DETAIL {aud}: {json.dumps(det)[:900]}")
    hist = MS.get_setting(f"memory_history:{aud}", None) or []
    print(f"HIST {aud}: {len(hist)} points")
    for p in hist[::12]:
        print(f"   H {aud} {json.dumps(p)[:200]}")
