"""
line_moves.py -- "your pick's line moved" (Nov 30, owner request).

Every few minutes (inside the live-capture loop, beside alerts.py) the owner's open, real, pre-game prop bets for the
day are checked against the latest saved prices (the same saved offers the price-edge alerts read -- no extra odds
credits). When the books' consensus line has moved a full step or more from the line he logged, that's news either
way: moved his way = he beat the close; moved against him = the market disagrees, worth a look before tip.

Owner-only data: the moves are kept under the setting MOVES_KEY (shown on the owner's Today page by brief_panel.py)
and posted to OWNER_BRIEF_WEBHOOK -- a PRIVATE channel -- when that is set. Nothing about a bet is ever printed: the
Actions log is public, so run() returns counts only.
"""
from __future__ import annotations

import os
from collections import Counter
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

MOVES_KEY = "linemove:{day}"
SENT_KIND = "alert_sent"
STEP = 1.0                         # a full step (4.5 -> 5.5); half-point wobble between books isn't news


def _norm(name) -> str:
    import props_engine as PE
    return PE.norm_name(name or "")


def _market_key(sport: str, market) -> Optional[str]:
    import sports
    mm = sports.get(sport).market_map or {}
    if market in mm.values():
        return market
    return mm.get(market) or mm.get(str(market or "").title())


def consensus(offers: List[Dict], player: str, market_key: str) -> Optional[Dict]:
    """{"point", "books", "commence"} -- the line most books are dealing for this player's market, or None."""
    p = _norm(player)
    by_point: Counter = Counter()
    commence = None
    for o in offers or []:
        if o.get("market") != market_key or _norm(o.get("player")) != p or o.get("point") is None:
            continue
        n = len(set((o.get("over") or {})) | set((o.get("under") or {})))
        if n:
            by_point[float(o["point"])] += n
            commence = commence or o.get("commence_time")
    if not by_point:
        return None
    point, books = max(by_point.items(), key=lambda kv: (kv[1], -kv[0]))
    return {"point": point, "books": books, "commence": commence}


def _started(commence, now: datetime) -> bool:
    try:
        return datetime.fromisoformat(str(commence).replace("Z", "+00:00")) <= now
    except (TypeError, ValueError):
        return False


def moves(day: str, bets: List[Dict], offers_for: Callable[[str], List[Dict]], now: datetime) -> List[Dict]:
    """Open real pre-game prop bets on `day` whose consensus line moved a full step or more."""
    out = []
    cache: Dict[str, List[Dict]] = {}
    for b in bets or []:
        if b.get("result") or str(b.get("slate_date") or "")[:10] != day:
            continue
        if b.get("is_real_bet") is not None and not bool(b.get("is_real_bet")):
            continue
        sp, side = b.get("sport") or "", str(b.get("side") or "").title()
        side = {"More": "Over", "Less": "Under"}.get(side, side)
        if side not in ("Over", "Under") or b.get("line") is None or not b.get("player"):
            continue
        try:
            mk = _market_key(sp, b.get("market"))
        except Exception:                                       # noqa: BLE001 -- an unknown sport
            continue
        if not mk:
            continue
        if sp not in cache:
            try:
                cache[sp] = offers_for(sp) or []
            except Exception:                                   # noqa: BLE001
                cache[sp] = []
        c = consensus(cache[sp], b["player"], mk)
        if not c or _started(c["commence"], now):
            continue
        delta = c["point"] - float(b["line"])
        if abs(delta) < STEP:
            continue
        your_way = (delta > 0) == (side == "Over")              # Over 20.5 and the line is now 22.5: you beat it
        out.append({"bet_id": b.get("id"), "sport": sp, "player": b["player"], "market": b.get("market"),
                    "side": side, "line": float(b["line"]), "now": c["point"], "books": c["books"],
                    "your_way": your_way, "commence": c["commence"], "at": now.isoformat()})
    return out


def line(m: Dict) -> str:
    arrow = "✅ moved your way" if m["your_way"] else "⚠️ moved against you"
    return (f"**{m['player']}** {m['side']} {m['line']:g} {m['market']} → books now at **{m['now']:g}** "
            f"({m['books']} quotes) · {arrow}")


def run(day: str, now: Optional[datetime] = None, bets: Optional[List[Dict]] = None, offers_for=None,
        claim=None, get=None, put=None, post=None) -> Dict:
    """One check. Returns counts only -- {"moved": n, "new": n, "sent": ...} -- never a bet's details."""
    now = now or datetime.now(timezone.utc)
    if bets is None:
        import betlog as B
        bets = B.list_bets(settled=False)
    if offers_for is None:
        import alerts as AL
        import best_bets_data as BBD
        offers_for = lambda sp: BBD.saved_offers(sp, day, max_age_min=AL.FRESH_MIN) or []   # noqa: E731
    found = moves(day, bets, offers_for, now)
    if claim is None:
        import model_store as MS
        claim = lambda items: MS.add_blobs_once(SENT_KIND, items)   # noqa: E731
    new = [m for m in found if claim({f"{day}|moved|{m['bet_id']}|{m['now']:g}": "1"})]
    if not new:
        return {"moved": len(found), "new": 0, "sent": None}
    if get is None or put is None:
        import model_store as MS
        get, put = get or MS.get_setting, put or MS.save_setting
    try:
        kept = (get(MOVES_KEY.format(day=day)) or {}).get("items") or []
    except Exception:                                           # noqa: BLE001
        kept = []
    kept = [k for k in kept if k.get("bet_id") not in {m["bet_id"] for m in new}] + new
    try:
        put(MOVES_KEY.format(day=day), {"items": kept})
    except Exception:                                           # noqa: BLE001
        pass
    sent = None
    hook = os.environ.get("OWNER_BRIEF_WEBHOOK")
    if hook or post:
        text = "\n".join(["📈 **Your picks' lines moved**"] + [line(m) for m in new]
                         + ["_Check the price at your book before you add or hedge._"])
        try:
            if post is None:
                import morning_brief as MB
                sent = "sent" if MB.deliver(text, hook) else None
            else:
                sent = post(text)
        except Exception:                                       # noqa: BLE001
            sent = None
    return {"moved": len(found), "new": len(new), "sent": sent}
