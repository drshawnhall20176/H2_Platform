"""
options.py -- "Options for you": the executive assistant's inbox (Dec 1, owner: "I am hoping the bot acts like my
executive assistant ... based on what I am looking for it should find and present options to me").

Where the conductor can't act for him (placing a bet, his book accounts, Deezy's picks, what members played, a call
outside its rules), it brings him the choice, ready to act on, with a default -- what happens if he doesn't answer:

  1 BETS       -- each 🟢 / 🟡 pick on the Owner's card: the best price at each of his books that hasn't limited him
                  (the saved line snapshots, same line), the stake, and his max at that book. Bet it there / half / skip.
  2 SIDE BETS  -- the long-shot finder's (pocket_sgp.py) best singles and same-game parlays, every day there are any
                  (the owner: "a must"). Single: bet $5 at the best book / paper / skip. Parlay: bet $2 if the slip pays
                  the worth-it price or more / paper / skip.
  3 BOOKS      -- housekeeping: no accounts entered, balances not updated in STALE_DAYS, a book he beats the close at
                  LIMIT_BEAT+ of the time (limit risk: spread action), today's promos at books with money in them.
  4 CAPPERS / MEMBERS -- picks pasted from Discord matched to tonight's board (parse_picks), ready to lock in the Capper
                  league; and a ready-to-post Discord poll of tonight's picks.
  5 JUDGMENT   -- calls outside the auto-conductor's rules: a market close to the pause line, a losing market it held
                  because it still beats the close. Two or three choices, with the record behind each and the default.

His answers are kept per day (KEY); nothing is bet or posted for him -- a chosen bet is written to his Bet Log only when
he presses the button, at the book and price he chose.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence

KEY = "options:{day}"
HALF_KEY = "options:half"      # Dec 1: "sport|market" -> {"since"}: markets he kept at half stakes (Owner's card halves)
STALE_DAYS = 7
LIMIT_BEAT = 0.60
LIMIT_N = 20
NEAR_PAUSE = 0.05            # within this much a pick of the ⛔ Pass return
SIDE_SINGLES = 3
SIDE_PARLAYS = 2
SINGLE_STAKE = 5.0             # fallback only when the unit isn't known
PARLAY_STAKE = 2.0
SIDE_UNITS = 0.1               # Dec 2 (owner: 1% of bankroll is the unit): side bets are the long-shot lane, 0.1 unit
MIN_BET = 0.10                 # the smallest bet the big books take (check yours)


def side_stake(unit) -> float:
    """A long-shot side bet's dollars: a tenth of the unit, never under the books' minimum."""
    try:
        u = float(unit)
    except (TypeError, ValueError):
        return SINGLE_STAKE
    if u <= 0:
        return SINGLE_STAKE
    return max(MIN_BET, round(u * SIDE_UNITS, 2))
SECTIONS = {"bets": "💵 Bets to place", "side": "🎰 Side bets (long-shot finder)", "books": "🏦 Your books",
            "people": "👥 Cappers & members", "judgment": "🤔 Your call"}


# --------------------------------------------------------------------------- prices at his books
def best_prices(snapshots: Iterable[Dict], line, side: Optional[str], books: Optional[Sequence[str]] = None) -> List[Dict]:
    """Latest price per book at this exact line and side, best first. snapshots: line_history rows."""
    latest: Dict[str, Dict] = {}
    for s in snapshots or []:
        try:
            if line is not None and abs(float(s.get("line")) - float(line)) > 1e-6:
                continue
        except (TypeError, ValueError):
            continue
        if side and str(s.get("side") or "").lower() != str(side).lower():
            continue
        b = s.get("book")
        if not b or s.get("price") is None or (books is not None and b not in books):
            continue
        if b not in latest or str(s.get("captured_at") or "") >= str(latest[b].get("captured_at") or ""):
            latest[b] = s
    out = [{"book": b, "price": int(v["price"]), "at": str(v.get("captured_at") or "")} for b, v in latest.items()]
    out.sort(key=lambda x: -_payout(x["price"]))
    return out


def _payout(american) -> float:
    a = float(american)
    return a / 100 if a > 0 else 100 / -a


def _label(book: str) -> str:
    try:
        import odds_api as O
        return O.book_label(book)
    except Exception:                                           # noqa: BLE001
        return str(book)


# --------------------------------------------------------------------------- 1 bets
def bet_options(rows: Sequence[Dict], accounts: Dict[str, Dict], unit: float,
                prices: Callable[[Dict], List[Dict]]) -> List[Dict]:
    """rows: Owner's card rows with call 🟢 / 🟡 (owner_card.build). prices(row) -> best_prices(...) for that pick."""
    import book_accounts as BA
    import owner_card as OC
    usable = BA.usable(accounts) if accounts else None
    out = []
    for r in rows:
        if r.get("call") not in (OC.BET, OC.TEST):
            continue
        stake = OC.stake_dollars(r.get("units") or 0, unit)
        if stake <= 0:
            continue
        try:
            px = prices(r) or []
        except Exception:                                       # noqa: BLE001
            px = []
        if usable is not None:
            px = [p for p in px if p["book"] in usable]
        choices = []
        if px:
            b = px[0]
            cap = (accounts.get(b["book"]) or {}).get("max_bet")
            capped = cap is not None and float(cap) < stake
            st_ = float(cap) if capped else stake
            choices.append({"key": "bet", "label": f"Bet ${st_:,.2f} at {_label(b['book'])} {b['price']:+d}"
                            + (" (its max)" if capped else ""), "book": b["book"], "price": b["price"], "stake": st_})
            if len(px) > 1:
                n2 = px[1]
                choices.append({"key": "bet2", "label": f"Bet ${stake:,.2f} at {_label(n2['book'])} {n2['price']:+d}",
                                "book": n2["book"], "price": n2["price"], "stake": stake})
        elif r.get("price") is not None:
            choices.append({"key": "bet", "label": f"Bet ${stake:,.2f} at the boards' price {float(r['price']):+.0f}",
                            "book": r.get("book") or "draftkings", "price": int(float(r["price"])), "stake": stake})
        if not choices:
            continue
        half = round(float(choices[0]["stake"]) / 2, 2)
        choices.append(dict(choices[0], key="half", label=f"Half: ${half:,.2f}", stake=half))
        choices.append({"key": "skip", "label": "Skip"})
        where = ", ".join(f"{_label(p['book'])} {p['price']:+d}" for p in px[:4]) if px else "no book prices saved yet"
        out.append({"id": f"bets|{r.get('sport')}|{r.get('pick')}", "section": "bets", "time": r.get("time") or "",
                    "title": f"{r.get('sport')} · {r.get('pick')}", "why": f"{r.get('call')} {r.get('why') or ''}",
                    "detail": f"Prices: {where}", "choices": choices, "default": "bet" if r["call"] == OC.BET else "half",
                    "row": r})
    return out


# --------------------------------------------------------------------------- 2 side bets
def side_options(board: Dict, accounts: Dict[str, Dict], prices: Callable[[Dict], List[Dict]],
                 default_book: str = "draftkings", unit=None) -> List[Dict]:
    """board: {"singles": [...], "parlays": [...]} from pocket_sgp.board, best first. unit: the owner's unit in dollars
    (side bets stake a tenth of it, Dec 2)."""
    single = side_stake(unit) if unit is not None else SINGLE_STAKE
    parlay = side_stake(unit) if unit is not None else PARLAY_STAKE
    import book_accounts as BA
    usable = BA.usable(accounts) if accounts else None
    out = []
    for r in (board.get("singles") or [])[:SIDE_SINGLES]:
        try:
            px = prices(r) or []
        except Exception:                                       # noqa: BLE001
            px = []
        if usable is not None:
            px = [p for p in px if p["book"] in usable]
        b = px[0] if px else {"book": default_book, "price": int(float(r["Price"]))}
        out.append({"id": f"side|single|{r.get('sport')}|{r.get('pick')}", "section": "side",
                    "time": r.get("time") or "", "title": f"🎯 {r.get('sport')} · {r.get('pick')}",
                    "why": f"Honest chance {float(r['Honest chance']):.0%} at {float(r['Price']):+.0f} — "
                           f"{float(r.get('EV per $1') or 0):+.2f} value per $1"
                           + (" · ✅ tested market" if r.get("tested") else ""),
                    "detail": ("Best price: " + ", ".join(f"{_label(p['book'])} {p['price']:+d}" for p in px[:3]))
                    if px else "",
                    "choices": [{"key": "bet", "label": f"Bet ${single:,.2f} (0.1 unit) at {_label(b['book'])} "
                                 f"{b['price']:+d}", "book": b["book"], "price": b["price"], "stake": single},
                                {"key": "paper", "label": "Paper it"}, {"key": "skip", "label": "Skip"}],
                    "default": "paper", "row": r})
    for t in (board.get("parlays") or [])[:SIDE_PARLAYS]:
        legs = " + ".join(str(x.get("pick")) for x in t["legs"])
        out.append({"id": f"side|parlay|{t.get('id')}", "section": "side", "time": t.get("time") or "",
                    "title": f"🎟️ {t.get('sport')} · {t.get('game')} — {len(t['legs'])} legs",
                    "why": f"{legs}. Legs multiplied {t['american']:+d}; worth it if your slip pays "
                           f"{t['fair_american']:+d} or more.",
                    "detail": t.get("story") or "",
                    "choices": [{"key": "bet", "label": f"Bet ${parlay:,.2f} (0.1 unit) if the slip pays "
                                 f"{t['fair_american']:+d}+", "stake": parlay, "price": t["fair_american"],
                                 "book": default_book, "parlay": True},
                                {"key": "paper", "label": "Paper it"}, {"key": "skip", "label": "Skip"}],
                    "default": "paper", "row": t})
    return out


# --------------------------------------------------------------------------- 3 books
def book_options(accounts: Dict[str, Dict], per_book: Dict[str, Dict], promos_today: Sequence[Dict],
                 today: date) -> List[Dict]:
    import book_accounts as BA
    out = []
    if not accounts:
        out.append({"id": "books|setup", "section": "books", "title": "Enter your book accounts",
                    "why": "Without balances and limits I can't route bets to books that will take them — every bet "
                           "above uses the best price anywhere.", "choices": [{"key": "open", "label": "Open Book accounts",
                                                                              "page": "views/75_Book_Accounts.py"},
                                                                             {"key": "later", "label": "Later"}],
                    "default": "later"})
        return out
    stale = []
    for k, v in accounts.items():
        u = str(v.get("updated") or "")[:10]
        if not u or (today - date.fromisoformat(u)).days >= STALE_DAYS:
            stale.append(_label(k))
    if stale:
        out.append({"id": "books|stale", "section": "books", "title": f"Update {len(stale)} balance(s)",
                    "why": f"Not updated in {STALE_DAYS}+ days: {', '.join(sorted(stale)[:8])}.",
                    "choices": [{"key": "open", "label": "Open Book accounts", "page": "views/75_Book_Accounts.py"},
                                {"key": "later", "label": "Later"}], "default": "later"})
    for k, v in sorted((per_book or {}).items()):
        if (accounts.get(k) or {}).get("limited"):
            continue
        if (v.get("clv_n") or 0) >= LIMIT_N and (v.get("beat") or 0) >= LIMIT_BEAT:
            others = [b for b in BA.usable(accounts) if b != k]
            out.append({"id": f"books|limit|{k}", "section": "books", "title": f"{_label(k)}: limit risk",
                        "why": f"You beat the close {v['beat']:.0%} of {v['clv_n']} bets there — the pattern books "
                               "limit. Spread the next bets across other books.",
                        "choices": [{"key": "spread", "label": "Spread across " + (", ".join(_label(b) for b in
                                                                                         others[:3]) or "other books")},
                                    {"key": "keep", "label": f"Keep betting {_label(k)}"}], "default": "spread"})
    have = {BA.key_of(k) for k, v in accounts.items() if not v.get("limited")}
    for p in promos_today or []:
        if BA.key_of(p.get("book")) in have:
            out.append({"id": f"books|promo|{p.get('name')}", "section": "books",
                        "title": f"{p.get('name')} at {p.get('book')} today",
                        "why": f"You have an account there. Sports: {', '.join(p.get('sports') or [])}.",
                        "choices": [{"key": "open", "label": "Open Promotions", "page": "views/59_Promotions.py"},
                                    {"key": "pass", "label": "Pass"}], "default": "pass"})
    return out


# --------------------------------------------------------------------------- 4 cappers & members
_MKT = (("pra", "Pts+Reb+Ast"), ("pts+reb+ast", "Pts+Reb+Ast"), ("points", "Points"), ("pts", "Points"),
        ("rebounds", "Rebounds"), ("reb", "Rebounds"), ("assists", "Assists"), ("ast", "Assists"),
        ("threes", "Threes"), ("3pm", "Threes"), ("shots", "Shots on Goal"), ("sog", "Shots on Goal"),
        ("saves", "Saves"), ("goals", "Goals"), ("rush", "Rush Yards"), ("rec yards", "Receiving Yards"),
        ("receiving", "Receiving Yards"), ("receptions", "Receptions"), ("pass", "Pass Yards"))


def parse_picks(text: str, reads: Sequence[Dict]) -> List[Dict]:
    """Each line of pasted Discord text matched to one of tonight's board props: {"line_text", "read", "side",
    "line", "price"}; lines with no single match are returned with read None."""
    out = []
    for raw in (text or "").splitlines():
        t = raw.strip()
        if not t:
            continue
        low = t.lower()
        side = "Under" if re.search(r"\b(under|u)\s*\d|\bunder\b", low) else \
            "Over" if re.search(r"\b(over|o)\s*\d|\bover\b|\d\+", low) else None
        nums = [float(x) for x in re.findall(r"(?<![\w+-])(\d+(?:\.\d)?)", low)]
        price_m = re.search(r"([+-]\d{3,4})\b", t)
        price = int(price_m.group(1)) if price_m else None
        mk = next((m for k, m in _MKT if re.search(r"\b" + re.escape(k) + r"\b", low)), None)
        cands = []
        for r in reads:
            name = str(r.get("player") or "")
            last = name.split()[-1].lower() if name else ""
            if not last or not re.search(r"\b" + re.escape(last) + r"\b", low):
                continue
            if mk and r.get("market") != mk:
                continue
            cands.append(r)
        if len(cands) > 1:                                      # several props for him: the one whose line is quoted
            by_line = [r for r in cands if any(abs(float(r.get("line") or -99) - n) < 1e-6 for n in nums)]
            if by_line:
                cands = by_line
        if len(cands) > 1:                                      # same last name on two players: need the first name
            full = [r for r in cands if str(r.get("player") or "").lower() in low]
            cands = full or cands
        hit = cands[0] if len({(r.get("player"), r.get("market")) for r in cands}) == 1 and cands else None
        line = None
        if hit is not None:
            near = [n for n in nums if abs(n - float(hit.get("line") or 0)) <= 5]
            line = near[0] if near else hit.get("line")
        out.append({"line_text": t, "read": hit, "side": side, "line": line, "price": price})
    return out


def poll_text(rows: Sequence[Dict], day: str, n: int = 5) -> str:
    """A ready-to-post Discord poll for tonight's top picks."""
    import owner_card as OC
    top = [r for r in rows if r.get("call") in (OC.BET, OC.TEST)][:n]
    if not top:
        return ""
    em = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣"]
    lines = [f"📊 **Who's on tonight's H2 picks?** ({day})", "React with the number of every pick you played:"]
    lines += [f"{em[i]} {r.get('sport')} · {r.get('pick')}" for i, r in enumerate(top)]
    lines.append("✅ = I tailed the whole card · ❌ = sat out tonight")
    return "\n".join(lines)


# --------------------------------------------------------------------------- 5 judgment
def judgment_options(guide: Sequence[Dict], decisions: Dict[str, Dict], paused: Dict[str, Dict],
                     half: Optional[Dict[str, Dict]] = None) -> List[Dict]:
    import market_guide as MG
    out = []
    for g in guide or []:
        sp, mk = g.get("sport"), g.get("market")
        k = f"{sp}|{mk}"
        held = (decisions.get(f"pause|{sp}|{mk}") or {}).get("decision") == "override"   # losing, held on the close
        if k in paused or (g.get("status") == MG.PASS and not held):
            continue
        roi, n = g.get("roi"), int(g.get("n") or 0)
        moved = g.get("moved") or 0
        beat = (g.get("beat") or 0) / moved if moved else None
        near = roi is not None and roi <= MG.PASS_ROI + NEAR_PAUSE and n >= MG.PASS_N - 10
        if not (held or near):
            continue
        rec = f"{g.get('w', 0)}–{g.get('l', 0)}, {roi:+.1%} a pick over {n}" if roi is not None else f"{n} picks"
        rec += f", beat the close {beat:.0%}" if beat is not None else ""
        out.append({"id": f"judgment|{sp}|{mk}", "section": "judgment", "title": f"{sp} {mk}: " + ("losing, but held on the close" if held
                                                                         else "close to the pause line"),
                    "why": f"{rec} (45 days). " + ("The conductor held it because it still beats the close — "
                                                    "losing on results, winning on price."
                                                    if held else f"⛔ Pass starts at {MG.PASS_N}+ picks and "
                                                    f"{MG.PASS_ROI:.0%} a pick."),
                    "choices": [{"key": "pause", "label": "Pause it now", "sport": sp, "market": mk},
                                {"key": "test", "label": "Keep testing (the conductor's call)"},
                                {"key": "half", "label": "Keep it, half stakes only"}],
                    "default": "half" if k in (half or {}) else "test"})
        if k in (half or {}):
            out[-1]["why"] += f" You've kept it at half stakes since {half[k]['since']}."
    return out


# --------------------------------------------------------------------------- answers
def load(day: str, get=None) -> Dict[str, Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return dict(get(KEY.format(day=day), None) or {})
    except Exception:                                           # noqa: BLE001
        return {}


def answer(day: str, opt: Dict, choice: Dict, get=None, save=None, now: Optional[datetime] = None) -> bool:
    """Keeps his answer. A 'Pause it now' on a judgment call pauses the market through Morning orders' switch."""
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    cur = dict(get(KEY.format(day=day), None) or {})
    cur[opt["id"]] = {"choice": choice.get("key"), "label": choice.get("label"),
                      "at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")}
    ok = bool(save(KEY.format(day=day), cur))
    if opt.get("section") == "judgment" and choice.get("key") in ("half", "test", "pause"):
        h = dict(get(HALF_KEY, None) or {})                     # Dec 1: half stakes is a standing choice
        mk = opt["id"].split("|", 1)[1]
        if choice["key"] == "half":
            h[mk] = {"since": (h.get(mk) or {}).get("since") or day}
        else:
            h.pop(mk, None)
        ok = bool(save(HALF_KEY, h)) and ok
    if opt.get("section") == "judgment" and choice.get("key") == "pause":
        import shutoff as SO
        p = dict(get(SO.OWNER_KEY, None) or {})
        p[f"{choice['sport']}|{choice['market']}"] = {"since": day, "why": "paused from Options for you"}
        ok = bool(save(SO.OWNER_KEY, p)) and ok
        SO._CACHE.pop("owner", None)
    return ok


def half_markets(get=None) -> Dict[str, Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return dict(get(HALF_KEY, None) or {})
    except Exception:                                           # noqa: BLE001
        return {}


def counts(opts: Sequence[Dict], answers: Dict[str, Dict]) -> Dict[str, int]:
    out = {s: 0 for s in SECTIONS}
    for o in opts:
        if o["id"] not in answers:
            out[o["section"]] += 1
    return out


def checkin_lines(day: str, get=None) -> List[str]:
    """The morning check-in's lines (research/morning_checkin.py). Model picks only: side bets and judgment calls --
    nothing from the Bet Log or his book accounts (the check-in can land in a public log)."""
    from datetime import date as _date
    import market_guide as MG
    import orders as OR
    import pocket_sgp as PS
    import shutoff as SO
    out = []
    rows = []
    for sp in PS.SPORTS:
        try:
            rows += PS.ladder(sp, day, get)
        except Exception:                                       # noqa: BLE001
            pass
    b = PS.board(rows) if rows else {"singles": [], "parlays": []}
    if b["singles"] or b["parlays"]:
        out.append(f"🎰 Side bets: {len(b['singles'])} long-shot singles, {len(b['parlays'])} same-game parlays")
        for t in b["parlays"][:1]:
            out.append(f"   best parlay: {t.get('game')} — {len(t['legs'])} legs, worth it at {t['fair_american']:+d}+")
        for r in b["singles"][:2]:
            out.append(f"   single: {r.get('pick')} {float(r['Price']):+.0f} (honest {float(r['Honest chance']):.0%})")
    else:
        out.append("🎰 Side bets: none yet — the long-shot scan prices the ladders through the day")
    try:
        g = MG.guide(_date.fromisoformat(day), is_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))
        j = judgment_options(g, OR.load(day, get=get), SO.owner_paused(get), half_markets(get))
        if j:
            out.append(f"🤔 Your call: {len(j)} — " + "; ".join(o["title"] for o in j[:3]))
    except Exception:                                           # noqa: BLE001
        pass
    out.append("   → Owner Office → 📥 Options for you (bets with the best price at your books, side bets, books)")
    return out
