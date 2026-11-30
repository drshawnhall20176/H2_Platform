import os, sys, json
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE); os.chdir(HERE)
import model_store as MS
for aud in ("owner", "discord", "members", "public"):
    beat = MS.get_setting(f"memory:{aud}")
    det = MS.get_setting(f"memory_detail:{aud}")
    if beat or det:
        print("=====", aud, json.dumps(beat, default=str)[:600])
        print(json.dumps(det, default=str, indent=0)[:3500])
