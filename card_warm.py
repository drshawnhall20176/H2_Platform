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
