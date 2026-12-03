"""
owner_card.py -- the Owner's card (Dec 1): every pick the tool is suggesting today, with the conductor's call on it.

Owner, Dec 1: "The owner office should have a page for me to see all the suggested picks the tool is making labeled
appropriately so I can make owner bets easily and seamlessly based off what the conductor is stating ... as the owner
and conductor I would like to easily assess all recommendations quickly; executives do not have much time to do
analysis. I leave that to Deezy and the discord."

The picks are the Test list's (focus_list.build: every 💰 Money pick, 🃏 Bet and 🧪 paper pick on today's boards, every
sport). Each gets ONE call, from what the conductor already knows -- the market guide's play / watch / pass, the
markets paused this morning (Morning orders, his or the auto-conductor's) and tonight's card (approved 💵 Bet orders):

  🟢 BET        -- on tonight's card (an approved Core-lane bet), or a 💰 / 🃏 pick in a market that has earned ✅ Play.
                   Full stake: the order's staking-guide units, else 1 unit.
  🟡 SMALL TEST -- a 💰 / 🃏 pick in a market still being tested (👀 Watch, or no record yet). Half a unit: the record
                   isn't proven, so the money stays small while it builds.
  📝 PAPER      -- a rule still on paper (close gap, prop rules, tags held back). Track it, don't stake it.
  ⛔ SKIP       -- its market is paused (this morning's orders, or switched off by its record) or at ⛔ Pass.

Each call carries one plain sentence of why. Pure functions here; the page is views/79_Owners_Card.py.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

BET, TEST, PAPER, SKIP = "🟢 Bet", "🟡 Small test", "📝 Paper", "⛔ Skip"
CALLS = (BET, TEST, PAPER, SKIP)
DEFAULT_SHOW = (BET, TEST)                      # an executive's first look: what to bet
UNITS = {BET: 1.0, TEST: 0.5, PAPER: 0.0, SKIP: 0.0}


def _units_of(stake_text) -> Optional[float]:
    """'1.25 u' / '1 unit' / '½ unit' -> units; '$5 / 0.1 u' -> 0.1."""
    if not stake_text:
        return None
    s = str(stake_text).replace("½", "0.5")
    import re
    m = re.findall(r"(\d+(?:\.\d+)?)\s*u", s)
    try:
        return float(m[-1]) if m else None
    except ValueError:
        return None


def market_of(r: Dict) -> Optional[str]:
    """The market name the market guide and the pauses use for a Test-list row."""
    if r.get("open_as") == "game":
        return r.get("market")
    return (r.get("src") or {}).get("market") or r.get("market")


def card_bets(decisions: Dict[str, Dict]) -> Dict[Tuple[str, str], Dict]:
    """(sport, pick) -> the approved 💵 Bet order from today's Morning-orders decisions."""
    out = {}
    for oid, d in (decisions or {}).items():
        if d.get("kind") == "bet" and d.get("decision") == "approve" and d.get("pick"):
            out[(d.get("sport"), d.get("pick"))] = dict(d, id=oid)
    return out


def paused_today(decisions: Dict[str, Dict], owner_paused: Dict[str, Dict]) -> Dict[str, str]:
    """'sport|market' -> why, for every market paused (his pauses, and today's approved ⏸ orders)."""
    out = {k: str(v.get("why") or "paused") for k, v in (owner_paused or {}).items()}
    for d in (decisions or {}).values():
        if d.get("kind") == "pause" and d.get("decision") == "approve":
            out[f"{d.get('sport')}|{d.get('market')}"] = str(d.get("note") or d.get("why") or "paused")
    return out


def _short(text: str, n: int = 140) -> str:
    t = " ".join(str(text or "").split())
    first = t.split(". ")[0].rstrip(".")
    return (first if len(first) <= n else first[: n - 1].rstrip() + "…") + "."


def call(r: Dict, guide: Dict[Tuple[str, str], Dict], paused: Dict[str, str],
         on_card: Dict[Tuple[str, str], Dict]) -> Dict:
    """{"call", "units", "why"} for one Test-list row (focus_list row)."""
    import focus_list as FL
    import market_guide as MG
    sp, mk = r.get("sport"), market_of(r)
    g = guide.get((sp, mk)) or {}
    st_ = g.get("status")
    rec = ""
    if g.get("n"):
        roi = g.get("roi")
        rec = f"{g.get('w', 0)}–{g.get('l', 0)}" + (f", {roi:+.0%} a pick" if roi is not None else "")
    o = on_card.get((sp, r.get("pick")))
    if o:
        u = _units_of(o.get("stake")) or UNITS[BET]
        return {"call": BET, "units": u, "why": "On tonight's card. " + _short(o.get("note") or o.get("why") or "")}
    k = f"{sp}|{mk}"
    if k in paused or f"{sp}|*" in paused:
        return {"call": SKIP, "units": 0.0, "why": f"Market paused — {_short(paused.get(k) or paused.get(f'{sp}|*'))}"}
    if r.get("kind") == FL.PAUSED:
        return {"call": SKIP, "units": 0.0, "why": f"Rule switched off by its record — {r.get('what') or ''}".strip()}
    if r.get("kind") not in FL.REAL:
        return {"call": PAPER, "units": 0.0,
                "why": f"Still on paper — {r.get('what') or 'a rule being tested'}. Track it, don't stake it."}
    if r.get("price") is None:                                  # Dec 1 (owner): nothing to stake without a book price
        return {"call": PAPER, "units": 0.0,
                "why": "No sportsbook price posted yet (a pick'em line only) — track it; it gets a call once a book "
                       "prices it."}
    if st_ == MG.PASS:
        return {"call": SKIP, "units": 0.0,
                "why": f"Its market is losing ({rec}, 45 days) — the conductor wouldn't fund it."}
    edge = r.get("edge")
    if edge is not None and edge <= 0:
        return {"call": PAPER, "units": 0.0,
                "why": "The price has moved past the model's chance — no edge left at this price."}
    if st_ == MG.PLAY:
        return {"call": BET, "units": UNITS[BET],
                "why": f"Proven market ({rec}, beating the close) and the pick clears its price — full stake."}
    left = max(MG.PLAY_N - int(g.get("n") or 0), 0)
    return {"call": TEST, "units": UNITS[TEST],
            "why": ("Market still being tested" + (f" ({rec})" if rec else " (no record yet)")
                    + (f", {left} picks from a verdict" if left else "") + " — half stake while it proves itself.")}


def build(rows: Sequence[Dict], guide_rows: Iterable[Dict], decisions: Dict[str, Dict],
          owner_paused: Dict[str, Dict], half: Optional[Dict[str, Dict]] = None) -> List[Dict]:
    """The Test-list rows with "call", "units" and "why" added, in their start-time order."""
    guide = {(g.get("sport"), g.get("market")): g for g in guide_rows or []}
    paused = paused_today(decisions, owner_paused)
    on_card = card_bets(decisions)
    if half is None:                                            # Dec 1: markets he kept at half stakes (Options)
        try:
            import options as _OP
            half = _OP.half_markets()
        except Exception:                                       # noqa: BLE001
            half = {}
    out = []
    for r in rows or []:
        c = call(r, guide, paused, on_card)
        h = half.get(f"{r.get('sport')}|{market_of(r)}")
        if h and c["units"]:
            c = dict(c, units=c["units"] / 2, why=c["why"] + f" Half stakes: your call since {h['since']}.")
        out.append(dict(r, **c))
    return out


def extra_card_rows(decisions: Dict[str, Dict], listed: Iterable[Dict]) -> List[Dict]:
    """Approved card bets that aren't on the Test list (proven pocket plays, Core picks the list doesn't show): shown so
    the card is complete; they're logged from their own pages."""
    have = {(r.get("sport"), r.get("pick")) for r in listed or []}
    out = []
    for (sp, pick), d in card_bets(decisions).items():
        if (sp, pick) in have:
            continue
        out.append({"sport": sp, "pick": pick, "price": d.get("price"), "time": "", "kind": "card", "open_as": "",
                    "call": BET, "units": _units_of(d.get("stake")) or UNITS[BET], "stake_text": d.get("stake"),
                    "why": "On tonight's card. " + _short(d.get("note") or ""),
                    "pocket": str(d.get("id") or "").startswith("bet|pocket|")})
    return out


def headline(rows: Sequence[Dict], paused: Dict[str, str]) -> str:
    """One line an executive reads first."""
    n = {c: sum(1 for r in rows if r.get("call") == c) for c in CALLS}
    parts = [f"**{n[BET]}** to bet", f"**{n[TEST]}** small tests"]
    line = " · ".join(parts) + f" · {n[PAPER]} on paper · {n[SKIP]} skipped"
    if paused:
        mk = sorted({k.replace("|", " ") for k in paused})
        line += f". Paused markets: {', '.join(mk[:6])}" + (" …" if len(mk) > 6 else "")
    return line + "."


def stake_dollars(units: float, unit_dollars: float) -> float:
    return round(float(units or 0) * float(unit_dollars or 0), 2)


def today(day: str, now) -> Tuple[List[Dict], List[Dict], Dict[str, str]]:
    """(rows, extra, paused) exactly as the Owner's card builds them (views/79_Owners_Card.py), for pages that need the
    card without drawing it (Dec 1: Options for you). `now`: an aware datetime (ET)."""
    import components as C
    import customer_today as CT
    import focus_list as FL
    import market_guide as MG
    import orders as OR
    import shutoff as SO
    import todays_best as TB
    from datetime import date as _date
    props = TB.collect(day, list(CT.PROPS_SPORTS)).get("rows") or []
    reads = []
    for sp in CT.PROPS_SPORTS:
        try:
            reads += [dict(r, sport=r.get("sport") or sp) for r in TB.load_reads(sp, day)]
        except Exception:                                       # noqa: BLE001
            pass
    props = FL.merge_props(reads, props)
    try:
        winners = TB.winner_rows(day)
    except Exception:                                           # noqa: BLE001
        winners = []
    try:
        guide = MG.guide(_date.fromisoformat(day), is_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))
    except Exception:                                           # noqa: BLE001
        guide = []
    decisions = OR.load(day)
    owner_paused = SO.owner_paused()
    listed = FL.build(props, winners, kinds=FL.KINDS, parse_time=C._kick_dt)
    try:
        import rule_scoreboard as RS
        rules = RS.by_key(RS.load())
        for r in listed:
            rr = rules.get(RS.row_rule_key(r) or "")
            if rr and rr.get("stage") in ("Live test", "Proven") and r["kind"] in (FL.GAP, FL.TRACK):
                r["kind"] = FL.BET
                r["what"] = f"{rr.get('label') or 'Rule'} — moved to {rr['stage']} by its record"
    except Exception:                                           # noqa: BLE001
        pass

    def begun(r):
        k = C._kick_dt(r.get("time"))
        try:
            return k is not None and k <= now
        except TypeError:
            return False

    rows = build([r for r in listed if not begun(r)], guide, decisions, owner_paused)
    return rows, extra_card_rows(decisions, rows), paused_today(decisions, owner_paused)
