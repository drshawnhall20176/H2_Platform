"""Read-only study (Dec 2, owner: "find what separates us"): is there an edge against a SHARPER anchor than the
retail average? Per-book prop prices (line_snapshots) vs (a) the exchanges' no-vig (Novig / ProphetX) and (b) the
consensus of the OTHER books, graded against the box-score actuals the review saved. Model data only; counts only."""
import collections, os, sys
from datetime import datetime, timedelta
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
import pytz
import model_store as MS, line_history as LH, props_engine as PE, player_props as PP
TODAY = datetime.now(pytz.timezone("US/Eastern")).date()
SINCE = "2026-11-21"
EXCH = {"novig", "prophetx"}
PICKEM = {"prizepicks", "underdog", "pick6", "parlayplay", "dabble_us_dfs"}
KEY2MK = {v: k for k, v in PP.ODDS_MARKETS.items()}


def imp(a):
    try:
        a = float(a)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def actuals(sp):
    out = {}
    dates = [d for d in MS.snapshot_dates(sp) if SINCE <= d < TODAY.isoformat()]
    saved = MS.get_settings([f"pg_graded:v1:{sp}:{d}" for d in dates]) or {}
    for k, rows in saved.items():
        if not isinstance(rows, list):
            continue
        d = k.rsplit(":", 1)[-1]
        for r in rows:
            if r.get("actual") is not None:
                out[(d, PE.norm_name(r.get("player") or ""), r.get("market"))] = float(r["actual"])
    return out


for sp in ("NBA", "NHL"):
    act = actuals(sp)
    print(f"\n===== {sp}: {len(act)} graded actuals =====", flush=True)
    idx = LH.sport_index(sp, since=SINCE)
    books = collections.Counter()
    bets = {"exch_first": [], "exch_last": [], "cons_first": [], "cons_last": []}
    for (player, mkey), rows in idx.items():
        mk = KEY2MK.get(mkey, mkey)
        by_game = collections.defaultdict(list)
        for r in rows:
            by_game[(r.get("commence_time") or "")[:10]].append(r)
        for _, rs in by_game.items():
            ct = rs[0].get("commence_time")
            if not ct:
                continue
            try:
                k = datetime.fromisoformat(str(ct).replace("Z", "+00:00"))
            except ValueError:
                continue
            day = k.astimezone(pytz.timezone("US/Eastern")).date().isoformat()
            a = act.get((day, PE.norm_name(player), mk))
            if a is None:
                continue
            pre = [r for r in rs if str(r.get("captured_at")) < str(ct)]
            for r in pre:
                books[r["book"]] += 1
            # state per capture time: latest price per (book, side, line) up to that time
            times = sorted({str(r["captured_at"])[:16] for r in pre})
            for tag, pick_t in (("first", times[:1]), ("last", times[-1:])):
                for t in pick_t:
                    cur = {}
                    for r in sorted(pre, key=lambda r: str(r["captured_at"])):
                        if str(r["captured_at"])[:16] <= t:
                            cur[(r["book"], r["side"], r.get("line"))] = r.get("price")
                    lines = {ln for (_, _, ln) in cur if ln is not None}
                    for ln in lines:
                        ex = [b for b in EXCH if (b, "over", ln) in cur and (b, "under", ln) in cur]
                        fair = None
                        if ex:
                            ps = []
                            for b in ex:
                                o, u = imp(cur[(b, "over", ln)]), imp(cur[(b, "under", ln)])
                                if o and u:
                                    ps.append(o / (o + u))
                            fair = sum(ps) / len(ps) if ps else None
                        retail = [b for b in {bb for (bb, _, l2) in cur if l2 == ln} if b not in EXCH | PICKEM]
                        for b in retail:
                            for side in ("over", "under"):
                                p = cur.get((b, side, ln))
                                ip = imp(p)
                                if ip is None:
                                    continue
                                won = (a > ln) if side == "over" else (a < ln)
                                if a == ln:
                                    continue
                                if fair is not None:
                                    f = fair if side == "over" else 1 - fair
                                    if f - ip >= 0.02:
                                        bets[f"exch_{tag}"].append((won, dec(p), f - ip))
                                others = [bb for bb in retail if bb != b and (bb, "over", ln) in cur and (bb, "under", ln) in cur]
                                if len(others) >= 3:
                                    ps = []
                                    for bb in others:
                                        o, u = imp(cur[(bb, "over", ln)]), imp(cur[(bb, "under", ln)])
                                        if o and u:
                                            ps.append(o / (o + u))
                                    c = sum(ps) / len(ps)
                                    c = c if side == "over" else 1 - c
                                    if c - ip >= 0.03:
                                        bets[f"cons_{tag}"].append((won, dec(p), c - ip))
    print(" books seen:", dict(books.most_common(14)))
    for k, xs in bets.items():
        if not xs:
            print(f"  {k}: none"); continue
        for lo, hi in ((0.02, 0.04), (0.04, 0.07), (0.07, 1)):
            b = [x for x in xs if lo <= x[2] < hi]
            if len(b) < 20: continue
            w = sum(x[0] for x in b)
            roi = sum((x[1] - 1) if x[0] else -1 for x in b) / len(b)
            print(f"  {k:10s} edge {lo:.0%}-{hi:.0%}: n {len(b):5d}  won {w / len(b):.1%}  ROI {roi:+.1%}")
