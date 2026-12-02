"""Dec 2: the scout's first scan -- entry points by kind and venue (counts only)."""
import collections
from datetime import datetime
import pytz
import model_store as MS, scout as SC
day = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
for sp in SC.SPORTS:
    rows = list(((MS.get_setting(SC.KEY.format(sport=sp, day=day), None) or {}).get("rows") or {}).values())
    print(sp, len(rows), dict(collections.Counter((r["kind"], r["venue"]) for r in rows).most_common(12)))
    e = [r["edge"] for r in rows if r["kind"] != "pickem_line"]
    if e:
        e.sort(); print("  edge median", e[len(e)//2], "max", e[-1])
