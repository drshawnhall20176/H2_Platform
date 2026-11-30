"""Read-only (Nov 30): a handicapper's checks across tonight's stored boards -- players listed out or questionable
still on the boards, pick'em-only picks below break-even, Over and Under both playable for one player/market, and
tip times that differ between props and game lines. Names of players are public sports data; no bets, no keys."""
import collections
import os
import sys
from datetime import datetime

import pytz

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import injury_check as IC
import props_money as PMS
import todays_best as TB

day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
for sp in ("NBA", "NCAAMB", "NHL", "NFL"):
    allp = TB.load_all_props(sp, day)
    reads = TB.load_reads(sp, day)
    rep = IC.report(sp) or {}
    print(f"== {sp}: playable {len(allp)} · reads {len(reads)} · injury report {len(rep)} names", flush=True)
    outs = [r for r in allp if rep.get(IC._norm(r.get("player"))) == "out"]
    qs = [r for r in allp if rep.get(IC._norm(r.get("player"))) == "questionable"]
    print(f"   playable rows on OUT players: {len(outs)}  e.g. {[r.get('pick') for r in outs[:5]]}")
    print(f"   playable rows on QUESTIONABLE players: {len(qs)}  e.g. {[r.get('pick') for r in qs[:5]]}")
    rout = [r for r in reads if rep.get(IC._norm(r.get('player') or r.get('Player'))) == "out"]
    print(f"   reads (game-card players) on OUT players: {len(rout)}")
    pko = [r for r in allp if r.get("pickem_only")]
    below = [r for r in allp if (r.get("chance") is not None and r.get("chance") < (PMS.needed(r.get("price"), bool(r.get("pickem_only")) or r.get("price") is None) or 0))]
    print(f"   pick'em-only playable: {len(pko)} · playable with earned chance below its own break-even: {len(below)}")
    for r in below[:6]:
        print(f"      {r.get('pick')} · chance {r.get('chance')} · price {r.get('price')} · pickem_only {r.get('pickem_only')} · use {r.get('use')}")
    both = collections.defaultdict(set)
    for r in allp:
        both[(r.get("player"), r.get("market"))].add(r.get("side"))
    print(f"   player/markets with BOTH Over and Under playable: {sum(1 for v in both.values() if {'Over','Under'} <= v)}")
    times = collections.defaultdict(set)
    for r in allp:
        times[r.get("game")].add(r.get("time"))
    print(f"   games whose prop rows carry more than one tip time: {sum(1 for v in times.values() if len(v) > 1)}")
try:
    w = TB.winner_rows(day, leagues=["NBA"])
    wt = {x.get("game"): x.get("time") for x in w}
    pt = {r.get("game"): r.get("time") for r in TB.load_all_props("NBA", day)}
    diff = [(g, pt[g], wt.get(g)) for g in pt if g in wt and pt[g] != wt.get(g)]
    print(f"== NBA tip time: prop rows vs game-line rows differ on {len(diff)} games, e.g. {diff[:3]}")
except Exception as e:
    print("winner_rows failed", type(e).__name__)
