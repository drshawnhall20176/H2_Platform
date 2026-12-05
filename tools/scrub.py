"""Dec 5: can official picks be matched to saved book prices for the same line before kickoff? (model data)"""
import os, sys; sys.path.insert(0, os.getcwd())
import official as OF
import line_history as LH
import props_engine as PE
rows = [r for r in OF.rows_between(OF.BASELINE_DAY, "2026-12-04") if r.get("result") in ("win", "loss")]
print("ROWS", len(rows), "apps", sorted({r.get("app") or r.get("book") for r in rows}))
print("SAMPLE", [(r.get("sport"), r.get("market"), r.get("side"), r.get("line"), r.get("price")) for r in rows[:3]])
idx_cache = {}
dbg = []; bk = []; hit = 0; own = best = 0.0; miss = []; gains = []
def units(res, a):
    a = float(a); d = 1 + (a / 100 if a > 0 else 100 / -a)
    return d - 1 if res == "win" else -1.0
mk = {}
import re
_W = {"pts": "points", "reb": "rebounds", "ast": "assists", "yards": "yds", "receiving": "reception", "rush": "rush",
      "rushing": "rush", "passing": "pass", "blk": "blocks", "stl": "steals", "sog": "shots on goal", "3pm": "threes"}
def canon(m):
    w = re.split(r"[^a-z0-9]+", str(m or "").lower().replace("player_", ""))
    return " ".join(_W.get(x, x) for x in w if x and x != "alternate")

for r in rows:
    k = (r["sport"], r["_day"])
    if k not in idx_cache:
        idx = LH.sport_index(r["sport"], since=r["_day"])
        d = {}
        for (p, m), v in idx.items():
            d.setdefault((PE.norm_name(p), canon(m)), []).extend(v)
        idx_cache[k] = d
        if not mk:
            mk = sorted({m for (_, m) in list(idx.keys())[:400]})[:15]
    ko = str(OF.kickoff(r["_day"], r) or "")
    snaps = idx_cache[k].get((PE.norm_name(r.get("player")), canon(r.get("market")))) or []
    if not snaps:
        miss.append((r["sport"], r.get("market"), canon(r.get("market"))))
    kt = OF.kickoff(r["_day"], r)
    def before(c):
        from datetime import datetime, timezone
        try:
            t = datetime.fromisoformat(str(c).replace("Z", "+00:00"))
            t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
            return kt is None or t < kt
        except ValueError:
            return False
    cands = [s["price"] for s in snaps if str(s.get("side")).lower() == str(r.get("side")).lower() and s.get("line") is not None
             and abs(float(s["line"]) - float(r["line"])) < 1e-9 and s.get("price") is not None
             and before(s.get("captured_at"))]
    if snaps and len(dbg) < 6:
        dbg.append((r.get("market"), r.get("side"), r.get("line"), ko[:16], sorted({(x.get("side"), x.get("line")) for x in snaps})[:8],
                    min(str(x.get("captured_at")) for x in snaps)[:16], max(str(x.get("captured_at")) for x in snaps)[:16]))
    p0 = r.get("price") if r.get("price") is not None else OF.leg_price(r.get("app")) or -122
    own += units(r["result"], p0)
    if cands:
        hit += 1
        bp = max(float(p0), max(float(c) for c in cands))
        gains.append(bp - float(p0))
        bk.append(next((x.get("book") for x in snaps if float(x.get("price") or -9999) == bp), None))
    else:
        bp = float(p0)
    best += units(r["result"], bp)
print("SNAP MARKETS", mk)
import collections
print("BOOKS", collections.Counter(b for b in bk).most_common(6))
print("MISS sample", sorted(set(miss))[:12])
print("PRICE GAIN avg cents", round(sum(gains) / len(gains), 1) if gains else None, "better on", sum(g > 0 for g in gains))
print("MATCHED", hit, "of", len(rows), "| units own", round(own, 2), "best", round(best, 2))
