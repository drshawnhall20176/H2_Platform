"""
Long Shots (Nov 10) — alternate-line value: the books' price on "8+ assists", "30+ points"... vs the model's HONEST
chance of it. Owner request after Jeremiah Fears' 8+ assists hit at +1500 (the model had projected 6.0 vs a 4.5 line).
Logic and the tail-honesty table: long_shots.py. NBA, (Nov 12) NFL and (Nov 14) NHL and college football -- the sports the tail and price tests cover.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime

import json

import pandas as pd
import pytz
import streamlit as st

import best_bets_data as BBD
import components as C
import log_ui as LU
import long_shots as LS
import odds_api as O
import props_engine as PE
import sports

_active = sports.active()
C.base_css()
C.page_header("💎", "Long Shots", "Alternate lines (8+ assists, 100+ rush yards…) where the book's price is longer than the "
                                 "model's honest chance — the Fears-at-+1500 kind of bet, found before the game starts.")
# Nov 30 (owner: "for Long shots, how come I cannot choose all sports?"): All sports shows tonight's long shots from every
# sport's scan in one list; the ticket and the game-by-game ladder still need one sport (their markets differ by sport).
import sport_scope as _SCP
import long_shots_scan as _LSS_ALL
_scope = _SCP.current()


@st.cache_data(ttl=3 * 3600, show_spinner="Reading the long shots' record…", max_entries=4)
def _ls_record(day, sports_):
    return _LSS_ALL.record(day, sports_, days=C.since_days(day))     # Dec 8 (QC): total, like every record


try:                                                            # Dec 5 (owner): the total record and yesterday's
    _rec_sports = tuple(k for k in _LSS_ALL.SPORTS if _scope == _SCP.ALL or
                        (_scope == _SCP.MANY and k in _SCP.many()) or k == _active.key)
    if _rec_sports:
        _lr = _ls_record(datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d"), _rec_sports)
        C.record_pair(_lr["total"], _lr["yday"], total_label=f"Top long shots ({C.since_label()})",
                      total_help="The lead long shots this page showed each night (up to 4 per sport), one unit each "
                                 "at the price shown, graded from the box scores")
except Exception:                                               # noqa: BLE001
    pass
if _scope in (_SCP.ALL, _SCP.MANY):
    _want = [k for k in _LSS_ALL.SPORTS if _scope == _SCP.ALL or k in _SCP.many()]
    _today_s = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    st.info(LS.RECORD_NOTE)
    _leads, _rows_all, _items_all = [], [], []
    for _k in _want:
        try:
            _sv = _LSS_ALL.load(_k, _today_s)
        except Exception:                                       # noqa: BLE001
            _sv = None
        _leads += [dict(c, sport=_k) for c in _LSS_ALL.lead_cards(_sv)]
        for _r, _it in zip(_LSS_ALL.all_rows(_sv), _LSS_ALL.value_rows(_sv)):
            _rows_all.append({"Sport": _k, **_r})
            _items_all.append(dict(_it, sport=_k))
    _leads.sort(key=lambda c: -(c.get("chance") or 0))
    C.section_header("💎", "Tonight's top long shots — every sport",
                     "The most likely long shots still worth their price, from each sport's latest scan.")
    if _leads:
        _show = _leads[:4]
        for _col, _c in zip(st.columns(len(_show)), _show):
            with _col.container(border=True):
                st.markdown(f"**{_c['pick']}**  \n{_c['sport']}")
                st.metric("Price", "—" if _c["price"] is None else f"{float(_c['price']):+.0f}",
                          label_visibility="collapsed")
                st.caption(("—" if _c["chance"] is None else f"Honest chance {_c['chance']:.0%}")
                           + ("" if _c["book"] is None else f" · book says {_c['book']:.0%}")
                           + f"  \n{_c['game']}" + (f" · {_c['time']}" if _c["time"] else ""))
                st.caption(_c["note"])
                if _c.get("Player") and st.button("Player card →", key=f"ls_all_card_{_c['sport']}_{_c['Player']}",
                                                  width="stretch"):   # Nov 30 (owner): open his card
                    import card_links as _CLc
                    _CLc.open_player_named(_c["sport"])(_c)
    else:
        st.info("Nothing on today's scans is worth its price once the long shots' own record is counted — the honest "
                "answer most nights.")
    if _rows_all:
        import card_links as _CLA
        with st.expander(f"All {len(_rows_all)} value long shots from today's scans ({', '.join(_want)})"):
            _CLA.table(pd.DataFrame(_rows_all), key="ls_all_sports", items=_items_all,
                       open_fn=lambda it: _CLA.open_player_named(it["sport"])(it), hide_index=True, width="stretch",
                       caption="Tick the box at the left of a row to open the player's card.", column_config={
                           "Price": st.column_config.NumberColumn(format="%+d"),
                           "Honest chance": st.column_config.NumberColumn(format="percent"),
                           "Book says": st.column_config.NumberColumn(format="percent"),
                           "EV per $1": st.column_config.NumberColumn(format="%+.2f")})
    st.caption("Pick one sport in the sidebar for its long-shot ticket, a past night's results and every rung for one "
               "game — those depend on the sport's own markets.")
    st.stop()
if not sports.require_sport(["NBA", "NFL", "NHL", "NCAAF"], "Long Shots"):
    st.stop()
SPORT = _active.key if _active.key in LS.SPORTS else "NBA"
ALTS = LS.SPORTS[SPORT]["alt"]                                  # this sport's alternate markets -> main markets
START = {"NFL": "kickoff", "NCAAF": "kickoff", "NHL": "puck drop"}.get(SPORT, "tip-off")
# The markets whose value lines have held up: Nov 30, the scan's own live record (long_shots_scan.TESTED) -- NBA
# Assists (-17% over 542 rungs) and NHL Goals (-48%) lost on it, so they no longer carry "🃏 Bet"
BEST = {"NBA": (), "NFL": ("Rush Yards",), "NHL": (), "NCAAF": ("Rush Yards",)}[SPORT]
WARN = {   # Nov 30: the scan's own live record, Nov 1-29 (graded from box scores, one unit a rung at the price shown)
    "NBA": "**Watch list, not a bet list.** Live record, Nov 1–29: the value rungs the scan found returned **−35%** "
           "(3,080 rungs). Assists, the best market in the early test, lost **−17%** live (542 rungs); the combo "
           "markets (Pts+Reb, Pts+Ast, Pts+Reb+Ast) lost about half their stakes. No NBA market has held up, so "
           "nothing here is marked a bet. Keep stakes to a dollar or two if you play them at all.",
    "NFL": "**Watch list, not a bet list.** Live record, Nov 1–29: the value rungs returned **−35%** (1,229 rungs) — "
           "Pass Yards **−61%**, Receiving Yards −40%. **The one exception: Rush Yards, +21% over 219 rungs** — mostly "
           "a few big hits (one at +2600), so promising, not proven. Keep stakes to a few dollars.",
    "NHL": "**Watch list, not a bet list.** Live record, Nov 1–29: the value rungs returned **−26%** (1,675 rungs); "
           "Saves −55%, Goals −48%, Shots on Goal −25%. No NHL market has held up, so nothing here is marked a bet.",
    "NCAAF": "**Watch list, not a bet list.** Live record, Nov 1–29: the value rungs returned **−4%** (580 rungs) — "
             "the closest to even on this page. **Rush Yards** about even (298 rungs), Receiving Yards −8% (264). "
             "Promising, not proven; the season is down to the bowls. Keep stakes to a few dollars.",
}[SPORT]



@st.cache_data(ttl=1800, show_spinner=False)
def _lead(r):
    """Nov 24 (owner: every table like NCAAMB's): League and Bet? lead every long-shot table. 🃏 Bet = a market whose
    long-shot value lines have made money in testing (BEST); everything else is Info only."""
    mk = r.get("Market") or ""
    if not mk and r.get("Bet"):
        mk = next((m for m in BEST if m in str(r.get("Bet"))), "")
    return {"League": SPORT, "Bet?": "🃏 Bet" if mk in BEST else "Info only"}


def _past_night(sport_key, day_s):
    import model_store as MS
    import postgame as PG
    snaps = MS.load_snapshots(sport_key, [day_s])
    if not snaps:
        return [], {}
    res = PG.fetch_results(sport_key, day_s, sorted({(s["team"], s["opp"]) for s in snaps}))
    try:
        _rows, meta = sports.get(sport_key).engine.build_slate(day_s)
    except Exception:                                           # noqa: BLE001
        meta = []
    return PG.grade(snaps, res), {m["label"]: m for m in meta or []}


def _historical_alts(g, bk):
    """That night's alternate prices from the Odds API history (paid plans only; 10 credits per market)."""
    import book_menu as BM
    import position_lines as PL
    noon = eastern.localize(datetime.combine(day, datetime.min.time()).replace(hour=12))
    evs, _h = O.fetch_historical_events(api_key, noon.astimezone(pytz.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                        sport=_active.odds_sport_key)
    evs = evs.get("data") if isinstance(evs, dict) else evs
    ev = PL.match_event(evs or [], g.get("home_name"), g.get("away_name"))
    if not ev:
        return {"error": "The Odds API history has no event for this game."}
    quotes, left = [], None
    for mk in ALTS:
        try:
            js, hdr = O.fetch_historical_event_props(ev["id"], api_key, [mk], ev.get("commence_time"),
                                                     sport=_active.odds_sport_key)
        except O.OddsAPIError as exc:
            if "401" in str(exc) or "403" in str(exc):
                return {"error": "Past prices need a paid Odds API plan (the history endpoint refused this key)."}
            continue
        left = hdr.get("remaining") or left
        quotes += BM.parse_menu_event((js or {}).get("data") or {}, bk or O.DEFAULT_BOOK)
    try:
        import model_store as MS
        MS.save_odds(_active.key, date_str, g.get("home_name") or "", g.get("away_name") or "", ALT_ARCHIVE,
                     {"offers": quotes}, None)
    except Exception:                                           # noqa: BLE001
        pass
    return {"quotes": quotes, "remaining": left}


def _look_back():
    with st.spinner("Loading that night's model reads and box scores…"):
        graded, meta = _past_night(_active.key, date_str)
    if not graded:
        st.info("No saved model reads for this date. They're kept whenever a props page (Best Bets, Edge Board, "
                "Position Matchups, Long Shots…) is opened before the game starts.")
        return
    labels = sorted({s.get("game") for s in graded if s.get("game")})
    pick = st.selectbox("Game", ["All games"] + labels, key="longshots_past_game")
    rows_in = graded if pick == "All games" else [s for s in graded if s.get("game") == pick]
    quotes = []
    if pick != "All games":
        import model_store as MS
        g = meta.get(pick) or {}
        saved = MS.load_odds(_active.key, date_str, g.get("home_name") or "", g.get("away_name") or "", ALT_ARCHIVE)
        if saved and saved.get("offers"):
            quotes = saved["offers"]
            st.caption("Alternate prices: saved from when they were loaded before the game starts.")
        elif api_key and g and st.button(f"📈 Load that night's alternate prices (~{10 * len(ALTS)} credits, "
                                         "paid Odds API plan only)", key="ls_hist"):
            with st.spinner("Asking the Odds API history…"):
                got = _historical_alts(g, book)
            if got.get("error"):
                st.warning(got["error"])
            else:
                quotes = got["quotes"]
                if got.get("remaining"):
                    st.caption(f"Odds API credits left: {got['remaining']}")
    rows = LS.lookback(rows_in, quotes, PE.norm_name, sport=SPORT)
    if not rows:
        st.info("No rungs to show for this pick.")
        return
    summ = LS.night_summary(rows)
    if summ["rungs"]:
        st.markdown(f"**{summ['hits']} of {summ['rungs']} rungs hit** — the honest chances expected about "
                    f"**{summ['expected']:.0f}**. Close means the chances were fair that night; one night is noisy.")
    else:
        st.caption("Box scores aren't final yet for this pick.")
    C.hit_miss_breakdown(rows, "Hit", "Honest chance", key="ls_past_hm", title="Rungs that hit and missed")
    show = C.show_filter(rows, "Hit", key="ls_past_show")      # Nov 19: all / only the hits / only the misses
    cols = ["Game", "Player", "Bet", "Hit", "Actual", "Honest chance", "Fair price", "Price", "EV per $1",
            "Projection", "Main line"]                          # Nov 29 (owner): the game on the left
    if not any(r["Price"] for r in show):
        cols = [c for c in cols if c not in ("Price", "EV per $1")]
    _cl.auto_table(pd.DataFrame([{**_lead(r), **{c: r[c] for c in cols}} for r in show]), hide_index=True, width="stretch",
                 column_config={"Honest chance": st.column_config.NumberColumn(format="percent"),
                                "Fair price": st.column_config.NumberColumn(format="%+d", help=(
                                    "The price that would be a fair bet at the honest chance — a book paying more "
                                    "than this was a value bet")),
                                "Price": st.column_config.NumberColumn(format="%+d"),
                                "EV per $1": st.column_config.NumberColumn(format="%+.2f"),
                                "Projection": st.column_config.NumberColumn(format="%.1f")})
    st.caption("Each rung above the book's main line, priced from what the model said before the game starts (its saved "
               "projection and main-line chance; the spread is re-fitted, so it's close to the live page, not "
               "identical). **Fair price**: if the book paid more than this, it was a value bet. Hits at long fair "
               "prices are the outliers — a good long shot still misses most nights, so judge it over many.")

st.warning(WARN)
eastern = pytz.timezone("US/Eastern")
today = datetime.now(eastern).date()
day = st.date_input("Date", value=today, max_value=today, key="longshots_date",
                    help="Today: tonight's alternate lines and their value. A past date: what the model's honest "
                         "chances were for each rung above the main line, and what actually happened.")
date_str = day.strftime("%Y-%m-%d")
api_key = BBD.get_odds_api_key()
book = BBD.render_book_selector(key_prefix="longshots", date_str=date_str)
ALT_ARCHIVE = ["long_shots_alt"]


def _archive(g, quotes, kickoff):
    """Keep tonight's alternate prices so a look back at this date shows them for free."""
    try:
        import model_store as MS
        MS.save_odds(_active.key, date_str, g.get("home_name") or "", g.get("away_name") or "", ALT_ARCHIVE,
                     {"offers": quotes}, kickoff)
    except Exception:                                           # noqa: BLE001
        pass


if day < today:
    _look_back()
    st.stop()

# Nov 16: lead with the day's scan (long_shots_scan.py runs a few times a day and saves it: no credits to show it),
# so the page opens on tonight's long shots instead of a game picker and a load button.
import long_shots_scan as _LSS


@st.cache_data(ttl=600, show_spinner=False)
def _scan(sport_key, d):
    return _LSS.load(sport_key, d)


_saved = _scan(SPORT, date_str)


# Nov 28 (owner, after a 4-leg assists ticket built by hand from this scan for a Discord post: "is that a rule or
# something that can generate a view that is separate from the normal long shots?") -- the day's long-shot ticket
@st.cache_data(ttl=600, show_spinner=False)
def _ticket_history(sport_key, d):
    import longshot_ticket as _LT
    return _LT.history(sport_key, datetime.strptime(d, "%Y-%m-%d").date(), days=60)


def _started(r) -> bool:
    """Has this row's game started? From its start time ("4:25 PM", ET, today's slate)."""
    try:
        t = datetime.strptime(str(r.get("time") or "").strip(), "%I:%M %p")
    except ValueError:
        return False
    now = datetime.now(eastern)
    return now >= now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)


@st.cache_data(ttl=300, show_spinner=False, max_entries=8)
def _graded_legs(sport_key, day, legs_json):
    """The ticket's legs with "Hit" / "Actual" from the final box scores (pending legs stay open), five minutes."""
    import long_shots_scan as _LS2
    return _LS2.grade_saved([json.loads(x) for x in legs_json], sport_key, day)


def _ticket_section():
    import longshot_ticket as _LT
    if SPORT not in _LT.SPORTS:
        return
    t = _LT.saved(SPORT, date_str)
    fixed = bool(t)
    if not t:
        t = _LT.build((_saved or {}).get("rows") or [])
    C.section_header("🎟️", f"Tonight's {SPORT} long-shot ticket",
                     "A few legs from the scan below, one per game, tested markets only — the model's best shot at a "
                     "big ticket, with the odds both ways.")
    if not t:
        st.info(f"No ticket yet — it needs at least {_LT.MIN_LEGS} games with a value long shot in a tested market "
                "where the model and the book agree on the player's normal night.")
        return
    legs = t.get("legs") or []
    # Nov 29 (owner: the 1 PM legs still showing at 4:25 with no result): each leg's result as its game finishes
    if fixed and any(_started(l) for l in legs) and not t.get("result"):
        try:
            legs = _graded_legs(SPORT, date_str, tuple(json.dumps(l, sort_keys=True, default=str) for l in legs))
        except Exception:                                       # noqa: BLE001
            pass
    outs = _LT.absences(SPORT, legs)
    now_out = {r.get("Player") for r in legs} - {r.get("Player") for r in (_saved or {}).get("rows") or []}
    for col, leg in zip(st.columns(len(legs)), legs):
        with col.container(border=True):
            st.markdown(f"**{leg.get('pick')}**")
            st.metric("Price", f"{float(leg['Price']):+.0f}", label_visibility="collapsed")
            st.caption(f"Model {leg['Honest chance']:.0%} · book {leg['Book says']:.0%}  \n{leg.get('game')}"
                       + (f" · {leg.get('time')}" if leg.get("time") else ""))
            o = outs.get(leg.get("game") or "")
            if o:
                st.caption("🩹 Out tonight in this game: " + ", ".join(o))
            if leg.get("Player") in now_out:
                st.warning("Ruled out since the ticket was set — the leg is void at most books.")
            if leg.get("Hit"):
                st.caption(f"Result: {leg['Hit']} ({leg.get('Actual'):g})" if isinstance(leg.get("Actual"), (int, float))
                           else f"Result: {leg['Hit']}")
            elif _started(leg):
                st.caption("🔒 Under way — result when it's final")
    m1, m2, m3 = st.columns(3)
    m1.metric("Ticket pays", f"{t['american']:+,d}")
    m2.metric("Model's chance", _LT.one_in(t["model_p"]))
    m3.metric("Price's chance", _LT.one_in(t["book_p"]))
    b = t.get("bigger")
    if b:
        st.caption(f"💥 Bigger payout: swap **{b['from']}** for **{b['to'].get('pick')}** "
                   f"({float(b['to']['Price']):+.0f}, model {b['to']['Honest chance']:.0%}) — the ticket pays "
                   f"{b['american']:+,d}, model {_LT.one_in(b['model_p'])}.")
    st.caption(("Set at the day's first scan" + (f" ({t.get('at', '')[11:16]} UTC)" if t.get("at") else "")
                + " and kept for the record. " if fixed else "From the latest scan — it's kept once the scan job saves it. ")
               + "Tickets set before Nov 30 used chances that ran about twice the real hit rate — read their odds as a "
                 "ceiling. Most nights "
                 "a ticket like this loses: small stakes.")
    with st.expander("📋 Copy for Discord"):
        st.code(_LT.discord_post(t, SPORT, outs), language=None)
    # Nov 29 (owner: "as games complete, the long shot ticket should update to reflect selections from games not yet
    # started"): the record keeps the day's first ticket; once some of its games have started, a fresh ticket from the
    # games still to play, built the same way from the latest scan
    if fixed and any(_started(l) for l in legs):
        later = [r for r in (_saved or {}).get("rows") or [] if not _started(r)]
        t2 = _LT.build(later)
        st.markdown("#### 🎟️ Still to play — a ticket from the games that haven't started")
        if not t2:
            n_games = len({r.get("game") for r in later if r.get("game")})
            st.caption(f"Not enough games left: a ticket needs {_LT.MIN_LEGS} games with a value long shot in a "
                       f"tested market, and {n_games} game{'s' if n_games != 1 else ''} still to play "
                       f"{'has' if n_games == 1 else 'have'} any long shot at all.")
        else:
            for col, leg in zip(st.columns(len(t2["legs"])), t2["legs"]):
                with col.container(border=True):
                    st.markdown(f"**{leg.get('pick')}**")
                    st.metric("Price", f"{float(leg['Price']):+.0f}", label_visibility="collapsed")
                    st.caption(f"Model {leg['Honest chance']:.0%} · book {leg['Book says']:.0%}  \n{leg.get('game')}"
                               + (f" · {leg.get('time')}" if leg.get("time") else ""))
            st.caption(f"Pays {t2['american']:+,d} · model {_LT.one_in(t2['model_p'])} · price {_LT.one_in(t2['book_p'])}. "
                       "From the latest scan; the record above stays the day's first ticket.")
    hist = [h for h in _ticket_history(SPORT, date_str) if h.get("day") != date_str]
    rec = _LT.record(hist)
    if rec["n"]:
        st.caption(f"📒 Paper record (graded from box scores): {rec['won']} of {rec['n']} tickets hit "
                   f"({rec['units']:+.1f} units at one a ticket) · the legs as singles: {rec['legs_hit']} of "
                   f"{rec['legs']} hit (the model expected {rec['legs_expected']:.1f}), {rec['singles_units']:+.1f} "
                   "units. Tickets this long hit a few times a year at best; the legs are where the edge shows. "
                   "Tracking — not a proven rule.")
    else:
        st.caption("📒 Paper record: starts with today's ticket — each one is graded from the box scores when its "
                   "games end. Backtest (Oct 30 – Nov 27, the same rules on saved scans): NBA 0 of 12 tickets — "
                   "expected at 1-in-100s-to-1,000s odds — but the legs hit 10 of 43 (model expected 8.9) and made "
                   "+69% a bet as singles; NFL 0 of 3 (legs +9%), college 0 of 3 (legs 0 of 11). "
                   "Tracking — not a proven rule.")


try:
    _ticket_section()
except Exception:                                               # noqa: BLE001 -- the ticket never blanks the page
    pass
st.divider()
_cards = _LSS.lead_cards(_saved)
C.section_header("💎", f"Tonight's top {SPORT} long shots",
                 "From today's scan of every game: the most likely long shots still worth their price.")
st.info(LS.RECORD_NOTE)                                         # Nov 30 (owner): how they've actually done
if _cards:
    for _col, _c in zip(st.columns(len(_cards)), _cards):
        with _col.container(border=True):
            st.markdown(f"**{_c['pick']}**")
            st.metric("Price", "—" if _c["price"] is None else f"{float(_c['price']):+.0f}", label_visibility="collapsed")
            st.caption(("—" if _c["chance"] is None else f"Honest chance {_c['chance']:.0%}")
                       + ("" if _c["book"] is None else f" · book says {_c['book']:.0%}")
                       + f"  \n{_c['game']}" + (f" · {_c['time']}" if _c["time"] else ""))
            st.caption(_c["note"])
            if _c.get("Player") and st.button("Player card →", key=f"ls_card_{SPORT}_{_c['Player']}",
                                              width="stretch"):       # Nov 30 (owner): open his card
                import card_links as _CLc
                _CLc.open_player_named(SPORT)(_c)
    try:
        _asof = datetime.fromisoformat(_saved["at"]).astimezone(eastern).strftime("%-I:%M %p")
    except (KeyError, TypeError, ValueError):
        _asof = ""
    _all = _LSS.all_rows(_saved)
    with st.expander(f"All {len(_all)} value long shots from today's scan"
                     + (f" ({_saved.get('games', 0)} games)" if _saved.get("games") else "")):
        import card_links as _CL                                # Nov 25: a row opens the player card
        _items_all = _LSS.value_rows(_saved)
        _grade = LU.coach_grader(date_str)                      # Nov 29 (owner): My Coach's call on each one
        _CL.table(pd.DataFrame([{**_lead(r), **({"Coach": _grade(it)} if _grade else {}), **r}
                                for r, it in zip(_all, _items_all)]), key=f"ls_all_{SPORT}",
                  items=_items_all,
                  open_fn=_CL.open_player_named(SPORT), hide_index=True, width="stretch",
                  caption="Tick the box at the left of a row to open the player's card — his alt lines are on it too.", column_config={
            "Price": st.column_config.NumberColumn(format="%+d"),
            "Honest chance": st.column_config.NumberColumn(format="percent"),
            "Book says": st.column_config.NumberColumn(format="percent"),
            "EV per $1": st.column_config.NumberColumn(format="%+.2f")})
    st.caption((f"Prices as of {_asof} ET. " if _asof else "")
               + "Most long shots lose: these are tail outcomes on a normal night, priced a little longer than the "
                 "honest chance. Flat stakes of a few dollars, never two of the same player in one parlay.")
elif _saved and _saved.get("rows"):
    st.info("Nothing on today's scan is worth its price once the long shots' own record is counted. That's the honest "
            "answer most nights — pick a game below to see every rung.")
else:
    st.info("No long-shot scan for today yet. It runs a few times a day once the books post alternate lines; "
            "until then, pick a game below.")
st.divider()
C.section_header("🔎", "Dig into one game", "Every rung for one game at your book.")

if not api_key:
    st.info("Needs the Odds API key (ODDS_API_KEY) — alternate lines come from the books.")
    st.stop()


@st.cache_data(ttl=900, show_spinner=False)
def _slate(sport_key, day, bk):
    rows, meta = sports.get(sport_key).engine.build_slate(day)
    offers = BBD.fetch_generic_offers(sport_key, day, api_key)
    reads = BBD.slate_reads_for(sport_key, day, meta, offers, bk) or {}
    return meta, reads


with st.spinner("Loading tonight's model reads…"):
    meta, reads = _slate(_active.key, date_str, book)
if not meta or not reads:
    st.info(f"No {SPORT} games with posted player lines yet today.")
    st.stop()

games = {m["label"]: m for m in meta}
pick = st.selectbox("Game", list(games.keys()), key="longshots_game")
g = games.get(pick) or next(iter(games.values()))
store = st.session_state.setdefault("longshots_quotes", {})
if not C.is_owner() and g["label"] not in store:
    # Nov 14: the public build never spends Odds API credits here -- it reads the alternate prices the scheduled
    # long-shot scan (long_shots_scan.py) archived for this game today
    try:
        import model_store as MS
        _sv = MS.load_odds(_active.key, date_str, g.get("home_name") or "", g.get("away_name") or "", ALT_ARCHIVE)
    except Exception:                                           # noqa: BLE001
        _sv = None
    if _sv and _sv.get("offers"):
        store[g["label"]] = {"quotes": _sv["offers"], "remaining": None, "unavailable": []}
    else:
        st.info("Today's alternate lines for this game haven't been scanned yet — the scan runs a few times a day.")
        st.stop()
if C.is_owner() and st.button(f"📈 Load alternate lines for {g['label']}  (~{len(ALTS)} Odds API credits)", key="ls_load"):
    try:
        import book_menu as BM
        import position_lines as PL
        ev = PL.match_event(O.fetch_events_all(api_key, sport=_active.odds_sport_key), g["home_name"], g["away_name"])
        if not ev:
            store[g["label"]] = {"error": "The books haven't posted this game yet."}
        else:
            res = BM.fetch_menu(api_key, _active.odds_sport_key, [ev["id"]], list(ALTS), book or O.DEFAULT_BOOK,
                                feed_by_event={ev["id"]: ev.get("_feed") or _active.odds_sport_key})
            store[g["label"]] = {"quotes": res.get("quotes") or [], "remaining": res.get("remaining"),
                                 "unavailable": res.get("unavailable") or []}
            _archive(g, res.get("quotes") or [], ev.get("commence_time"))
    except Exception as exc:                                    # noqa: BLE001
        store[g["label"]] = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}

got = store.get(g["label"])
if not got:
    st.caption("Press the button to load this game's alternate lines at your selected book.")
    st.stop()
if got.get("error"):
    st.warning(got["error"])
    st.stop()

rows = LS.finder({k: v for k, v in reads.items() if v.get("game") == g["label"]}, got["quotes"], PE.norm_name,
                 PE.prob_over, sport=SPORT)
if got.get("remaining"):
    st.caption(f"Odds API credits left: {got['remaining']}")
value = [r for r in rows if r["EV per $1"] > 0]
st.markdown(f"**{len(value)} rung(s) priced longer than the honest chance** · {len(rows)} checked")
if not rows:
    st.info("No alternate rungs to compare for this game at this book (or the model has no read on these players).")
    st.stop()
mkts = sorted({r["Market"] for r in rows})
only = st.multiselect("Markets", mkts, default=[m for m in mkts if m in BEST] or mkts, key=f"ls_markets_{SPORT}",
                      help=(f"{' and '.join(BEST)} {'is the only' if len(BEST) == 1 else 'are the'} {SPORT} "
                            f"market{'s' if len(BEST) > 1 else ''} whose value lines have held up on the live record."
                            if BEST else f"No {SPORT} long-shot market has held up on the live record yet."))
rows = [r for r in rows if r["Market"] in only] if only else rows
value = [r for r in rows if r["EV per $1"] > 0]
show = value or rows[:15]
# Nov 29 (owner): the game on the left like the other tables, My Coach's call on each rung, and a row opens the
# player card (ticking used to log it) -- logging is the box below the table
_grade = LU.coach_grader(date_str)
_t = ""
try:
    _kd = sports.game_dt(g.get("game_date"))
    _t = C.kickoff_label(_kd) if _kd else ""
except Exception:                                               # noqa: BLE001
    _t = ""
df = pd.DataFrame([{**_lead(r), **({"Coach": _grade(r)} if _grade else {}), "Time": _t, "Game": g["label"],
                    **{k: r[k] for k in ("Player", "Bet", "Price", "Book says", "Honest chance", "Model raw", "Edge",
                                         "EV per $1", "Projection", "Main line", "Flags")}} for r in show])
import card_links as _CLd
_CLd.table(df, f"ls_dig_{SPORT}", show, _CLd.open_player_named(SPORT), hide_index=True, width="stretch",
           caption="Tick the box at the left of a row to open the player's card.", column_config={
    "Price": st.column_config.NumberColumn(format="%+d"),
    "Book says": st.column_config.NumberColumn(format="percent"),
    "Honest chance": st.column_config.NumberColumn(format="percent"),
    "Model raw": st.column_config.NumberColumn(format="percent"),
    "Edge": st.column_config.NumberColumn(format="percent"),
    "EV per $1": st.column_config.NumberColumn(format="%+.2f"),
    "Projection": st.column_config.NumberColumn(format="%.1f")})
if C.is_owner():
    with st.expander("📝 Log long shots from this game", expanded=False):
        _lab = [f"{r['Player']} {r['Bet']} {float(r['Price']):+.0f}" for r in show]
        _sel = st.multiselect("Long shots to log", list(range(len(show))), format_func=lambda i: _lab[i],
                              key=f"ls_log_pick_{g['label']}", placeholder="Choose the ones you placed")
        LU.panel([show[i] for i in _sel], "ls_log", date_str, tag="long-shot")
st.caption(C.money_md(
    "**Honest chance** = the model's chance of the rung, corrected by how its long-shot chances have actually landed "
    "(walk-forward test per market: it overstates the middle rungs and understates the longest ones). "
    "**Book says** = the chance the price implies (vig included, so it's a bit high). **EV per $1** = what $1 returns "
    "on average at the honest chance — +1.00 means it should double over many bets. These hit rarely: most nights "
    "a long shot loses, so keep stakes small and flat (a few dollars), never chase. Rows marked *check news* have a "
    "projection far from the book's main line — the book may know about a role or minutes change."))
