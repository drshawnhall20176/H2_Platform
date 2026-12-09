"""research/ncaamb_early_props.py -- Dec 9 (owner: top 3-4 player props per early NCAAMB game, for singles + a Pick6).
Today's saved reads (latest capture) for games tipping before 5 PM ET, plus each read's pick'em lines and the
exchanges/sharp books' no-vig chance. Public lines and model reads only."""
import os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
with MS._conn(None) as (con, ph):
    cur = con.cursor()
    cur.execute("SELECT game, team, opp, player, market, projection, projection_raw, line, side, chance, use_tag, price, "
                "book, ev, flags, kickoff, ts, p_model, p_market, over_price, under_price, source FROM prop_snapshots "
                "WHERE sport='NCAAMB' AND slate_date=%s", [day])
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
print(f"NCAAMB {day}: {len(rows)} saved reads")
games = defaultdict(list)
for r in rows:
    games[(str(r["kickoff"] or "")[:16], r["game"])].append(r)
for (ko, g), rs in sorted(games.items()):
    try:
        et = (datetime.fromisoformat(ko.replace("Z", "+00:00")) - timedelta(hours=5)).strftime("%H:%M")
    except Exception:  # noqa: BLE001
        et = ko
    print(f"GAME {et} ET  {g}  reads={len(rs)}")
early = {k: v for k, v in games.items() if k[0] and (datetime.fromisoformat(k[0].replace('Z', '+00:00')) - timedelta(hours=5)).hour < 17}
for (ko, g), rs in sorted(early.items()):
    print(f"\n===== {g}  tip {ko}Z")
    rs.sort(key=lambda r: (-(r["chance"] or 0)))
    for r in rs[:14]:
        print(f"  {r['player']:<24} {r['team'] or '':<6} {r['market']:<12} {r['side'] or '':<5} {r['line']!s:>5} "
              f"proj {r['projection']!s:>5} (raw {r['projection_raw']!s:>5}) chance {r['chance'] or 0:.0%} "
              f"tag {r['use_tag'] or '-':<14} price {r['price']!s:>5} {r['book'] or '':<11} ev {r['ev']!s:>6} "
              f"p_mkt_over {r['p_market']!s:>5} src {r['source'] or ''} flags {(r['flags'] or '')[:40]} ts {str(r['ts'])[11:16]}")
