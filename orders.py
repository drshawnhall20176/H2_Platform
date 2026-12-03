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

Dec 1, later (owner: "until I get used to how to make the decisions myself I would like a lot of this to be automated
with explanations telling me why things were decided ... from a conductor's perspective"): the AUTO-CONDUCTOR. While
it's on (AUTO_KEY, on by default) the morning job (daily-review) and the Morning orders page decide every open order
by the rules in conductor_call() and save each decision with a plain explanation and the rule behind it, marked
"🤖 auto". He can change any of them on the page, and switch the auto-conductor off when he's ready to decide himself.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence

KEY = "orders:{day}"
LOG_KEY = "orders:log"
LOG_MAX = 400
AUTO_KEY = "orders:auto"          # {"on": bool} -- the auto-conductor; on unless he switches it off
POCKET_MAX = 3                    # the most pocket plays the auto-conductor puts on one night's card
CLV_HOLD = 0.55                   # a losing market that still beats the close this often is held, not paused
CLV_HOLD_N = 20                   #   ... once at least this many of its picks have moved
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
        stats = {"status": stt, "n": g.get("n"), "roi": g.get("roi"), "beat": g.get("beat"), "moved": g.get("moved")}
        try:
            off = bool(auto_off and auto_off(sp, mk))
        except Exception:                                       # noqa: BLE001
            off = False
        if stt == MG.PLAY:
            out.append({"id": _id("resume" if mine else "publish", sp, mk), "kind": "resume" if mine else "publish",
                        "sport": sp, "market": mk, "why": f"Earned ✅ Play: {rec}" + (" — you paused it" if mine else ""),
                        **stats})
        elif stt == MG.PASS:
            if not mine and not off:
                out.append({"id": _id("pause", sp, mk), "kind": "pause", "sport": sp, "market": mk,
                            "why": f"⛔ Pass: {rec}", **stats})
        else:
            if mine:
                out.append({"id": _id("resume", sp, mk), "kind": "resume", "sport": sp, "market": mk,
                            "why": f"You paused it; it's back to 👀 Watch: {rec}", **stats})
            else:
                need = max(MG.PLAY_N - int(g.get("n") or 0), 0)
                out.append({"id": _id("test", sp, mk), "kind": "test", "sport": sp, "market": mk, **stats,
                            "need": need, "why": f"👀 Watch: {rec}" + (f" — {need} more graded picks before it can earn Play"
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
                    "market": r.get("market"), "pick": r.get("pick"), "price": r.get("price"), "lane": "core",
                    "earned": float(p) if p is not None else None, "needed": LA.needed(r.get("price")),
                    "stake": f"{u:g} u" if u else LA.STAKE["core"],
                    "why": f"🛡️ Core lane: earned {float(p):.0%} vs {LA.needed(r.get('price')):.0%} needed"
                    if p is not None and LA.needed(r.get("price")) else "🛡️ Core lane"})
    for r in pocket or []:
        pick = r.get("pick") or " ".join(str(x) for x in (r.get("Player"), r.get("Bet")) if x)
        out.append({"id": _id("bet", "pocket", r.get("sport"), pick), "kind": "bet", "sport": r.get("sport"),
                    "market": r.get("market") or r.get("Market"), "pick": pick, "price": r.get("Price"),
                    "stake": "$5 / 0.1 u", "lane": "pocket", "chance": r.get("Honest chance"),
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
           save=None, by: str = "you", rule: str = "") -> bool:
    """Saves a decision ("approve" / "override" / "skip") on one order -- his ("you") or the auto-conductor's ("auto",
    with the `rule` it applied). An approved ⏸ Pause pauses the market from `day`; an approved ▶️ Resume lifts the
    pause. Changing an approved pause / resume later the same day undoes it. Returns True when saved."""
    import shutoff as SO
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    now = now or datetime.now(timezone.utc)
    at = now.isoformat(timespec="seconds")
    cur = dict(get(KEY.format(day=day), None) or {})
    dec = dict(cur.get("decisions") or {})
    before = (dec.get(order["id"]) or {}).get("decision")
    entry = {"decision": decision, "note": note, "at": at, "kind": order.get("kind"), "sport": order.get("sport"),
             "market": order.get("market"), "pick": order.get("pick"), "why": order.get("why"), "by": by,
             "rule": rule, "stake": order.get("stake"), "price": order.get("price")}
    dec[order["id"]] = entry
    ok = bool(save(KEY.format(day=day), dict(cur, decisions=dec)))
    kind = order.get("kind")
    if kind in ("pause", "resume") and (decision == "approve" or before == "approve"):
        paused = dict(get(SO.OWNER_KEY, None) or {})
        k = f"{order.get('sport')}|{order.get('market')}"
        add = (kind == "pause") == (decision == "approve")       # approve a pause, or take back an approved resume
        if add:
            paused[k] = {"since": day, "why": note or order.get("why") or "paused from Morning orders",
                         "by": by, "order": order["id"]}
        elif kind == "pause":                                    # take back an approved pause: only the one it made
            if (paused.get(k) or {}).get("order") == order["id"] or (paused.get(k) or {}).get("since") == day:
                paused.pop(k, None)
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


# ---------------------------------------------------------------- the auto-conductor (Dec 1)
def auto_on(get=None) -> bool:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        v = get(AUTO_KEY, None)
        return True if not isinstance(v, dict) else bool(v.get("on", True))
    except Exception:                                           # noqa: BLE001
        return True


def set_auto(on: bool, save=None) -> bool:
    try:
        if save is None:
            import model_store as MS
            save = MS.save_setting
        return bool(save(AUTO_KEY, {"on": bool(on), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
    except Exception:                                           # noqa: BLE001
        return False


def _pct(x) -> str:
    return f"{float(x):.0%}" if x is not None else "—"


def conductor_call(o: Dict, lane: Optional[str] = None, taken: Optional[Dict[str, int]] = None):
    """(decision, explanation, rule) for one order, the way a conductor would call it. `lane`: the Core lane's own
    status (lanes.status); `taken`: bets already on tonight's card by lane (counts up as the card fills)."""
    import lanes as LA
    import market_guide as MG
    kind = o.get("kind")
    n, roi = int(o.get("n") or 0), o.get("roi")
    moved, beat = int(o.get("moved") or 0), int(o.get("beat") or 0)
    clv = beat / moved if moved else None
    roi_t = f"{roi:+.0%} a pick" if roi is not None else "no return yet"
    if kind == "pause":
        # Dec 2 (scrub): "beating the close" is measured from the first price the board saw (often a soft opener), so
        # it never holds a market that's losing a quarter of every stake
        if moved >= CLV_HOLD_N and clv is not None and clv >= CLV_HOLD and (roi is None or roi > MG.SEVERE_ROI):
            return ("override",
                    f"Not pausing yet. It's losing ({roi_t} over {n} picks), but the line moved our way {_pct(clv)} of "
                    f"the {moved} times it moved — the market agrees with our read, so the losses look more like bad "
                    "luck than a bad read. Holding it and watching another week.",
                    f"Losing but beating the close {CLV_HOLD:.0%}+ → hold, don't pause")
        return ("approve",
                f"Paused. {roi_t} over {n} picks is too deep a hole to call bad luck"
                + (f", and the line moved against us {_pct(1 - clv)} of the time" if clv is not None else "")
                + ". A section that keeps playing off-key gets stopped before it costs the whole show. It comes off the "
                  "💰 picks and the strongest list from today, stays graded on paper, and comes back once its record "
                  "earns it.",
                f"{MG.PASS_N}+ picks and {MG.PASS_ROI:.0%} a pick or worse → pause")
    if kind == "resume":
        if o.get("status") == MG.PLAY:
            return ("approve",
                    f"Bringing it back. Since the pause it has earned ✅ Play: {roi_t} over {n} picks and it beat the "
                    f"close {_pct(clv)} of the time. Winning *and* beating the close is the pair to trust.",
                    "Earned ✅ Play → resume")
        if roi is not None and roi >= 0:
            return ("approve",
                    f"Bringing it back on probation. Its record has climbed back to even or better ({roi_t} over {n} "
                    "picks). Watch it — one more slide puts it back on pause.",
                    "Paused market back at break-even or better → resume")
        return ("skip",
                f"Keeping it paused. It's only off ⛔ Pass because older losses have aged out of the window — it's still "
                f"{roi_t}. A player comes back when he plays well, not when people forget the bad nights.",
                "Paused market still losing → stay paused")
    if kind == "publish":
        return ("approve",
                f"Keeping it on the boards. {roi_t} over {n} picks and the close beaten {_pct(clv)} of the time — this "
                "section is in tune. Nothing to change.",
                f"✅ Play ({MG.PLAY_N}+ picks, winning, close beaten {MG.PLAY_CLV:.0%}+) → keep publishing")
    if kind == "test":
        need = int(o.get("need") or 0)
        return ("approve",
                "Keep testing. " + (f"{n} picks is too few to judge — it needs {need} more before it can earn a "
                                    "place. " if need else
                                    f"It has the picks ({n}) but not yet a winning return and a beaten close. ")
                + "You don't cut a player, or crown one, after a few rehearsals.",
                "👀 Watch → keep testing")
    if kind == "bet":
        taken = taken if taken is not None else {}
        ln = o.get("lane")
        if ln == "pocket":
            if taken.get("pocket", 0) >= POCKET_MAX:
                return ("skip", f"Card's full: {POCKET_MAX} pocket plays already tonight. Lotto tickets stay a small "
                                "side bet, never the show.", f"At most {POCKET_MAX} pocket plays a night")
            taken["pocket"] = taken.get("pocket", 0) + 1
            return ("approve",
                    f"On the card at $5 (0.1 u). A long shot in a market that has proven itself — {_pct(o.get('chance'))} "
                    "honest chance, and the price pays for the many misses. Tiny stake on purpose: most of these lose.",
                    "Proven pocket play → $5 / 0.1 u")
        if lane and lane.startswith("⛔"):
            return ("skip", "Sitting the Core lane out tonight. The lane's own record is losing, so even a good-looking "
                            "pick from it doesn't get money until the lane recovers.", "Core lane losing → no Core bets")
        if taken.get("core", 0) >= LA.CORE_N:
            return ("skip", f"Card's full: {LA.CORE_N} Core picks already tonight.", f"At most {LA.CORE_N} Core a night")
        taken["core"] = taken.get("core", 0) + 1
        cush = (o["earned"] - o["needed"]) if o.get("earned") is not None and o.get("needed") else None
        return ("approve",
                f"On the card at {o.get('stake') or '1 unit'}. The model gives it {_pct(o.get('earned'))} and the price "
                f"only needs {_pct(o.get('needed'))}" + (f" — a {cush * 100:.0f}-point cushion" if cush is not None else "")
                + ". Short price, one per game, flat stake: the steady part of the night."
                + (" The lane is still building its record, so this is a test-size bet." if lane and lane.startswith("🧪")
                   else ""),
                "Core lane: earned chance clears the break-even by 3+ points → bet the staking-guide units")
    return ("skip", "No rule for this one — left for you.", "")


def build(day: str, now: Optional[datetime] = None):
    """(orders, core-lane status) for `day`, from the market guide, his pauses, tonight's Core lane and proven pocket
    plays. Shared by the page and the morning job."""
    from datetime import date as _date
    import lanes as LA
    import long_shots_scan as LSS
    import market_guide as MG
    import pick_ledger as PL
    import pocket as PK
    import shutoff as SO
    import todays_best as TB
    now = now or datetime.now(timezone.utc)
    d = _date.fromisoformat(day)
    guide = MG.guide(d, is_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))
    paused = SO.owner_paused()
    mkt = market_orders(guide, paused, auto_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))
    rows = []
    for sp in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB"):
        try:
            rows += TB.load_all_props(sp, day)
        except Exception:                                       # noqa: BLE001
            pass
    core = LA.core_picks(rows, started=lambda r: PL.started(day, r, now))
    saved = {}
    for sp in LSS.SPORTS:
        try:
            saved[sp] = LSS.load(sp, day)
        except Exception:                                       # noqa: BLE001
            saved[sp] = None
    pocket = [r for r in PK.plays(saved, started=lambda r: PL.started(day, {"time": r.get("time")}, now))
              if r["tier"] == PK.PROVEN]
    try:
        lane = LA.status(LA.core_record(LA.ledger_picks(d)))
    except Exception:                                           # noqa: BLE001
        lane = None
    return mkt + bet_orders(core, pocket), lane


def auto_decide(day: str, orders_: Sequence[Dict], lane: Optional[str] = None, get=None, save=None,
                now: Optional[datetime] = None) -> List[Dict]:
    """Decides every order not yet decided today (his or the auto-conductor's), saves each with its explanation, and
    returns [{"order", "decision", "note", "rule"}] for the ones it decided."""
    done = load(day, get=get)
    taken: Dict[str, int] = {}
    for oid, d in done.items():                                 # bets already on tonight's card count toward the caps
        if d.get("kind") == "bet" and d.get("decision") == "approve":
            ln = "pocket" if oid.startswith("bet|pocket|") else "core"
            taken[ln] = taken.get(ln, 0) + 1
    out = []
    rank = {"pause": 0, "resume": 1, "publish": 2, "bet": 3, "test": 4}
    for o in sorted(orders_, key=lambda o: rank.get(o.get("kind"), 9)):
        if o["id"] in done:
            continue
        dec, note, rule = conductor_call(o, lane, taken)
        if decide(day, o, dec, note, now=now, get=get, save=save, by="auto", rule=rule):
            out.append({"order": o, "decision": dec, "note": note, "rule": rule})
    return out


VERB = {"approve": "✅", "override": "✋", "skip": "⏭"}


def summary_lines(day: str, orders_: Optional[Sequence[Dict]] = None, get=None) -> List[str]:
    """Short lines for the morning check-in: what the auto-conductor decided, and what's still open."""
    done = load(day, get=get)
    lines = []
    on = auto_on(get)
    auto = {k: v for k, v in done.items() if v.get("by") == "auto"}
    mine = {k: v for k, v in done.items() if v.get("by") != "auto"}
    lines.append(f"Auto-conductor: {'ON' if on else 'OFF'} · decided {len(auto)} · by you {len(mine)}"
                 + (f" · open {sum(1 for o in orders_ if o['id'] not in done)}" if orders_ is not None else ""))
    for kind, title in (("pause", "⏸ Paused"), ("resume", "▶️ Resume"), ("bet", "💵 Tonight's card")):
        hit = [(k, v) for k, v in done.items() if v.get("kind") == kind]
        if not hit:
            continue
        for k, v in hit:
            what = v.get("pick") or v.get("market") or ""
            stake = f" · {v['stake']}" if kind == "bet" and v.get("stake") else ""
            who = "🤖" if v.get("by") == "auto" else "you"
            lines.append(f"  {title}: {VERB.get(v.get('decision'), '')} {v.get('sport') or ''} {what}{stake} ({who}) — "
                         f"{v.get('note') or v.get('why') or ''}")
    for kind, title in (("publish", "📣 Kept on the boards"), ("test", "🧪 Still testing")):
        hit = [v for v in done.values() if v.get("kind") == kind]
        if hit:
            lines.append(f"  {title}: {len(hit)} markets")
    return lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`python orders.py auto` -- the morning job: decide today's open orders if the auto-conductor is on."""
    import sys
    import pytz
    argv = list(sys.argv[1:] if argv is None else argv)
    day = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
    if not argv or argv[0] != "auto":
        print("usage: python orders.py auto")
        return 2
    if not auto_on():
        print("auto-conductor is off -- nothing decided")
        return 0
    orders_, lane = build(day)
    got = auto_decide(day, orders_, lane)
    print(f"{day}: {len(orders_)} orders, auto-decided {len(got)} (Core lane: {lane})")
    for g in got:
        o = g["order"]
        print(f"  {VERB.get(g['decision'])} {KINDS.get(o['kind'])} {o.get('sport')} {o.get('pick') or o.get('market')}"
              f" -- {g['rule']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
