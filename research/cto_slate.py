"""research/cto_slate.py -- Dec 11: the CTO method's inputs for tonight (written method, owner-approved): every prop
that passes price discipline (best retail price no worse than the sharp books' fair price), with the four checks'
data -- role (last 5 vs last 20, minutes), matchup factor, news, line movement since first seen. Model and market
data only."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import best_bets_data as BBD  # noqa: E402
import capper_filter as CF  # noqa: E402
import ev_board as EV  # noqa: E402
import injury_check as IC  # noqa: E402
import model_store as MS  # noqa: E402
import model_view as MV  # noqa: E402
import sports  # noqa: E402
import todays_best as TB  # noqa: E402

now = datetime.now(timezone.utc)
day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
cut = now + timedelta(minutes=30)
api = os.environ.get("ODDS_API_KEY")


def avg(v, n):
    v = [x for x in (v or [])[:n] if x is not None]
    return None if not v else sum(v) / len(v)


for sk in ("NBA", "NHL", "NCAAMB"):
    offers = BBD.fetch_generic_offers(sk, day, api) or []
    live = [o for o in offers if not o.get("commence_time")
            or datetime.fromisoformat(str(o["commence_time"]).replace("Z", "+00:00")) > cut]
    names = {v: k for k, v in (sports.get(sk).market_map or {}).items()}
    rows = EV.sharp_vs_retail(live, sk, names, gap=0.0, min_retail=2)
    reads = MV.latest_reads(sk, day)
    props = {(MV.norm_name(p.get("player") or ""), p.get("market")): p
             for p in ((TB.load_props(sk, day) or {}).get("rows") or [])}
    print(f"=== {sk}: props rows saved: {len(props)}")
    snaps = {(MV.norm_name(s.get("player")), s.get("market")): s for s in MS.load_snapshots(sk, [day]) or []}
    cands = []
    for r in rows:
        if r.get("best_price") is None or r.get("sharp") is None:
            continue
        be = CF.break_even(r["best_price"])
        e = float(r["sharp"]) - be
        if e < 0:
            continue
        cands.append((e, r))
    cands.sort(key=lambda x: -x[0])
    print(f"=== {sk}: {len(rows)} sharp-priced props, {len(cands)} pass price discipline")
    for e, r in cands[:30]:
        k = (MV.norm_name(r["player"]), r["market"])
        rd, p, s = reads.get(k) or {}, props.get(k) or {}, snaps.get(k) or {}
        mch = CF._side_chance(rd, r["side"]) if rd and rd.get("line") is not None and \
            abs(float(rd["line"]) - float(r["line"])) < 1e-9 else None
        v5, v20 = avg(p.get("values"), 5), avg(p.get("values"), 20)
        m5, m20 = avg(p.get("mins"), 5), avg(p.get("mins"), 20)
        st = IC.status(sk, r["player"]) if IC.covered(sk) else "n/a"
        fl, fp = s.get("first_line"), s.get("first_over_price") if r["side"] == "Over" else s.get("first_under_price")
        print(f"C {sk} | {r['player']} {r['side']} {r['line']:g} {r['market']} {int(r['best_price']):+d} {r.get('best_book')}"
              f" | {r.get('game')} {str(r.get('kickoff'))[11:16]}Z | sharp {float(r['sharp']):.3f} be {CF.break_even(r['best_price']):.3f} edge {e:+.3f}"
              f" | model {'' if mch is None else f'{mch:.3f}'} proj {rd.get('projection')} raw {rd.get('projection_raw')}"
              f" | L5 {'' if v5 is None else f'{v5:.1f}'} L20 {'' if v20 is None else f'{v20:.1f}'}"
              f" | min5 {'' if m5 is None else f'{m5:.1f}'} min20 {'' if m20 is None else f'{m20:.1f}'}"
              f" | factor {p.get('factor')} | news {st} | first line {fl} price {fp}"
              f" | why {str(p.get('why') or '')[:120]} | warn {p.get('warnings')}")
