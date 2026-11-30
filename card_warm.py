"""
card_warm.py -- keep the player and game cards quick to open (Nov 30).

Owner, live check: the first player card opened from Best prices took 3.7-4.0 s while later ones took 0.9 s. On the
runner the first card in a fresh process cost ~1.7 s of one-time work (the card's modules, the Bet Log copy My Coach
grades against, the pick-type records) and each later card ~0.3 s. So after a page run, a background thread does that
one-time work, and repeats it every WARM_EVERY seconds so today's props stay loaded: the cards' own caches
(today_visual's 10-minute props copy, the morning-review records) are warm before anyone clicks.

Reads only -- it spends no Odds API credits and writes nothing. Never raises; never holds up a page.
"""
from __future__ import annotations

import threading
import time

WARM_EVERY = 540.0                       # just under today_visual's 10-minute props copy
_STATE = {"at": 0.0, "running": False, "runs": 0}
MODULES = ("player_card", "game_card", "game_previews", "log_ui", "coach", "pickem_slip", "player_context",
           "role_history", "news", "alt_hits", "long_shots", "injury_check")


def _sports():
    import sports
    return [s.key for s in sports.enabled_sports() if s.has_projections and sports.in_season(s.key)]


def warm() -> int:
    """The one-time card work, for every in-season props sport. Returns how many steps ran."""
    import importlib
    n = 0
    for m in MODULES:
        try:
            importlib.import_module(m)
            n += 1
        except Exception:                                       # noqa: BLE001
            pass
    try:
        import betlog as B
        B.list_bets()
        n += 1
    except Exception:                                           # noqa: BLE001
        pass
    import today_visual as TV
    import pick_records as PR
    for sp in _sports():
        for step in (lambda: TV.all_props(sp), lambda: PR.tag_records(sp)):
            try:
                step()
                n += 1
            except Exception:                                   # noqa: BLE001
                pass
        n += _warm_matchups(sp)
    return n


def _today() -> str:
    from datetime import datetime
    import pytz
    return datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")


def _warm_matchups(sp: str) -> int:
    """Nov 30 (runner profile, customer layout: ~2 s of each team's first card was ESPN box scores for "what tonight's
    defense allowed", and 2 s once for the league defense table): read both for tonight's teams ahead of the click,
    into the same caches the card uses (player_context.load, soft_spots.cached_league)."""
    n = 0
    day = _today()
    try:
        import soft_spots as SS
        if sp in SS.SPORTS:
            SS.cached_league(sp, day)
            n += 1
    except Exception:                                           # noqa: BLE001
        pass
    try:
        import player_card as PC
        import player_context as PCX
        import today_visual as TV
        if sp not in PCX.SPORTS:
            return n
        seen = set()
        for r in TV.all_props(sp):
            try:
                ids = PCX._ids(PC.from_row(r))
            except Exception:                                   # noqa: BLE001
                ids = None
            if not ids or (ids[1], ids[2]) in seen:
                continue
            seen.add((ids[1], ids[2]))
            try:
                PCX.load(sp, day, ids[0], ids[1], ids[2])
                n += 1
            except Exception:                                   # noqa: BLE001
                pass
    except Exception:                                           # noqa: BLE001
        pass
    return n


def kick(now: float | None = None) -> bool:
    """Start a warm in the background if one is due and none is running. True when one started."""
    now = time.time() if now is None else now
    if _STATE["running"] or now - _STATE["at"] < WARM_EVERY:
        return False
    _STATE["running"] = True
    _STATE["at"] = now

    def run():
        try:
            warm()
            _STATE["runs"] += 1
        except Exception:                                       # noqa: BLE001
            pass
        finally:
            _STATE["running"] = False
    try:
        threading.Thread(target=run, daemon=True, name="card-warm").start()
        return True
    except Exception:                                           # noqa: BLE001
        _STATE["running"] = False
        return False
