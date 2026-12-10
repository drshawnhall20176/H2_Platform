"""research/mem_grew.py -- Dec 10: which pages the members' site was running when its memory grew (flight recorder's
'grew' field), last 30 hours, plus the current heartbeat. Memory numbers and page names only."""
import json, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
print("BEAT", json.dumps(MS.get_setting("memory:public", None)))
hist = MS.get_setting("memory_history:public", None) or []
print("SAMPLE", json.dumps(hist[-1])[:600])
tot = defaultdict(lambda: [0, 0.0])
prev = None
for p in hist[-360:]:
    for g in p.get("grew") or []:
        tot[g[0]][0] += g[1] if len(g) > 1 else 1
        tot[g[0]][1] += g[2] if len(g) > 2 else 0
    if prev and p.get("pid") == prev.get("pid") and p["rss"] - prev["rss"] > 60:
        print(f"JUMP {p['at'][5:16]} {prev['rss']}->{p['rss']} grew={p.get('grew')}")
    prev = p
for k, (n, mb) in sorted(tot.items(), key=lambda x: -x[1][1])[:15]:
    print(f"GREW {k:<22} runs={n:>4} mb={mb:.0f}")
