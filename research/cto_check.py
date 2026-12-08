"""research/cto_check.py -- CTO method step 2/4: the platform's own read on tonight's candidates (model data only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_view as MV  # noqa: E402

want = {"NHL": [("fraser minten", "Shots on Goal"), ("michael misa", "Shots on Goal"), ("collin graf", "Shots on Goal"),
                ("ridly greig", "Shots on Goal"), ("troy terry", "Shots on Goal")],
        "NBA": [("kris murray", "Points"), ("dyson daniels", "PA"), ("aaron wiggins", "PR")]}
for sp, xs in want.items():
    rd = MV.latest_reads(sp, "2026-12-08")
    for p, m in xs:
        r = rd.get((p, m))
        print("CHK", sp, p, m, None if not r else {k: r.get(k) for k in ("line", "projection", "side", "chance", "use_tag", "ts")})
