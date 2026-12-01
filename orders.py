"""
orders.py -- Morning orders: the owner's daily decisions in one place (Dec 1, owner: "direct the orchestra").

Each morning the platform drafts orders from what it already knows, and the owner approves or overrides each one:
  📣 Publish -- a market that has earned ✅ Play on the market guide (market_guide.py) keeps its place on the boards;
  ⏸ Pause   -- a market at ⛔ Pass that is still on the boards; approving it pauses that market everywhere the
               switch-offs reach (💰, 🔒 and the strongest list -- shutoff.is_off) from today, by his decision;
  ▶️ Resume  -- a market he paused that is no longer at ⛔ Pass;
  🧪 Test    -- a 👀 Watch market: how many more graded picks it needs before it can earn Play;
  💵 Bet     -- tonight's Core lane picks (lanes.py) and proven Pocket plays (pocket.py), with a stake.
Every decision is kept, dated, with his note (KEY), and a pause / resume takes effect through shutoff.OWNER_KEY.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence

KEY = "orders:{day}"
LOG_KEY = "orders:log"
LOG_MAX = 400
KINDS = {"publish": "📣 Publish", "pause": "⏸ Pause", "resume": "▶️ Resume", "test": "🧪 Test", "bet": "💵 Bet"}


def _id(kind: str, *parts) -> str:
    return "|".join([kind] + [str(p) for p in parts])


def market_orders(guide: Sequence[Dict], paused: Dict[str, Dict], auto_off: Optional[Callable] = None) -> List[Dict]:
    """Orders from the market guide's rows ({"sport", "market", "status", "n", "roi", "beat", "moved", ...}).
    `paused`: the owner's own pauses; `auto_off(sport, market)`: already switched off by the record (shutoff)."""
    import market_guide as MG
    out = []
    for g in guide or []:
        sp, mk, stt = g.get("sport"), g.get("market"), g.get("status")
        k = f"{sp}|{mk}"
        rec = _rec_text(g)
        mine = k in paused
        try:
            off = bool(auto_off and auto_off(sp, mk))
        except Exception:                                       # noqa: BLE001
            off = False
        if stt == MG.PLAY:
            out.append({"id": _id("resume" if mine else "publish", sp, mk), "kind": "resume" if mine else "publish",
                        "sport": sp, "market": mk, "why": f"Earned ✅ Play: {rec}" + (" — you paused it" if mine else "")})
        elif stt == MG.PASS:
            if not mine and not off:
                out.append({"id": _id("pause", sp, mk), "kind": "pause", "sport": sp, "market": mk,
                            "why": f"⛔ Pass: {rec}"})
        else:
            if mine:
                out.append({"id": _id("resume", sp, mk), "kind": "resume", "sport": sp, "market": mk,
                            "why": f"You paused it; it's back to 👀 Watch: {rec}"})
            else:
                need = max(MG.PLAY_N - int(g.get("n") or 0), 0)
                out.append({"id": _id("test", sp, mk), "kind": "test", "sport": sp, "market": mk,
                            "why": f"👀 Watch: {rec}" + (f" — {need} more graded picks before it can earn Play"
                                                         if need else " — enough picks; needs a winning return and "
                                                         f"the close beaten {MG.PLAY_CLV:.0%}+ of the time")})
    return out


def _rec_text(g: Dict) -> str:
    n, roi = g.get("n") or 0, g.get("roi")
    moved = g.get("moved") or 0
    txt = f"{g.get('w', 0)}–{g.get('l', 0)}" + (f", {roi:+.1%} a pick" if roi is not None else "")
    if moved:
        txt += f", beat the close {(g.get('beat') or 0) / moved:.0%} of {moved}"
    return txt + f" ({n} graded, 45 days)"


def bet_orders(core: Iterable[Dict], pocket: Iterable[Dict]) -> List[Dict]:
    import lanes as LA
    import staking as SK
    out = []
    for r in core or []:
        p = r.get("earned") or r.get("chance")
        u = SK.units(p, r.get("price"))
        out.append({"id": _id("bet", "core", r.get("sport"), r.get("pick")), "kind": "bet", "sport": r.get("sport"),
                    "market": r.get("market"), "pick": r.get("pick"), "price": r.get("price"),
                    "stake": f"{u:g} u" if u else LA.STAKE["core"],
                    "why": f"🛡️ Core lane: earned {float(p):.0%} vs {LA.needed(r.get('price')):.0%} needed"
                    if p is not None and LA.needed(r.get("price")) else "🛡️ Core lane"})
    for r in pocket or []:
        out.append({"id": _id("bet", "pocket", r.get("sport"), r.get("pick")), "kind": "bet", "sport": r.get("sport"),
                    "market": r.get("market"), "pick": r.get("pick"), "price": r.get("Price"), "stake": "$5 / 0.1 u",
                    "why": f"👝 Proven pocket play: {float(r.get('Honest chance') or 0):.0%} honest chance"})
    return out


def load(day: str, get=None) -> Dict[str, Dict]:
    """{order id: {"decision", "note", "at", ...}} decided on `day`."""
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return dict((get(KEY.format(day=day), None) or {}).get("decisions") or {})
    except Exception:                                           # noqa: BLE001
        return {}


def decide(day: str, order: Dict, decision: str, note: str = "", now: Optional[datetime] = None, get=None,
           save=None) -> bool:
    """Saves the owner's decision ("approve" / "override" / "skip") on one order. An approved ⏸ Pause pauses the
    market from `day`; an approved ▶️ Resume lifts his pause. Returns True when saved."""
    import shutoff as SO
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    now = now or datetime.now(timezone.utc)
    at = now.isoformat(timespec="seconds")
    cur = dict(get(KEY.format(day=day), None) or {})
    dec = dict(cur.get("decisions") or {})
    entry = {"decision": decision, "note": note, "at": at, "kind": order.get("kind"), "sport": order.get("sport"),
             "market": order.get("market"), "pick": order.get("pick"), "why": order.get("why")}
    dec[order["id"]] = entry
    ok = bool(save(KEY.format(day=day), dict(cur, decisions=dec)))
    if decision == "approve" and order.get("kind") in ("pause", "resume"):
        paused = dict(get(SO.OWNER_KEY, None) or {})
        k = f"{order.get('sport')}|{order.get('market')}"
        if order["kind"] == "pause":
            paused[k] = {"since": day, "why": note or order.get("why") or "paused from Morning orders"}
        else:
            paused.pop(k, None)
        ok = bool(save(SO.OWNER_KEY, paused)) and ok
        SO._CACHE.pop("owner", None)
    log = list(get(LOG_KEY, None) or [])
    log.append(dict(entry, day=day, id=order["id"]))
    save(LOG_KEY, log[-LOG_MAX:])
    return ok


def history(get=None) -> List[Dict]:
    """Every decision, newest first."""
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return list(reversed(get(LOG_KEY, None) or []))
    except Exception:                                           # noqa: BLE001
        return []
