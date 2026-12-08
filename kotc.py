"""
kotc.py — DraftKings "King of the Court" view for the Hot Hand Engine (Nov 10).

King of the Court pays the player with the night's most points + rebounds + assists. So the question isn't "who's hot"
but "who is most likely to post the TOP PRA on the slate" -- which needs a ceiling and a chance, not just an average.

For each rotation player on tonight's NBA slate:
  Proj PRA     matchup-adjusted form (the Hot Hand board's Matchup Score for Points + Rebounds + Assists)
  Minutes      his recent average
  Blowout      his game's chance of a 20+ point blowout, from the platform's game-script model (free, no odds credits)
  Min at risk  starters lose about 3 minutes in a blowout (measured, script study, ~10k player-games); his game's
               blowout chance above tonight's average game, times that loss
  Adj PRA      Proj PRA scaled by the minutes he's expected to keep
  Ceiling      his 90th-percentile PRA over his recent games (how high he goes on a good night)
  King chance  share of 20,000 simulated nights where he posts the slate's top PRA; injured-out players dropped

Nov 18 (the Sensabaugh / Grimes night: two players the model had at ~15 PRA tied for the crown at 56 while Luka sat at
76%). The simulation now (research/kotc_backtest.py + kotc_sweep.py, every NBA night with saved reads):
  * runs the WHOLE field, not the top 40 -- the crown came from outside the top 5 on 9 of 18 nights
  * draws each player's night from how players at his projection level actually finished against the model's
    projection (RATIO_Q: 1,700+ graded player-nights) instead of a normal curve: a 15-PRA bench scorer goes 2-3x his
    projection about 1 night in 20, a 45-PRA star rarely beats 1.5x. Spread scaled by RATIO_SHRINK (fitted: 0.8)
  Result on those nights: the old way gave the top 5 an average 91% and they won 9 of 18; the new way says ~68% and
  they won 10 of 18. Log score on the actual winner 3.38 -> 3.03; the old way gave the eventual winner 0% on 3 nights.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

PRA_MARKETS = ("Points", "Rebounds", "Assists")
STARTER_BLOWOUT_MIN_LOSS = 2.8      # script study: starters -2.99 (winning blowout) / -2.59 (losing one)
SIMS = 20000
# actual PRA / model PRA projection, 5% quantiles (0, 5, ..., 100%), by projection band -- research/kotc_sweep.py, Nov 18
RATIO_BANDS = (15.0, 25.0, 35.0)          # < 15, 15-25, 25-35, 35+
RATIO_Q = (
    (0.0, 0.312, 0.407, 0.536, 0.618, 0.696, 0.75, 0.836, 0.918, 0.985, 1.03, 1.13, 1.197, 1.283, 1.339, 1.432, 1.539,
     1.669, 1.919, 2.172, 3.965),
    (0.047, 0.393, 0.528, 0.596, 0.653, 0.717, 0.772, 0.828, 0.864, 0.915, 0.965, 1.026, 1.087, 1.148, 1.213, 1.271,
     1.369, 1.473, 1.58, 1.765, 3.385),
    (0.2, 0.4, 0.56, 0.627, 0.713, 0.794, 0.828, 0.876, 0.911, 0.948, 0.999, 1.026, 1.063, 1.111, 1.146, 1.202, 1.262,
     1.334, 1.393, 1.5, 2.275),
    (0.08, 0.596, 0.648, 0.694, 0.735, 0.776, 0.812, 0.828, 0.859, 0.909, 0.945, 0.962, 0.979, 0.994, 1.028, 1.076,
     1.115, 1.153, 1.198, 1.339, 1.799),
)
RATIO_SHRINK = 0.8
FIELD_TOP = 5                             # "the field" = everyone outside the top 5 by King chance
# Dec 8 (owner: "users will complain as they compare our model projections against others"): on the night's two
# biggest names the model's PRA sat 9 points off the sportsbook line (Wembanyama 54.5 vs 45.5, Tatum 33.6 vs 41.5).
# Where the model and the line disagree by more than ANCHOR_GAP, the simulation runs on the line and the row says so.
ANCHOR_GAP = 3.0


def market_pra(reads: Dict) -> Dict[str, Dict]:
    """{normalized player: {"line", "book"}} -- the posted PRA line from the day's saved board reads."""
    out = {}
    for (p, mk), r in (reads or {}).items():
        if mk == "PRA" and r.get("line") is not None:
            out[p] = {"line": float(r["line"]), "book": r.get("book")}
    return out


def anchor(proj: float, line: Optional[float], gap: float = ANCHOR_GAP):
    """(projection to simulate, whether it was pulled to the line)."""
    if line is None or proj is None or abs(float(proj) - float(line)) <= gap:
        return proj, False
    return float(line), True


def _pct(xs: Sequence[float], q: float) -> Optional[float]:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def blowout_by_team(blow_rows: Sequence[Dict]) -> Dict[str, Dict]:
    """{team name: {"chance", "fav", "line", "time", "game"}} from todays_best.blowout_rows (NBA)."""
    out = {}
    for r in blow_rows or []:
        chance = float(r.get("fav_big") or 0) + float(r.get("dog_big") or 0)
        for side in str(r.get("game") or "").split(" @ "):
            out[side.strip()] = {"chance": chance, "fav": r.get("team") if r.get("who") == "favorite" else None,
                                 "line": r.get("line"), "time": r.get("time"), "game": r.get("game"),
                                 "who_big": r.get("team")}
    return out


def model_pra(reads: Dict) -> Dict[str, float]:
    """Nov 17 (one model): {normalized player: the model's PRA projection} from the day's saved board reads -- its PRA
    read when posted, else the sum of its Points, Rebounds and Assists reads (all three needed)."""
    import model_view as MV
    out, parts = {}, {}
    for (p, mk), r in (reads or {}).items():
        if r.get("projection") is None:
            continue
        if mk == "PRA":
            out[p] = float(r["projection"])
        elif mk in PRA_MARKETS:
            parts.setdefault(p, {})[mk] = float(r["projection"])
    for p, d in parts.items():
        if p not in out and len(d) == 3:
            out[p] = sum(d.values())
    return out


def build(board: Sequence[Dict], player_info: Dict, blow: Dict[str, Dict], out_players: Optional[set] = None,
          sims: int = SIMS, seed: int = 7, model_proj: Optional[Dict[str, float]] = None,
          lines: Optional[Dict[str, Dict]] = None) -> List[Dict]:
    """board: Hot Hand rows (Player, Team, Opp, Market, Recent Avg, Matchup Score, Game); player_info:
    {(player, team): {"min": avg minutes, "pra": [recent PRA games]}}. model_proj: {normalized player: the model's
    PRA projection} -- used for Proj PRA whenever the model has one (Nov 17: one model across the site); the Hot
    Hand's form x matchup sum only fills in for players the model has no read on."""
    import model_view as MV
    model_proj = model_proj or {}
    lines = lines or {}
    out_players = out_players or set()
    agg: Dict[tuple, Dict] = {}
    for b in board:
        if b.get("Market") not in PRA_MARKETS:
            continue
        k = (b["Player"], b["Team"])
        a = agg.setdefault(k, {"Player": b["Player"], "Team": b["Team"], "Opp": b.get("Opp"), "Game": b.get("Game"),
                               "form": 0.0, "proj": 0.0, "n": 0})
        a["form"] += float(b.get("Recent Avg") or 0)
        a["proj"] += float(b.get("Matchup Score") or b.get("Recent Avg") or 0)
        a["n"] += 1
    chances = [v["chance"] for v in blow.values()]
    avg_chance = sum(chances) / len(chances) if chances else 0.0
    rows = []
    for k, a in agg.items():
        if a["n"] < 3 or k[0] in out_players:
            continue
        info = player_info.get(k) or {}
        mins = info.get("min")
        pra_log = [x for x in (info.get("pra") or []) if x is not None]
        g = blow.get(a["Team"]) or {}
        chance = g.get("chance")
        starter = (mins or 0) >= 28
        risk = 0.0
        if chance is not None and starter:
            risk = max(0.0, (chance - avg_chance)) * STARTER_BLOWOUT_MIN_LOSS
        adj = a["proj"] * (1 - risk / mins) if mins else a["proj"]
        mp = model_proj.get(MV.norm_name(a["Player"]))
        if mp is not None:
            a["proj"] = mp
        own = a["proj"]
        ln = (lines.get(MV.norm_name(a["Player"])) or {}).get("line")
        a["proj"], pulled = anchor(own, ln)
        adj = a["proj"] * (1 - risk / mins) if mins else a["proj"]
        src = "model" if mp is not None else "form × matchup"
        if pulled:
            src = f"line (model said {own:.1f})"
        rows.append({"Player": a["Player"], "Team": a["Team"], "Opp": a["Opp"], "Game": a["Game"],
                     "Form PRA": round(a["form"], 1), "Proj PRA": round(a["proj"], 1),
                     "PRA line": ln, "Source": src,
                     "Minutes": None if mins is None else round(mins, 1),
                     "Blowout chance": chance, "Min at risk": round(risk, 1) if risk else 0.0,
                     "Adj PRA": round(adj, 1), "Ceiling (90th)": None if not pra_log else round(_pct(pra_log, 0.9), 1),
                     "Best recent": None if not pra_log else max(pra_log),
                     "Spread": g.get("line"), "Blowout pick": g.get("who_big")})
    rows.sort(key=lambda r: -r["Adj PRA"])
    if rows:
        import numpy as np
        rng = np.random.default_rng(seed)
        adj = np.array([max(r["Adj PRA"], 0.0) for r in rows])
        band = np.searchsorted(np.array(RATIO_BANDS), adj, side="right")
        qs = np.array(RATIO_Q)
        grid = np.linspace(0.0, 1.0, qs.shape[1])
        wins = np.zeros(len(rows))
        chunk = 4000
        for start in range(0, sims, chunk):
            n = min(chunk, sims - start)
            u = rng.random((n, len(rows)))
            ratio = np.empty_like(u)
            for b in range(len(RATIO_Q)):
                cols = band == b
                if cols.any():
                    ratio[:, cols] = np.interp(u[:, cols], grid, qs[b])
            nights = adj * (1.0 + RATIO_SHRINK * (ratio - 1.0))
            wins += np.bincount(nights.argmax(axis=1), minlength=len(rows))
        for r, w in zip(rows, wins):
            r["King chance"] = float(w) / sims
    rows.sort(key=lambda r: (-r["King chance"], -r["Adj PRA"]))
    return rows


def field_chance(rows: Sequence[Dict], top: int = FIELD_TOP) -> Optional[float]:
    """Chance the crown goes to someone outside the top `top` by King chance (rows as build() returns them)."""
    if not rows:
        return None
    return max(0.0, 1.0 - sum(r.get("King chance") or 0.0 for r in rows[:top]))


# --------------------------------------------------------------------------- Dec 1: the Discord post and its receipt
# Owner: "strictly for the Discord ... I would like to pull the marketing thread to drive engagement." Every time the
# table is computed (Hot Hand Engine, NBA) its top SNAP_N rows are kept (at most every SNAP_EVERY_S); Options for you
# turns them into a ready-to-post message on King of the Court days; the morning job grades the night from the box
# scores so the next post carries a receipt. For the room, not a betting signal: the favorite is usually under 10%.
SNAP_KEY = "kotc:{day}"
SNAP_N = 25
SNAP_EVERY_S = 1800
SLEEPER_MIN_CHANCE = 0.015


def save_snapshot(day: str, rows: Sequence[Dict], player_info: Optional[Dict] = None, get=None, save=None,
                  now: Optional[float] = None) -> bool:
    import time as _t
    if not rows:
        return False
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    now = _t.time() if now is None else now
    cur = dict(get(SNAP_KEY.format(day=day), None) or {})
    if cur.get("graded") or (cur.get("ts") and now - float(cur["ts"]) < SNAP_EVERY_S):
        return False
    info = player_info or {}
    keep = [{"Player": r.get("Player"), "Team": r.get("Team"), "Opp": r.get("Opp"), "Game": r.get("Game"),
             "chance": round(float(r.get("King chance") or 0), 4), "adj": r.get("Adj PRA"),
             "ceiling": r.get("Ceiling (90th)"), "pid": (info.get((r.get("Player"), r.get("Team"))) or {}).get("pid")}
            for r in list(rows)[:SNAP_N]]
    return bool(save(SNAP_KEY.format(day=day), dict(cur, ts=now, rows=keep, field=field_chance(rows))))


def picks(snap: Dict) -> Dict:
    """{"top": the 3 most probable, "sleeper": outside the top FIELD_TOP, at least SLEEPER_MIN_CHANCE, the highest
    ceiling (his 90th-percentile night) -- the one who can get there on a good night}."""
    rows = list((snap or {}).get("rows") or [])
    pool = [r for r in rows[FIELD_TOP:] if (r.get("chance") or 0) >= SLEEPER_MIN_CHANCE and r.get("ceiling")]
    sleeper = max(pool, key=lambda r: (float(r["ceiling"]), r.get("chance") or 0)) if pool else None
    return {"top": rows[:3], "sleeper": sleeper}


def post_text(day_label: str, snap: Dict, last: Optional[Dict] = None) -> str:
    p = picks(snap)
    if not p["top"]:
        return ""
    lines = [f"👑 **King of the Court — H2's board for tonight** ({day_label})", "", "**Most likely to wear the crown:**"]
    for i, r in enumerate(p["top"], 1):
        lines.append(f"{i}. {r['Player']} ({r.get('Team') or ''} vs {r.get('Opp') or ''}) — {r['chance']:.0%}")
    s = p["sleeper"]
    if s:
        lines += ["", f"💤 **Sleeper:** {s['Player']} ({s.get('Team') or ''} vs {s.get('Opp') or ''}) — {s['chance']:.0%}, "
                      f"but his good nights reach {float(s['ceiling']):.0f} PRA."]
    fld = snap.get("field")
    lines += ["", f"Heads up: the field (anyone outside our top {FIELD_TOP}) "
                  + (f"has a {fld:.0%} shot tonight — " if fld is not None else "")
                  + "this crown loves a surprise. Who's your king? Drop your pick below 👇"]
    if last and last.get("winner_pra") is not None:
        rec = receipt(last)
        if rec:
            lines += ["", f"🧾 Last time: {rec}"]
    lines.append("_21+. Information only, not betting advice._")
    return "\n".join(lines)


def receipt(g: Dict) -> str:
    w = g.get("winner") or "a player outside our board"
    out = f"{w} took the crown with {g['winner_pra']:.0f} PRA"
    tops = [t for t in g.get("top") or [] if t.get("finish")]
    if tops:
        best = min(tops, key=lambda t: t["finish"])
        out += f"; our best of the top 3 was {best['Player']}, #{best['finish']} with {best['pra']:.0f}"
    s = g.get("sleeper")
    if s and s.get("finish"):
        out += f"; sleeper {s['Player']} finished #{s['finish']} ({s['pra']:.0f})"
    return out + "."


def grade(day: str, results: Optional[Dict] = None, get=None, save=None) -> Optional[Dict]:
    """Grades a kept night from the box scores ({player id: {"pts","reb","ast"}}): the winner's PRA, and where the
    top 3 and the sleeper finished. Returns the grade, or None (no snapshot, already graded, or no box scores)."""
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    snap = dict(get(SNAP_KEY.format(day=day), None) or {})
    if not snap.get("rows") or snap.get("graded"):
        return None
    if results is None:
        import nba_engine as NE
        results = NE.get_player_results(day) or {}
    pra = {}
    for pid, rec in (results or {}).items():
        try:
            pra[int(pid)] = float(rec.get("pts") or 0) + float(rec.get("reb") or 0) + float(rec.get("ast") or 0)
        except (TypeError, ValueError):
            continue
    if not pra:
        return None
    order = sorted(pra.values(), reverse=True)

    def place(r):
        if r is None or r.get("pid") is None or int(r["pid"]) not in pra:
            return None
        v = pra[int(r["pid"])]
        return {"Player": r["Player"], "pra": v, "finish": order.index(v) + 1}

    top_pid = max(pra, key=pra.get)
    win = next((r["Player"] for r in snap["rows"] if r.get("pid") is not None and int(r["pid"]) == top_pid), None)
    p = picks(snap)
    rank_of = {int(r["pid"]): i for i, r in enumerate(snap["rows"], 1) if r.get("pid") is not None}
    g = {"winner": win, "winner_pra": order[0], "winner_rank": rank_of.get(top_pid),
         "top": [x for x in (place(r) for r in p["top"]) if x], "sleeper": place(p["sleeper"]),
         "top5_won": rank_of.get(top_pid, 99) <= FIELD_TOP}
    save(SNAP_KEY.format(day=day), dict(snap, graded=g))
    return g


def last_graded(before: str, days: int = 14, get=None) -> Optional[Dict]:
    from datetime import date as _d, timedelta as _td
    if get is None:
        import model_store as MS
        get = MS.get_setting
    d = _d.fromisoformat(before)
    for k in range(1, days + 1):
        s = get(SNAP_KEY.format(day=(d - _td(days=k)).isoformat()), None) or {}
        if s.get("graded"):
            return s["graded"]
    return None


FRESH_S = 3 * 3600            # the post uses a board computed in the last 3 hours


def kotc_today(day) -> bool:
    try:
        import promos as PR
        import sports
        return any("King of the Court" in str(p.get("name") or "")
                   for p in PR.on_today(day, [s.key for s in sports.enabled_sports() if sports.in_season(s.key)]))
    except Exception:                                           # noqa: BLE001
        return False


def warm_board(url: Optional[str] = None, wait_s: int = 300) -> bool:
    """Opens the members' King of the Court table in a headless browser (keep_warm.py's visitor) so tonight's board is
    computed and kept. True when the table showed its favorite."""
    import keep_warm as KW
    base = (url or KW.URL).rstrip("/")
    KW.visit(base + "/")                                         # wakes the site if Streamlit put it to sleep
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        got = KW.warm_page(page, base + "/hot_hand_engine?sport=NBA", ("Favorite:", "Not enough player data"),
                           wait_s=wait_s)
        b.close()
    return got is not None and got != "timeout"


def post(day: str, webhook: Optional[str], send=None, get=None, now: Optional[float] = None, out=print) -> int:
    """Posts tonight's board to the Analyst Desk channel once (analyst_ledger.claim_post "kotc")."""
    import time as _t
    import analyst_ledger as AL
    import analyst_tools as AT
    from datetime import datetime as _dt
    import pytz
    if get is None:
        import model_store as MS
        get = MS.get_setting
    snap = dict(get(SNAP_KEY.format(day=day), None) or {})
    now = _t.time() if now is None else now
    if not snap.get("rows"):
        out("no board kept for today -- nothing to post")
        return 1
    if now - float(snap.get("ts") or 0) > FRESH_S:
        out("today's board is older than 3 hours -- not posting a stale one")
        return 1
    label = _dt.fromisoformat(day).strftime("%a %b %-d")
    text = post_text(label, snap, last_graded(day, get=get))
    if not (webhook or "").strip():
        out(text)
        return 0
    if AL.posted("kotc", "NBA", day) or not AL.claim_post("kotc", "NBA", day):
        out("already posted today")
        return 0
    try:
        AT.post_to_discord(webhook, text, post=send)
    except RuntimeError as exc:
        AL.release_post("kotc", "NBA", day)
        out(f"post failed: {exc}")
        return 1
    out("King of the Court posted")
    return 0


def main(argv=None) -> int:
    import os as _os
    import sys as _sys
    from datetime import date as _d, timedelta as _td
    import props_engine as PE
    argv = list(_sys.argv[1:] if argv is None else argv)
    if (argv[0] if argv else "") == "post":                     # Dec 1: the automatic Discord post (kotc-post.yml)
        day = PE._et_today()
        if not kotc_today(_d.fromisoformat(day)):
            print("no King of the Court today")
            return 0
        import analyst_ledger as AL
        if AL.posted("kotc", "NBA", day):
            print("already posted today")
            return 0
        print("board computed" if warm_board() else "the table didn't finish loading -- using the last kept board")
        import discord_plan as DP
        live = len(argv) > 1 and argv[1] == "live" and DP.allowed("kotc")   # Dec 3 (owner): stays on the site
        return post(day, _os.environ.get("DISCORD_WEBHOOK_URL") if live else None)
    if (argv[0] if argv else "") == "grade":
        day = argv[1] if len(argv) > 1 else (_d.fromisoformat(PE._et_today()) - _td(days=1)).isoformat()
        g = grade(day)
        print(f"{day}: " + ("nothing to grade" if not g else
                            f"crown {g['winner_pra']:.0f} PRA, our rank of the winner: {g['winner_rank'] or 'off board'}"))
        return 0
    print("usage: python kotc.py grade [YYYY-MM-DD]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
