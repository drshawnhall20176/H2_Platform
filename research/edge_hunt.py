"""research/edge_hunt.py (Dec 6, owner): is there ANY slice of the platform's graded picks that beats the price in the
older half of its history AND in the newer half? Read-only. Prints aggregates only (model picks; no Bet Log)."""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MIN_HALF = 40


def dec(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 1 + (a / 100 if a > 0 else 100 / -a)


def be(a):
    d = dec(a)
    return 1 / d if d else None


def band_price(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return "no price"
    for lo, hi, lab in ((-10000, -200, "<=-200"), (-200, -130, "-199..-131"), (-130, -110, "-130..-111"),
                        (-110, 101, "-110..+100"), (101, 201, "+101..+200"), (201, 100000, ">+200")):
        if lo < a <= hi or (lab == "<=-200" and a <= -200):
            return lab
    return "?"


def band_edge(x):
    if x is None:
        return "no chance"
    for hi, lab in ((0, "<0"), (0.03, "0-3"), (0.06, "3-6"), (0.10, "6-10"), (9, "10+")):
        if x < hi:
            return lab
    return "10+"


def hours_before(r):
    try:
        k = datetime.fromisoformat(str(r.get("kickoff")).replace("Z", "+00:00"))
        f = datetime.fromisoformat(str(r.get("first_seen")).replace("Z", "+00:00"))
        h = (k - f).total_seconds() / 3600
    except Exception:                                           # noqa: BLE001
        return "?"
    return "<2h" if h < 2 else "2-6h" if h < 6 else "6-24h" if h < 24 else "24h+"


def ledger_rows():
    import model_store as MS
    with MS._conn(None, read=True) as (con, ph):
        cur = con.cursor()
        cur.execute(f"SELECT key, value FROM app_settings WHERE key LIKE {ph}", ["LEDGER:%"])
        got = cur.fetchall()
    out, kinds = [], defaultdict(int)
    for key, raw in got:
        _, kind, sport, day = key.split(":", 3)
        try:
            v = json.loads(raw)
        except Exception:                                       # noqa: BLE001
            continue
        for r in (v.get("rows") or {}).values():
            res = r.get("result")
            if res not in ("win", "loss"):
                continue
            kinds[kind] += 1
            price = r.get("price")
            d = dec(price)
            if d is None:
                continue
            ch = r.get("earned") if r.get("earned") is not None else r.get("chance")
            try:
                edge = float(ch) - be(price) if ch is not None else None
            except (TypeError, ValueError):
                edge = None
            out.append({"src": kind, "day": day, "sport": r.get("sport") or sport, "market": r.get("market") or
                        r.get("money_market") or "?", "side": r.get("side") or r.get("money_side") or "?",
                        "price": price, "win": res == "win", "u": (d - 1) if res == "win" else -1.0,
                        "be": be(price), "pb": band_price(price), "eb": band_edge(edge),
                        "clv": r.get("clv_mark") or "none", "book": r.get("book") or r.get("app") or "?",
                        "hrs": hours_before(r), "money": bool(r.get("money")), "lock": bool(r.get("lock")),
                        "use": str(r.get("use") or "")[:14], "dk": (day, r.get("sport") or sport,
                        r.get("pid") or str(r.get("player") or r.get("game") or "").lower(),
                        r.get("market") or r.get("money_market"), r.get("side") or r.get("money_side"))})
    print("LEDGER kinds graded:", dict(kinds))
    return out


def ev_rows():
    import ev_board as EV
    out = []
    for r in EV.load("2026-11-01"):
        if r.get("result") not in ("win", "loss") or int(r.get("v") or 1) < EV.VER:
            continue
        d = dec(r.get("price"))
        if d is None:
            continue
        edge = r.get("ev")
        out.append({"src": "ev_board", "day": str(r.get("day"))[:10], "sport": r.get("sport"), "market": r.get("market"),
                    "side": r.get("side"), "price": r.get("price"), "win": r["result"] == "win",
                    "u": (d - 1) if r["result"] == "win" else -1.0, "be": 1 / d, "pb": band_price(r.get("price")),
                    "eb": band_edge(edge), "clv": "none", "book": r.get("book") or "?", "hrs": "?", "money": False,
                    "lock": False, "use": "", "dk": None,
                    "agree": "model agrees" if (r.get("model") or 0) and (r.get("model") or 0) >= 1 / d else
                    "model disagrees" if r.get("model") else "no model"})
    return out


def game_rows():
    import model_store as MS
    import pick_records as PR
    out = []
    for lg in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB", "WNBA", "MLB", "INTL", "SOCCER", "TENNIS"):
        try:
            recs = MS.load_game_picks(lg) or []
        except Exception:                                       # noqa: BLE001
            continue
        for r in recs:
            try:
                g = PR.grade_lean(r)
                gp = PR.gaps(r, lg)
            except Exception:                                   # noqa: BLE001
                continue
            day = str(r.get("kickoff") or "")[:10]
            mm, hs = PR._num(r.get("model_margin")), PR._num(r.get("home_spread"))
            if hs is None and PR._num(r.get("line")) is not None:
                hs = -PR._num(r.get("line"))
            for mk in ("Spread", "Total"):
                res = g.get(mk)
                if res not in ("win", "loss"):
                    continue
                if mk == "Spread":
                    side = "home" if mm is not None and hs is not None and mm + hs > 0 else "away"
                    fav = None if hs is None else ("fav" if (hs < 0) == (side == "home") else "dog")
                    cl = PR._num(r.get("close_line"))
                    clv = "none"
                    if cl is not None and hs is not None:                 # close_line = home margin expected?
                        mv = (-cl) - hs                                    # home spread at close minus at pick
                        clv = "same" if mv == 0 else ("beat" if (mv < 0) == (side == "home") else "lost")
                else:
                    mt, lt = PR._num(r.get("model_total")), PR._num(r.get("line_total") or r.get("close_total"))
                    side = "Over" if mt is not None and lt is not None and mt > lt else "Under"
                    fav, clv = None, "none"
                price = -110
                if lg in ("NHL", "MLB", "SOCCER") and mk == "Spread":
                    price = None                                    # puck/run line prices unknown: hit rate only
                b = PR.band(gp.get(mk))
                out.append({"src": "game_leans", "day": day, "sport": lg, "market": mk, "side": side,
                            "fav": fav or "-", "price": price, "win": res == "win",
                            "u": ((1 + 100 / 110) - 1 if res == "win" else -1.0) if price else None,
                            "be": 110 / 210 if price else None, "pb": "-110" if price else "no price",
                            "eb": ["small gap", "mid gap", "big gap"][b] if b is not None else "?",
                            "clv": clv, "book": "-", "hrs": "?", "money": False, "lock": False, "use": "", "dk": None})
    return out


def stat(rs):
    n = len(rs)
    w = sum(r["win"] for r in rs)
    priced = [r for r in rs if r.get("u") is not None]
    u = sum(r["u"] for r in priced)
    need = sum(r["be"] for r in priced) / len(priced) if priced else None
    return {"n": n, "w": w, "hit": w / n if n else None, "u": u, "roi": u / len(priced) if priced else None,
            "need": need}


def report(name, rows, dims, min_total=2 * MIN_HALF, top=40):
    days = sorted({r["day"] for r in rows if r["day"]})
    if not days:
        return
    mid = days[len(days) // 2]
    print(f"\n===== {name}: {len(rows)} graded, {days[0]}..{days[-1]}, split at {mid}")
    allst = stat(rows)
    print(f"ALL  n={allst['n']} hit={allst['hit']:.3f} need={allst['need'] or 0:.3f} units={allst['u']:+.1f} "
          f"roi={(allst['roi'] or 0):+.3f}")
    res = []
    for dim in dims:
        groups = defaultdict(list)
        for r in rows:
            groups[tuple(r.get(d) for d in dim)].append(r)
        for k, rs in groups.items():
            if len(rs) < min_total:
                continue
            old = [r for r in rs if r["day"] < mid]
            new = [r for r in rs if r["day"] >= mid]
            so, sn, sa = stat(old), stat(new), stat(rs)
            if sa["roi"] is None:
                metric_o = (so["hit"] or 0) - 0.5 if so["n"] else -1
                metric_n = (sn["hit"] or 0) - 0.5 if sn["n"] else -1
            else:
                metric_o = so["roi"] if so["roi"] is not None else -1
                metric_n = sn["roi"] if sn["roi"] is not None else -1
            ok = so["n"] >= MIN_HALF and sn["n"] >= MIN_HALF and metric_o > 0 and metric_n > 0
            res.append((min(metric_o, metric_n), ok, "/".join(dim), "|".join(str(x) for x in k), so, sn, sa))
    res.sort(key=lambda x: -x[0])
    fmt = lambda s: (f"n{s['n']:>4} hit{(s['hit'] or 0):.2f} need{(s['need'] or 0):.2f} roi{(s['roi'] or 0):+.3f}"
                     if s["n"] else "n   0")
    print("PASS = both halves >= %d and above break-even" % MIN_HALF)
    for m, ok, dim, key, so, sn, sa in res[:top]:
        print(f"{'PASS' if ok else '    '} {dim:22} {key[:48]:48} OLD[{fmt(so)}] NEW[{fmt(sn)}] ALL u{sa['u']:+.1f}")
    print("-- worst slices (big, clearly losing)")
    for m, ok, dim, key, so, sn, sa in sorted(res, key=lambda x: (x[6]["roi"] if x[6]["roi"] is not None else 0))[:12]:
        if sa["n"] >= 100:
            print(f"     {dim:22} {key[:48]:48} ALL[{fmt(sa)}] u{sa['u']:+.1f}")


def main() -> int:
    led = ledger_rows()
    report("EVERY LEDGER (by source)", led, [("src",), ("src", "sport"), ("src", "side"), ("src", "pb")], min_total=40)
    seen, uni = set(), []
    for r in sorted(led, key=lambda r: r["src"] != "official"):
        if r["dk"] in seen:
            continue
        seen.add(r["dk"])
        uni.append(r)
    dims = [("sport",), ("market",), ("side",), ("pb",), ("eb",), ("clv",), ("book",), ("hrs",), ("money",),
            ("lock",), ("sport", "side"), ("sport", "market"), ("market", "side"), ("sport", "pb"), ("side", "pb"),
            ("sport", "market", "side"), ("market", "side", "pb"), ("sport", "eb"), ("clv", "side"),
            ("sport", "clv"), ("book", "side"), ("pb", "eb")]
    report("PLAYER-PROP + LEDGER PICKS (deduplicated)", uni, dims)
    try:
        ev = ev_rows()
        report("BEST PRICES BOARD", ev, [("sport",), ("market",), ("side",), ("pb",), ("eb",), ("book",), ("agree",),
                                        ("sport", "side"), ("agree", "side"), ("agree", "pb"), ("book", "pb")])
    except Exception as e:                                      # noqa: BLE001
        print("EV failed", type(e).__name__)
    try:
        gl = game_rows()
        report("GAME-LINE LEANS (all graded games, -110 assumed; NHL/MLB/soccer spreads hit-rate only)", gl,
               [("sport", "market"), ("sport", "market", "eb"), ("sport", "market", "side"), ("market", "eb"),
                ("sport", "market", "fav"), ("sport", "market", "clv"), ("market", "clv"), ("market", "side", "eb")],
               top=50)
    except Exception as e:                                      # noqa: BLE001
        print("GAMES failed", type(e).__name__, e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
