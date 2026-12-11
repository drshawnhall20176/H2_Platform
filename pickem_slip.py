"""
pickem_slip.py -- one pick'em entry, built from anywhere on the site and logged in one tap (Nov 29).

Owner, Nov 29: "we struggled a bit yesterday with pickem's ... make sure the game and player cards are integrated fully
into the rest of the system, including pickem suggestions ... a way to better log pickems from the game and player
cards." Until now a pick'em entry was typed into the Bet Log one leg per line (Player | Market | Side | Line | Game),
and the cards never showed the app's line at all.

  * The board: every Pick'em board load keeps the day's app lines (KEY, per app and date) -- the latest read, plus each
    line's FIRST read (what the board suggested before the line moved), for the daily grading.
  * The cards: a player card lists his lines on your pick'em app (the app's number, More/Less, the chance and how far
    it clears the break-even) with an "Add to entry" button.
  * The slip: legs added from the board, the strongest entry or a card, held for the visit (session). It prices the
    entry (pickem.entry_odds) and, on the owner build, logs it: one ticket with every leg carrying player, market,
    side, line, game, date and its OWN sport, so each leg settles itself from the box score and the entry settles from
    its legs -- a Flex entry by how many hit (betlog.flex_settlement), not all-or-nothing.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Sequence

KEY = "pkboard:{app}:{date}"
SLIP = "pk_slip"
MAX_LEGS = 8
SAVE_EVERY = 600                       # seconds between board saves (the board's own lines are cached 10 minutes)
_FIELDS = ("player", "market", "market_key", "side", "app_line", "chance", "basis", "game", "team", "kickoff",
           "sport", "book_line", "needed", "far", "flag", "blocked", "price")
_LAST_SAVE: Dict[str, float] = {}


def _norm(s) -> str:
    return " ".join("".join(ch for ch in str(s or "").lower() if ch.isalnum() or ch == " ").split())


def slim(x: Dict) -> Dict:
    return {k: x.get(k) for k in _FIELDS if x.get(k) is not None}


def leg_key(x: Dict) -> str:
    return f"{x.get('sport')}|{_norm(x.get('player'))}|{x.get('market')}|{x.get('side')}|{x.get('app_line')}"


# --------------------------------------------------------------------------- the day's board (saved)
def save_board(app: str, day: str, legs: Sequence[Dict], now: Optional[float] = None, get: Callable = None,
               put: Callable = None) -> bool:
    """Keep the board: `latest` (every line now) and `first` (each line as first suggested). At most every
    SAVE_EVERY seconds per app and day in this process. True when it saved. Never raises."""
    import time
    now = time.time() if now is None else now
    k = KEY.format(app=app, date=day)
    if now - _LAST_SAVE.get(k, 0.0) < SAVE_EVERY or not legs:
        return False
    try:
        if get is None or put is None:
            import model_store as MS
            get, put = get or MS.get_setting, put or MS.save_setting
        old = get(k, None) or {}
        first = dict(old.get("first") or {})
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for x in legs:
            first.setdefault(leg_key(x), dict(slim(x), at=at))
        put(k, {"app": app, "day": day, "at": at, "latest": [slim(x) for x in legs], "first": first,
                "graded": old.get("graded")})
        _LAST_SAVE[k] = now
        return True
    except Exception:                                           # noqa: BLE001 -- the board never breaks on a save
        return False


def board(app: str, day: str, get: Callable = None) -> Optional[Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return get(KEY.format(app=app, date=day), None)
    except Exception:                                           # noqa: BLE001
        return None


def lines_for(player: str, sport: Optional[str], legs: Sequence[Dict]) -> List[Dict]:
    """This player's lines among `legs` (same sport when given), strongest first."""
    want = _norm(player)
    mine = [x for x in legs or [] if _norm(x.get("player")) == want and (not sport or x.get("sport") == sport)]
    return sorted(mine, key=lambda x: -(float(x.get("chance") or 0) - float(x.get("needed") or 0)))


# --------------------------------------------------------------------------- the slip (this visit)
def _state():
    import streamlit as st
    return st.session_state


def legs(state=None) -> List[Dict]:
    s = _state() if state is None else state
    return list(s.get(SLIP) or [])


def add(x: Dict, app: str, state=None) -> str:
    """Add a leg. Returns "added", "already in", "same game" (warned, still added), or "full"."""
    s = _state() if state is None else state
    cur = list(s.get(SLIP) or [])
    if any(leg_key(y) == leg_key(x) for y in cur):
        return "already in"
    if len(cur) >= MAX_LEGS:
        return "full"
    same = any(y.get("game") and y.get("game") == x.get("game") for y in cur)
    cur.append(dict(slim(x), app=app))
    s[SLIP] = cur
    return "same game" if same else "added"


def remove(i: int, state=None) -> None:
    s = _state() if state is None else state
    cur = list(s.get(SLIP) or [])
    if 0 <= i < len(cur):
        cur.pop(i)
    s[SLIP] = cur


def clear(state=None) -> None:
    s = _state() if state is None else state
    s[SLIP] = []


def american(mult: float) -> int:
    """A pick'em payout multiplier (total returned per $1) as American odds: 6x -> +500, 1.5x -> -200."""
    d = float(mult)
    if d <= 1:
        raise ValueError("a payout under 1x isn't a price")
    return round((d - 1) * 100) if d >= 2 else round(-100 / (d - 1))


def side_word(side: str) -> str:
    return {"More": "Over", "Less": "Under"}.get(side, side or "Over")


def bet_legs(slip: Sequence[Dict], app: str) -> List[Dict]:
    """The slip's legs as Bet Log legs: each with its own sport, game and the board's chance as the model's."""
    return [{"player": x.get("player"), "market": x.get("market"), "side": side_word(x.get("side")),
             "line": x.get("app_line"), "game": x.get("game"), "sport": x.get("sport"),
             "model_prob": round(float(x["chance"]), 4) if x.get("chance") is not None else None,
             "note": f"pk:{app}"} for x in slip]


def prob_to_american(p: float) -> int:
    p = min(max(float(p), 0.01), 0.99)
    return round(-100 * p / (1 - p)) if p >= 0.5 else round(100 * (1 - p) / p)


def coach_items(slip: Sequence[Dict], app: str, n: int) -> List[Dict]:
    """The slip as coach.ticket_check legs: each pick priced at what it needs to break even in this entry (its own
    price on a priced app), so the coach weighs the board's chance against the entry's real bar."""
    import pickem as PK
    cfg = PK.APPS.get(app) or {}
    mult = (cfg.get("power") or {}).get(n)
    floor = PK.breakeven(mult, n) if mult else 0.5
    out = []
    for x in slip:
        need = x.get("needed") if x.get("needed") is not None else floor
        out.append({"sport": x.get("sport"), "market": x.get("market"), "chance": x.get("chance"),
                    "price": prob_to_american(max(float(need), floor)), "use": "?", "game": x.get("game"),
                    "player": x.get("player"), "side": side_word(x.get("side")), "line": x.get("app_line"),
                    "pick": f"{x.get('player')} {x.get('side')} {float(x.get('app_line') or 0):g} {x.get('market')}"})
    return out


def ticket_name(app_name: str, n: int, flex: bool, day: str, boost: bool = False) -> str:
    return f"{app_name} {n}-pick {'Flex' if flex else 'Power'} {day[5:7]}/{day[8:10]}" + (" (boost)" if boost else "")


def log_entry(slip: Sequence[Dict], app: str, app_name: str, stake: float, mult: float, day: str,
              flex_table: Optional[Dict[int, float]] = None, boost: bool = False, log: Callable = None) -> Dict:
    """Write the entry to the Bet Log: a header (stake, payout as American odds, the Flex table when Flex) and one leg
    per pick. Returns betlog.log_parlay_ticket's result."""
    import betlog as B
    if len(slip) < 2:
        raise ValueError("An entry needs at least 2 picks.")
    sports = sorted({x.get("sport") for x in slip if x.get("sport")})
    notes = ",".join(x for x in (f"pickem={app}", B.flex_note(flex_table) if flex_table else None,
                                 "boost" if boost else None) if x)
    name = ticket_name(app_name, len(slip), bool(flex_table), day, boost)
    return (log or B.log_parlay_ticket)(name, bet_legs(slip, app), american(mult), float(stake), day,
                                        sport=sports[0] if len(sports) == 1 else "MULTI", book=app, notes=notes)


# --------------------------------------------------------------------------- drawing
def render_card_lines(player: str, sport: str, key: str) -> None:
    """On a player card: his lines on your pick'em app, each with Add to entry. Quiet when he has none."""
    import streamlit as st
    try:
        import my_books as MB
        import pickem as PK
        app = MB.app()
        day = datetime.now(_et()).strftime("%Y-%m-%d")
        pool = (st.session_state.get("pk_board_legs") or {}).get(app) or (board(app, day) or {}).get("latest") or []
        mine = lines_for(player, sport, pool)
        if not mine:
            return
        name = PK.APPS.get(app, {}).get("name", app)
        st.markdown(f"**🎲 On {name}**")
        for i, x in enumerate(mine[:4]):
            need = x.get("needed")
            edge = float(x.get("chance") or 0) - float(need if need is not None else 0.5)
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"{x['side']} **{float(x['app_line']):g}** {x.get('market') or ''} — "
                        f"**{float(x.get('chance') or 0):.0%}**"
                        + (f" ({edge * 100:+.1f} pts vs its price)" if need is not None else "")
                        + (" · ⚠️ far from the books" if x.get("far") else "")
                        + (f" · {x['flag']}" if x.get("flag") else ""))
            import pick_gate as _PG                             # Dec 2: no Entry button below break-even
            if not _PG.entry_ok(x.get("chance"), need) or x.get("far"):
                c2.caption("below break-even" if not x.get("far") else "far from books")
                continue
            if c2.button("➕ Entry", key=f"{key}_pkadd_{i}", help="Add to your pick'em entry (Pick'em page)"):
                st.toast({"added": "Added to your entry — it's on the Pick'em page.",
                          "already in": "Already in your entry.",
                          "same game": "Added — note: another pick in your entry is from this game.",
                          "full": f"Your entry already has {MAX_LEGS} picks."}[add(x, app)])
        n = len(legs())
        if n:
            st.caption(f"Your entry: {n} pick{'s' if n != 1 else ''} — open **Pick'em** to see the payout and log it.")
    except Exception:                                           # noqa: BLE001 -- the card never breaks on this
        pass


def same_game(slip: Sequence[Dict]) -> List[List[Dict]]:
    """Dec 5 (owner): the legs that share a game, in groups of 2+ -- they tend to win or lose together (one slow game or
    blowout sinks every Over in it), so the entry is riskier than its odds read."""
    by: Dict[str, List[Dict]] = {}
    for x in slip or []:
        g = str(x.get("game") or "").strip()
        if g:
            by.setdefault(g, []).append(x)
    return [v for v in by.values() if len(v) > 1]


def same_game_note(slip: Sequence[Dict]) -> Optional[str]:
    groups = same_game(slip)
    if not groups:
        return None
    parts = [" + ".join(str(x.get("player") or "?") for x in g) + f" ({g[0].get('game')})" for g in groups]
    return ("🔗 **Same game:** " + "; ".join(parts) + ". These picks tend to win or lose together — one bad game "
            "(a blowout, a slow pace, a star sitting) can sink them all, so this entry is riskier than its odds show. "
            "Spreading picks across games is the safer build.")


def _et():
    import pytz
    return pytz.timezone("US/Eastern")


def render_slip(app: str, n_default: Optional[int] = None, key: str = "pks", rerun_scope: str = "app") -> None:
    """The entry slip on the Pick'em page: its picks, the payout, and (owner build) Log this entry."""
    import streamlit as st
    import pickem as PK
    slip = [x for x in legs() if x.get("app") in (None, app)]
    other = [x for x in legs() if x.get("app") not in (None, app)]
    cfg = PK.APPS.get(app) or {}
    st.markdown(f"#### 🧾 Your entry · {cfg.get('name', app)}")
    if other:
        st.caption(f"{len(other)} pick(s) were added for another app and are set aside here.")
    if not slip:
        st.caption("Empty. Add picks with **Use this entry** above, the ➕ list below, or ➕ Entry on a player card.")
        return
    for i, x in enumerate(slip):
        c1, c2 = st.columns([6, 1])
        try:                                                    # Dec 5 (owner): ⏰ check the lineup before tip
            import injury_check as _IC
            _lb = _IC.lineup_badge(x.get("sport"), x.get("player"))
        except Exception:                                       # noqa: BLE001
            _lb = ""
        c1.markdown(f"**{x['player']}** {x['side']} {float(x['app_line']):g} {x.get('market') or ''} — "
                    f"{float(x.get('chance') or 0):.0%} · {x.get('sport') or ''} · {x.get('game') or ''}"
                    + (f"  \n{_lb}" if _lb else ""))
        if c2.button("✖", key=f"{key}_rm_{i}", help="Remove"):
            remove(legs().index(x))
            st.rerun(scope=rerun_scope)
    import card_links as _CLs                                   # Dec 11 (owner): each leg opens its card
    _CLs.list_picker(slip, key=f"{key}_card")
    _sg = same_game_note(slip)                                  # Dec 5 (owner): legs that win or lose together
    if _sg:
        st.warning(_sg)
    n = len(slip)
    power = (cfg.get("power") or {}).get(n)
    flex_t = (cfg.get("flex") or {}).get(n)
    f1, f2, f3 = st.columns(3)
    flex = f1.toggle("Flex", value=False, key=f"{key}_flex", disabled=not flex_t) if flex_t else False
    res = PK.entry_odds(slip, app, flex=flex) if power or flex_t else None
    default_mult = float(max(flex_t.values()) if flex and flex_t else (power or 3.0))
    if res:
        st.markdown(f"All {n} hit: **{res['all']:.1%}** · expected return **{res['ev']:+.0%}** per entry"
                    + (" (Flex pays for most hitting)" if flex else ""))
    elif not power:
        st.caption(f"{cfg.get('name', app)} has no {n}-pick payout table here — enter what your entry screen pays.")
    if f3.button("Clear", key=f"{key}_clear"):
        clear()
        st.rerun(scope=rerun_scope)
    try:
        import components as C
        owner = C.is_owner()
    except Exception:                                           # noqa: BLE001
        owner = False
    if not owner:
        st.caption("Copy these into your app. Logging entries is on the owner build.")
        return
    blocked = False
    try:                                                        # Nov 29: My Coach grades the entry before it's logged
        import betlog as B
        import coach as CO
        import log_ui as LU
        day0 = datetime.now(_et()).strftime("%Y-%m-%d")
        bets = B.list_bets()
        st.caption(CO.day_line(bets, day0))
        chk = CO.ticket_check(coach_items(slip, app, n), "Parlay", 0, 5.0, american(default_mult), bets, day0,
                              tag_records_for=LU._tag_records, pickem=True)
        blocked = LU.show_check(chk, f"{key}_coach")
    except Exception as e:                                      # noqa: BLE001 -- the coach never blocks by failing
        st.caption(f"(Coach check unavailable: {type(e).__name__})")
    if blocked:
        st.caption("Tick the box above to log it anyway.")
        return
    with st.form(f"{key}_log"):
        l1, l2, l3 = st.columns(3)
        stake = l1.number_input("Entry ($)", min_value=0.5, value=5.0, step=0.5)
        mult = l2.number_input("Pays (x, all hit)", min_value=1.01, value=default_mult, step=0.5,
                               help="What your entry screen says it pays if every pick hits, boosts included.")
        boost = l3.checkbox("Boosted", value=mult > default_mult + 1e-9)
        day = st.date_input("Slate date", value=datetime.now(_et()).date())
        if st.form_submit_button("📝 Log this entry", type="primary"):
            table = None
            if flex and flex_t:
                scale = mult / default_mult if default_mult else 1.0      # a boost scales the whole Flex table
                table = {k: round(v * scale, 4) for k, v in flex_t.items()}
            try:
                out = log_entry(slip, app, cfg.get("name", app), stake, mult, day.isoformat(), table, boost)
                st.success(f"Logged “{ticket_name(cfg.get('name', app), n, bool(table), day.isoformat(), boost)}”: "
                           f"{n} picks, ${stake:,.2f} to pay ${stake * mult:,.2f}. Each pick settles from its box "
                           f"score; the entry settles from its picks"
                           + (" by how many hit (Flex)." if table else "."))
                for x in slip:
                    remove(legs().index(x))
                st.session_state["pk_last_logged"] = out.get("header_id")
            except Exception as e:                              # noqa: BLE001
                st.error(f"Not logged: {e}")


# --------------------------------------------------------------------------- grading the board (daily review)
def _teams(game: Optional[str]):
    parts = [p.strip() for p in str(game or "").split("@")]
    return (parts[0], parts[1]) if len(parts) == 2 and all(parts) else None


def grade_lines(lines: Sequence[Dict], day: str, fetch: Callable = None) -> List[Dict]:
    """Each line (as first suggested) with "hit" True/False from the final box score -- or left out while its game
    isn't final, the player isn't in the box, or the market can't be graded. A push (exactly the line) is left out."""
    import postgame as PG
    out = []
    by_sport: Dict[str, List[Dict]] = {}
    for x in lines:
        if x.get("sport") in PG.ESPN and _teams(x.get("game")):
            by_sport.setdefault(x["sport"], []).append(x)
    for sp, xs in by_sport.items():
        games = list(dict.fromkeys(_teams(x["game"]) for x in xs))
        try:
            res = PG.fetch_results(sp, day, games, **({"fetch": fetch} if fetch else {}))
        except Exception:                                       # noqa: BLE001
            continue
        for x in xs:
            box = res.get(_teams(x["game"]))
            if not box or not box.get("final"):
                continue
            import prop_settlement as PSET
            stats = PSET._find_player(box, x["player"])
            if stats is None and PG.FAMILY.get(sp) == "football" and PG.in_plays(box, x["player"]):
                stats = {}
            if stats is None:
                continue
            actual = PG.stat_value(sp, x.get("market") or "", stats)
            if actual is None or float(actual) == float(x["app_line"]):
                continue
            over = float(actual) > float(x["app_line"])
            out.append(dict(x, actual=actual, hit=over if x.get("side") == "More" else not over))
    return out


def app_bar(app: str) -> float:
    """Dec 7: the lowest per-leg break-even across the app's entry sizes (or the house floor) -- the bar the board's
    entry builder holds every leg to. Lines under it are never suggested for an entry, so they aren't "entry-grade"."""
    import pick_gate as PG
    import pickem as PK
    pw = (PK.APPS.get(app) or {}).get("power") or {}
    bes = [PK.breakeven(m, k) for k, m in pw.items() if m]
    return PG.pickem_bar(min(bes) if bes else None, None)


def summarize(graded: Sequence[Dict], bar: Optional[float] = None) -> Dict:
    """{"n", "hits", "avg_chance", "by_basis": {basis: [n, hits, avg chance]}, "cleared": [n, hits]} -- `cleared` = the
    books-checked lines whose chance cleared their own bar (the ones an entry is built from)."""
    def agg(rows):
        n = len(rows)
        return [n, sum(bool(r["hit"]) for r in rows), round(sum(float(r["chance"]) for r in rows) / n, 4) if n else None]
    by = {}
    for r in graded:
        by.setdefault(r.get("basis") or "?", []).append(r)
    # Dec 7 (owner: 5,140-5,043 "entry-grade"): the bar was 50% for apps with no per-leg price, so nearly every line
    # the model leaned on counted. Now the app's own entry bar (app_bar), as the entry builder uses.
    floor = 0.5 if bar is None else float(bar)
    cleared = [r for r in graded if r.get("basis") == "books" and not r.get("far") and not r.get("blocked")
               and float(r["chance"]) >= max(float(r.get("needed") or 0), floor)]
    a = agg(list(graded))
    # Nov 29: each entry-grade line kept compactly ([1/0 hit, break-even chance]) so the Rule scoreboard can score it
    picks = [[1 if r["hit"] else 0, round(float(r["needed"]), 4)] for r in cleared if r.get("needed")]
    return {"n": a[0], "hits": a[1], "avg_chance": a[2], "by_basis": {k: agg(v) for k, v in by.items()},
            "cleared": agg(cleared), "picks": picks, "bar": None if bar is None else round(floor, 4)}


def grade_day(day: str, apps: Optional[Sequence[str]] = None, fetch: Callable = None, get: Callable = None,
              put: Callable = None, redo: bool = False) -> Dict[str, Dict]:
    """Grade each app's saved board for `day` (its lines as first suggested) and store the summary on it. Returns
    {app: summary}. Already graded days are left alone."""
    import pickem as PK
    out = {}
    for app in apps or list(PK.APPS):
        rec = board(app, day, get)
        if not rec or (rec.get("graded") and not (redo and "bar" not in rec["graded"])):
            continue                                            # redo: only summaries from before the Dec 7 bar
        g = grade_lines(list((rec.get("first") or {}).values()), day, fetch)
        if not g:
            continue
        summ = summarize(g, bar=app_bar(app))
        try:
            if put is None:
                import model_store as MS
                put = MS.save_setting
            put(KEY.format(app=app, date=day), dict(rec, graded=summ))
        except Exception:                                       # noqa: BLE001
            pass
        out[app] = summ
    return out


def record(app: str, today, days: int = 30, get: Callable = None) -> Dict:
    """The board's graded record for `app` over the last `days` days (summaries added up)."""
    from datetime import timedelta
    tot = {"days": 0, "n": 0, "hits": 0, "chance_sum": 0.0, "cleared_n": 0, "cleared_hits": 0, "cleared_chance": 0.0}
    if get is None:                                             # Nov 30 (live profile: 2.5 s): just each day's
        try:                                                    # "graded" summary, all days in one query
            import model_store as MS
            keys = {(today - timedelta(days=i)).isoformat(): KEY.format(app=app, date=(today - timedelta(days=i)).isoformat())
                    for i in range(1, days + 1)}
            got = MS.settings_field(list(keys.values()), "graded")
            get = lambda k, d=None: ({"graded": got[k]} if k in got else d)   # noqa: E731
        except Exception:                                       # noqa: BLE001
            get = None
    for i in range(1, days + 1):
        rec = board(app, (today - timedelta(days=i)).isoformat(), get) or {}
        g = rec.get("graded")
        if not g or not g.get("n"):
            continue
        tot["days"] += 1
        tot["n"] += g["n"]
        tot["hits"] += g["hits"]
        tot["chance_sum"] += (g.get("avg_chance") or 0) * g["n"]
        c = g.get("cleared") or [0, 0, None]
        tot["cleared_n"] += c[0]
        tot["cleared_hits"] += c[1]
        tot["cleared_chance"] += (c[2] or 0) * c[0]
    return tot


def regrade(today, days: int = 30, fetch: Callable = None) -> int:
    """Dec 7: re-summarize the last `days` slates graded before the entry bar existed. Returns how many it redid."""
    from datetime import timedelta
    n = 0
    for i in range(1, days + 1):
        n += len(grade_day((today - timedelta(days=i)).isoformat(), fetch=fetch, redo=True))
    return n


def earned(app: str, today, get: Callable = None, min_n: int = 100) -> Dict:
    """Dec 7: has this board's entry-grade record earned its entry? {"ok", "n", "rate", "bar"} over 30 days -- ok only
    with min_n graded lines hitting at or above the app's bar (the honest-labels rule every pick page follows)."""
    rec = record(app, today, get=get)
    n, h, bar = rec["cleared_n"], rec["cleared_hits"], app_bar(app)
    rate = h / n if n else None
    return {"ok": bool(n >= min_n and rate is not None and rate >= bar), "n": n, "rate": rate, "bar": bar}


def wl_pair(app: str, today, days: int = 60, get: Callable = None) -> Dict:
    """Dec 7 (owner: "the pickem section ... do not have the w/l tracking"): the board's lines that were good enough for
    an entry, as a W-L total and yesterday's W-L -- the same two numbers every pick page shows (components.record_pair).
    A miss is a loss; pick'em legs have no price, so no units. Also the average bar those legs needed."""
    from datetime import timedelta
    tot = record(app, today, days=days, get=get)
    yrec = (board(app, (today - timedelta(days=1)).isoformat(), get) or {}).get("graded") or {}
    yc = yrec.get("cleared") or [0, 0, None]
    return {"total": {"w": tot["cleared_hits"], "l": tot["cleared_n"] - tot["cleared_hits"]},
            "yday": {"w": yc[1], "l": yc[0] - yc[1]}, "days": tot["days"]}
