"""
live_capture.py -- record the live edges whether or not anyone has the Live page open (Nov 29).

Owner, Nov 29 ("yes build it", with the credits for the broader set): the live-edge record only grew while someone
watched the Live page -- 4,024 signals on Nov 27, 90 on Nov 28, 13 by mid-afternoon Nov 29 -- because the saving
happened inside the page. This does the page's own work on a schedule (live-capture.yml): for every in-season league
with a game in progress, read each live game against the books' live game lines AND their live player prop lines,
exactly as views/54_Live_Games.py does, and keep each 🟢 edge at its first sighting (live_signals.record_new: a later
check never overwrites it). The page and this job share the same store, so a signal either one sees first is the one
kept. Ended games are graded by warm_slates.grade_live_signals, as before.

Odds API cost per check, only while a league has a game in progress: its live game lines (one call) plus one call per
live game for its player props. Nothing is fetched for a league with no live game.

    python live_capture.py                  # one pass
    python live_capture.py --loop 30        # a pass every EVERY_MIN minutes for 30 minutes
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional

LEAGUES = ("NBA", "NCAAMB", "NHL", "NFL", "NCAAF", "WNBA")
PROP_LEAGUES = ("NBA", "NCAAMB", "WNBA", "NHL", "NFL", "NCAAF")
FOOTBALL = ("NFL", "NCAAF")
EVERY_MIN = 10


def _summary(league: str, event_id) -> Dict:
    import intl_hoops as I
    import live_games as LG
    if league not in LG.ESPN_PATH or not event_id:
        return {}
    return I._http(f"https://site.api.espn.com/apis/site/v2/sports/{LG.ESPN_PATH[league]}/summary",
                   {"event": event_id}) or {}


def _prop_snaps(league: str, day: str) -> List[Dict]:
    """Tonight's pre-game prop reads, the latest save per player and market (the page's _prop_snaps)."""
    import model_store as MS
    best = {}
    for s in MS.load_snapshots(league, [day]):
        k = (s.get("player"), s.get("market"))
        if k not in best or str(s.get("ts") or "") > str(best[k].get("ts") or ""):
            best[k] = s
    return list(best.values())


def bets_for_game(g: Dict, pre: Optional[Dict], evs: List[Dict], snaps: List[Dict], api_key: str,
                  summary: Callable = _summary) -> List[Dict]:
    """Every live bet the page would check for one game in progress: game lines and player props."""
    import intl_hoops as I
    import intl_picks as IP
    import live_games as LG
    import live_props as LP
    mk = None
    ev = I.match_event(evs, g["home"], g["away"]) if evs else None
    if ev:
        mk = IP.market(ev, ev.get("home_team"), ev.get("away_team"))
        if not I.same_team(ev.get("home_team"), g["home"]):     # the feed lists the teams the other way round
            mk = None
    r = LG.read_game(g, pre, mk)
    if not r:
        return []
    bets = list(r.get("bets") or [])
    if g["league"] in PROP_LEAGUES and snaps and ev and ev.get("id"):
        try:
            rows = LP.read_props(g, r["read"], snaps, summary(g["league"], g.get("event_id")))
            if rows:
                lines = LP.live_prop_lines(g["league"], ev["id"], sorted({x["market"] for x in rows}), api_key)
                bets += list(LP.check_lines(rows, lines or [], g["league"], r["read"]["share_left"]) or [])
        except Exception as exc:                                # noqa: BLE001 -- the game lines still count
            print(f"   props failed for {g['away']} @ {g['home']}: {type(exc).__name__}", flush=True)
    return bets


def capture(day: str, api_key: str, leagues=LEAGUES) -> Dict[str, Dict]:
    """One pass over every in-season league. {league: {"live": n, "saved": n}}."""
    import live_games as LG
    import live_signals as LS
    import model_store as MS
    import sports
    from datetime import date as _date, timezone
    out = {}
    now_iso = datetime.now(timezone.utc).isoformat()
    for lg in leagues:
        try:
            if sports.get(lg) is not None and not sports.in_season(lg):
                continue
            gs = LG.games(lg, _date.fromisoformat(day))
            live = [g for g in gs if g.get("state") == "in"]
            if not live:
                continue
            evs = LG.live_odds(lg, api_key) or []
            picks = [] if lg in FOOTBALL else (MS.load_game_picks(lg) or [])
            snaps = _prop_snaps(lg, day) if lg in PROP_LEAGUES else []
            saved = 0
            for g in live:
                pre = None if lg in FOOTBALL else LG.pregame_for(g, picks)
                if pre is None:
                    pre = LG.espn_pregame(lg, g.get("event_id"))
                bets = bets_for_game(g, pre, evs, snaps, api_key)
                saved += LS.record_new(day, g, bets, LG.clock_text(g), now_iso) or 0
            out[lg] = {"live": len(live), "saved": saved}
        except Exception as exc:                                # noqa: BLE001 -- one league never stops the rest
            out[lg] = {"error": type(exc).__name__}
    return out


def main(argv=None) -> int:
    import os
    import pytz
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=float, default=0, help="keep checking every EVERY_MIN minutes for this many minutes")
    a = ap.parse_args(argv)
    api = os.environ.get("ODDS_API_KEY", "")
    if not api:
        print("no ODDS_API_KEY: nothing to check")
        return 0
    stop = time.time() + a.loop * 60
    tick = 0
    while True:
        et = datetime.now(pytz.timezone("US/Eastern"))
        day = et.strftime("%Y-%m-%d")
        if tick % 2 == 0:                                       # live edges every EVERY_MIN minutes (credits)
            res = capture(day, api)
            print(f"{et:%-I:%M %p} ET  " + (", ".join(f"{k}: {v}" for k, v in res.items()) or "no games in progress"),
                  flush=True)
        try:                                                    # Nov 29: alerts every half step (no credits)
            import alerts as AL
            print(f"{et:%-I:%M %p} ET  alerts: {AL.run(day)}", flush=True)
        except Exception as exc:                                # noqa: BLE001
            print(f"alerts failed: {type(exc).__name__}: {exc}", flush=True)
        try:                                                    # Nov 30: the owner's picks whose line moved (counts only)
            import line_moves as LMV
            print(f"{et:%-I:%M %p} ET  line moves: {LMV.run(day)}", flush=True)
        except Exception as exc:                                # noqa: BLE001 -- the type only: the log is public
            print(f"line moves failed: {type(exc).__name__}", flush=True)
        tick += 1
        if time.time() + EVERY_MIN * 30 > stop:
            break
        time.sleep(EVERY_MIN * 30)
    return 0


if __name__ == "__main__":
    sys.exit(main())
