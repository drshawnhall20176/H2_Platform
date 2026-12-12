"""
Today — the customer's front page (Nov 16): the day's picks across every in-season sport, each with its pick type's
own 30-day record. Commercial layout only (the owner's front page is Home).

Reads only what the platform already saved (customer_today.py): no Odds API credits, nothing written, nothing from
anyone's Bet Log.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import components as C
import customer_today as CT
import perf as _PF
import sports
import todays_best as TB

_PF.start()                                                     # Nov 26 (owner: speed is a priority): where the time goes
C.base_css()
_now = datetime.now(pytz.timezone("US/Eastern"))
_today = _now.date()
# Nov 25 (owner): a date selector -- back to see how a day's picks did, forward to what's posted early
PAST_DAYS, AHEAD_DAYS = 30, 7
_lo, _hi = _today - timedelta(days=PAST_DAYS), _today + timedelta(days=AHEAD_DAYS)
st.session_state.setdefault("today_day", _today)
if not (_lo <= st.session_state["today_day"] <= _hi):
    st.session_state["today_day"] = _today


def _shift(n):
    d = st.session_state.get("today_day", _today) + timedelta(days=n)
    st.session_state["today_day"] = min(max(d, _lo), _hi)


def _to_today():
    st.session_state["today_day"] = _today


_sel = st.session_state["today_day"]
_day = _sel.strftime("%Y-%m-%d")
try:                                                            # Nov 30: the page's settings in one query, not 26
    import model_store as _MSp
    _sp = [s_.key for s_ in sports.enabled_sports()]
    _MSp.prefetch_settings(
        [f"brief:{_day}:{k}" for k in ("picks", "morning")] + [f"linemove:{_day}", f"games_on:{_day}", "rules:stages", f"propmoves:{_day}",
                                                               "soccer_slate"]
        + [f"{pfx}:{k}:{_day}" for k in _sp for pfx in ("todays_best", "todays_best_all")]
        + [f"records:lean:{k}" for k in _sp])
except Exception:                                               # noqa: BLE001
    pass
_past = _sel < _today
_when = "Today" if _sel == _today else ("Yesterday" if (_today - _sel).days == 1 else
                                        "Tomorrow" if (_sel - _today).days == 1 else "")
C.hero_banner("🏠", f"{_when + ' · ' if _when else ''}{_sel:%A, %B %-d}",
              "The model's picks for the day across every sport. Each pick shows how that kind of pick has actually "
              "done over the last 30 days." + (" Past days show the picks as they were posted." if _past else ""))
try:                                                            # Dec 8 (QC): the same "How to read this page" fold
    import page_guides as _PGT                                  # every other page has under its header
    _PGT.show(__file__)
except Exception:                                               # noqa: BLE001
    pass
with st.container(horizontal=True, vertical_alignment="center"):     # Nov 25: one row, even on a narrow screen
    st.button("◀", key="today_prev", on_click=_shift, args=(-1,), disabled=_sel <= _lo, help="Previous day")
    st.date_input("Date", key="today_day", min_value=_lo, max_value=_hi, format="MM/DD/YYYY",
                  label_visibility="collapsed", width=150)
    st.button("▶", key="today_next", on_click=_shift, args=(1,), disabled=_sel >= _hi, help="Next day")
    st.button("Today", key="today_back", on_click=_to_today, disabled=_sel == _today)

if _sel == _today:                                              # Dec 1 (owner): today's book promos, as on the classic Today
    try:
        import promos as _PROMO
        for _p in _PROMO.on_today(_today, [s.key for s in sports.enabled_sports() if sports.in_season(s.key)],
                                  banners_only=True):
            _b1, _b2 = st.columns([5, 1])
            _b1.info(f"**{_p['name']}** is on today at {_p['book']} ({', '.join(_p.get('sports') or [])}).", icon="🎁")
            _b2.page_link("views/59_Promotions.py", label="See it →")
    except Exception:                                           # noqa: BLE001 -- a banner never breaks the page
        pass
try:                                                            # Nov 26 (owner: "where do I find the morning report?"); before the slow board load
    import brief_panel as _BPT
    with _PF.timed("Morning brief"):
        _BPT.render()
except Exception:                                               # noqa: BLE001
    pass
live = [s for s in sports.enabled_sports() if sports.in_season(s.key)]
props_sports = [s.key for s in live if s.key in CT.PROPS_SPORTS]


@st.cache_data(ttl=1800, show_spinner=False, max_entries=8)   # Nov 27: the boards are rebuilt hourly
def _load(day, keys, past=False):
    best = TB.collect(day, list(keys), past=past)
    try:
        winners = TB.winner_rows(day, past=past)
    except Exception:                                           # noqa: BLE001
        winners = []
    return best.get("rows") or [], winners


@st.cache_data(ttl=3600, show_spinner=False, max_entries=128)
def _has_games(key, day):
    return CT.has_games(key, day)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=32)
def _games_map(keys, day):
    """Nov 26 (owner: speed): every sport's schedule checked at once, not one after another (~7.5 s cold)."""
    many = getattr(CT, "has_games_many", None)                  # an older loaded module (before a restart)
    return many(keys, day) if many else {k: CT.has_games(k, day) for k in keys}


@st.cache_data(ttl=1800, show_spinner=False, max_entries=4)
def _search_rows(day, keys):
    """Nov 25: every playable pick saved for the day (the player search), not just the top picks."""
    out = []
    for k in keys:
        out += TB.load_all_props(k, day)
    return out


@st.cache_data(ttl=3600, show_spinner=False)   # Nov 27: records move when games are graded
def _tag_recs(sp):
    import pick_records as PR
    return PR.tag_records(sp)


@st.cache_data(ttl=3600, show_spinner=False)
def _lean_recs(lg):
    import pick_records as PR
    f = getattr(PR, "lean_records_fast", None)                  # Nov 27: the hourly job's saved copy
    return f(lg) if f else PR.lean_records(lg)


with _PF.timed("Boards: picks + game lines (TB.collect, winner_rows)"):
    rows, winners = _load(_day, tuple(props_sports), _past)


def _injury_screen(rs):
    """Nov 25 (PropSeason scrub): saved picks re-checked against tonight's injury report -- players ruled out
    since the board was built drop off; questionable ones are flagged on their cards."""
    if _past or not rs:
        return rs
    try:
        import injury_check as IC
        if not IC.live_for(_day):
            return rs
        return IC.screen(rs, lambda r: r.get("sport"), lambda r: r.get("player") or r.get("Player"))
    except Exception:                                           # noqa: BLE001
        return rs


with _PF.timed("Injury report screen"):
    rows = _injury_screen(rows)

# Nov 25 (owner): one sport bar at the top -- "All sports" by default, one sport at a time (it also sets the sidebar's
# sport, so the old "Explore a sport" buttons at the bottom are gone), and several at once only when switched on.
ALL = "ALL"
_bar = [sp.key for sp in sports.selectable_sports(False)]
for _sp in live:                                                # anything in season the selector doesn't list
    if _sp.key not in _bar:
        _bar.append(_sp.key)
# Nov 25 (owner): only sports with games scheduled on the chosen day -- a pick or game on the boards counts, else the
# sport's own schedule is asked (cached an hour)
_with = {r.get("sport") for r in list(rows) + list(winners) if r.get("sport")}
with _PF.timed("Which sports have games (schedules)"):
    _hg = _games_map(tuple(k for k in _bar if k not in _with), _day)
    _bar = [k for k in _bar if k in _with or _hg.get(k) is not False]
if st.session_state.get("today_one") not in (None, ALL) and st.session_state.get("today_one") not in _bar:
    st.session_state["today_one"] = ALL                         # the sport has no games that day
if st.session_state.get("today_sports"):
    st.session_state["today_sports"] = [k for k in st.session_state["today_sports"] if k in _bar]


def _label(k):
    if k == ALL:
        return "🌐 All sports"
    sp = sports.get(k)
    return f"{sp.icon} {k}" + (" · beta" if k in sports.LAB_SPORTS else "")


import sport_scope as _SC                                       # Nov 27: this bar and the sidebar are one choice


def _one_changed():
    _SC.from_single("today_one", ALL)


def _multi_changed():
    _SC.from_multi("today_sports")


def _mode_changed():
    if st.session_state.get("today_multi"):                     # carry the one sport into the multi bar
        one = st.session_state.get("today_one")
        st.session_state["today_sports"] = [one] if one and one != ALL else []
        st.session_state["_today_prev"] = list(st.session_state["today_sports"])
    else:
        sel = list(st.session_state.get("today_sports") or [])
        st.session_state["today_one"] = sel[-1] if len(sel) == 1 else ALL


multi = st.session_state.get("today_multi", False)
if multi:
    _SC.seed_multi("today_sports", _bar)
    picked = st.pills("Sports", _bar, selection_mode="multi", key="today_sports", format_func=_label,
                      on_change=_multi_changed, label_visibility="collapsed") or None
else:
    _SC.seed_single("today_one", [ALL] + _bar, ALL)
    _one = st.pills("Sports", [ALL] + _bar, selection_mode="single", key="today_one",
                    format_func=_label, on_change=_one_changed, label_visibility="collapsed")
    picked = None if (not _one or _one == ALL) else [_one]
# Nov 29 (audit plan 5: on a phone the first pick sat below two screens of controls): on a phone the settings fold away
# and the four counts become one line, so the picks start near the top
try:
    import table_style as _TS_today
    _phone = bool(_TS_today.phone_mode())
except Exception:                                               # noqa: BLE001
    _phone = False
_opts = st.expander("⚙️ Options — sportsbook, sports mix, new pick types", expanded=False) if _phone else st.container()
try:                                                            # Nov 25 (owner): the site-wide book / pick'em app
    import my_books as _MB
    _opts.caption(f"📖 Your sportsbook: **{_MB.book_label()}** · 🎟️ Your pick'em app: **{_MB.app_label()}** — change "
                  "them in the sidebar; every page follows. Cards show the price at the book that posts it (named on "
                  "the card); **All picks** prices the whole board at your book.")
except Exception:                                               # noqa: BLE001
    pass
f1, f2 = _opts.columns(2)
f1.toggle("Show several sports at once", key="today_multi", on_change=_mode_changed,
          help="Off: one sport at a time (or All sports), and the sidebar follows it. On: pick any mix of sports.")
include_new = f2.toggle("Include pick types too new to judge", value=False, key="today_new",
                        help="Pick types with fewer than 20 graded picks in the last 30 days. Losing pick types are "
                             "never shown.")
with _PF.timed("Pick records (30-day tag records)"):
    props = CT.prop_picks(rows, include_new=include_new, sports=picked or None, records_for=_tag_recs,
                          parse_time=C._kick_dt)
with _PF.timed("Game-line records (lean records)"):
    lines = CT.line_picks(winners, sports=picked or None, records_for=_lean_recs, parse_time=C._kick_dt)
s = CT.summary(props, lines)
if _phone:
    st.caption(f"🎯 **{s['picks']}** player picks · ✅ {s['winning']} from winning pick types · 🏟️ {s['lines']} game "
               f"lines · 📅 {len(s['sports'])} sports")
else:
    C.kpi_row([{"icon": "🎯", "value": str(s["picks"]), "label": "Player picks" + (" today" if _when == "Today" else "")},
               {"icon": "✅", "value": str(s["winning"]), "label": "From pick types with a winning record"},
               {"icon": "🏟️", "value": str(s["lines"]), "label": "Playable game lines"},
               {"icon": "📅", "value": str(len(s["sports"])), "label": "Sports with a pick"}])
# Nov 30 (owner: "solid non-risky picks as well as high risk ones"): three lanes, each with one rule, a stake and a record
@st.cache_data(ttl=1800, show_spinner=False)
def _lane_records(today_s):
    import lanes as _LA
    import ev_board as _EV
    from datetime import date as _date
    core = _LA.core_record(_LA.ledger_picks(_date.fromisoformat(today_s)))
    since = (_date.fromisoformat(today_s) - timedelta(days=30)).isoformat()
    ev_all = _EV.load(since)
    value = _EV.record(r for r in ev_all if r.get("book") not in _EV.OFFSHORE)
    today_ev = [r for r in ev_all if r.get("day") == today_s and r.get("book") not in _EV.OFFSHORE
                and not _EV.model_disagrees(r.get("model"), r.get("fair"))]
    return core, value, today_ev


def _lanes_panel():
    import lanes as _LA
    import pick_ledger as _PLg
    core_rec, value_rec, today_ev = _lane_records(_day)
    _now_u = datetime.now(pytz.utc)
    pool = [r for r in rows if not picked or r.get("sport") in picked]
    core = _LA.core_picks(pool, started=lambda r: _PLg.started(_day, r, _now_u))
    vals = sorted([r for r in today_ev if (not picked or r.get("sport") in picked)
                   and not _PLg.started(_day, {"kickoff": r.get("kickoff")}, _now_u)], key=lambda r: -(r.get("ev") or 0))[:2]
    try:
        import long_shots_scan as _LSSl
        _ls = []
        for _k in _LSSl.SPORTS:
            if picked and _k not in picked:
                continue
            for c in _LSSl.lead_cards(_LSSl.load(_k, _day)):
                _ls.append(dict(c, sport=_k))
        _ls.sort(key=lambda c: -(c.get("chance") or 0))
        longs = _ls[:2]
    except Exception:                                           # noqa: BLE001
        longs = []
    C.section_header("🧭", "Three lanes", "One rule, one stake and one record each — and no play when nothing clears.")
    a, b, c = st.columns(3)
    with a.container(border=True):
        st.markdown(f"**🛡️ Core — lower risk** · {_LA.STAKE['core']}  \n{_LA.status(core_rec)}: "
                    f"{_LA.record_text(core_rec)}")
        if core:
            for r in core:
                import staking as _SKt
                _u = _LA.stake_for("core", core_rec, _SKt.units(r.get('earned') or r.get('chance'), r['price']),
                                   r.get("sport"))
                import tracking_gate as _TGc
                st.markdown(f"- **{r.get('pick')}** {float(r['price']):+.0f} · earned "
                            f"{float(r.get('earned') or r.get('chance')):.0%} vs {_LA.needed(r['price']):.0%} needed"
                            + (f" · **{_u:g} u**" if _u else (f" · {_TGc.note(r.get('sport'))}"
                                                               if _TGc.is_tracking(r.get("sport")) else
                                                               " · 📝 tracking — no stake while the lane is losing"
                                                               if _LA.losing(core_rec) else "")))
                try:
                    import bet_timing as _BTt
                    _tg = _BTt.tag_for(r.get("sport"), r.get("market"))
                    if _tg:
                        st.caption(_tg.split(" — ")[0])
                except Exception:                               # noqa: BLE001
                    pass
            _CL_today = __import__("card_links")                  # Dec 11 (owner): every listed pick opens its card
            _CL_today.list_picker(core, key="lane_core_card")
        else:
            st.caption("No core play right now — nothing at a short price clears its break-even by 3 points.")
        st.caption("Short-priced player picks (−101 to −200) whose earned chance clears the price by 3+ points, and "
                   "whose last five games didn't all go the other way.")
    with b.container(border=True):
        st.markdown(f"**💲 Value — price edges** · {_LA.STAKE['value']}  \n{_LA.status(value_rec)}: "
                    f"{_LA.record_text(value_rec)}")
        if vals:
            for r in vals:
                import staking as _SKv
                _u = _LA.stake_for("value", value_rec, _SKv.units(r.get('fair'), r['price']), r.get("sport"))
                import tracking_gate as _TGv
                st.markdown(f"- **{r.get('player')} {r.get('side')} {r.get('line')} {r.get('market')}** "
                            f"{float(r['price']):+.0f} at {r.get('book')} · {float(r['ev']):+.0%} edge (first seen)"
                            + (f" · **{_u:g} u**" if _u else (f" · {_TGv.note(r.get('sport'))}"
                                                               if _TGv.is_tracking(r.get("sport")) else
                                                               " · 📝 tracking — no stake while the lane is losing"
                                                               if _LA.losing(value_rec) else "")))
            __import__("card_links").list_picker(vals, key="lane_value_card")
        else:
            st.caption("No price edge on today's board yet.")
        st.caption("A licensed book paying more than the market's fair price. Prices move — check it on Best prices.")
    with c.container(border=True):
        st.markdown(f"**💎 Long shot — high risk** · {_LA.STAKE['longshot']}  \n⛔ Losing record: 21–127 on the "
                    "page's leads, Nov 1–29 (−16% a pick)")
        if longs:
            for x in longs:
                st.markdown(f"- **{x['pick']}** {float(x['price']):+.0f} · {(x.get('chance') or 0):.0%} honest chance "
                            f"({x['sport']}) · 📝 tracking — no stake while the lane is losing")
        else:
            st.caption("No long shot is worth its price after the long shots' own record.")
        st.caption("Chances corrected by the long shots' record. Expect long losing runs; a tenth of a unit.")


if not _past:
    try:
        with _PF.timed("Three lanes"):
            _lanes_panel()
    except Exception:                                           # noqa: BLE001 -- never costs the page
        pass
    try:                                                        # Dec 2 (owner): the official card's baseline record --
        import official as _OFF                                 # every staked lane pick and every pick'em line over
        _cr, _vr, _tev = _lane_records(_day)                    # the bar, whatever this visitor has filtered
        _OFF.capture_today(_day, rows, _tev, _cr, _vr, parse_time=C._kick_dt)
    except Exception:                                           # noqa: BLE001
        pass

if not s["picks"] and not _past:                                # Nov 26 (owner): say why, never a bare 0
    try:
        _keys = [k for k in props_sports if not picked or k in picked]
        _off = [k for k in _keys if k not in _with and _has_games(k, _day) is False]
        _reads = {k: len(TB.load_reads(k, _day)) for k in _keys if k not in _off}
        try:
            _own = st.secrets.get("AUDIENCE", "owner") == "owner"
        except Exception:                                       # noqa: BLE001
            _own = True
        st.info(CT.empty_reason(_off, {k: n for k, n in _reads.items() if n},
                                "today" if _when == "Today" else f"on {_sel:%b} {_sel.day}", owner=_own))
    except Exception:                                           # noqa: BLE001
        pass

@st.cache_data(ttl=30, show_spinner=False)
def _live_board(lg, day_s):
    import live_now as _LN
    return _LN.board(lg, day_s)


@st.cache_data(ttl=600, show_spinner=False)
def _live_picks(lg, day_s=None):
    try:
        import model_store as _MS
        if day_s:                                               # Nov 30: today's games only, not every game ever
            lo, hi = _MS.day_window(day_s)
            return _MS.load_game_picks(lg, since=lo, until=hi)
        return _MS.load_game_picks(lg)
    except Exception:                                           # noqa: BLE001
        return []


@st.cache_data(ttl=60, show_spinner=False)
def _live_edge_counts(day_s):
    try:
        import live_signals as _LS
        return _LS.count_for_games(_LS.load(day_s), day_s)
    except Exception:                                           # noqa: BLE001
        return {}


def _go_live(lg):
    st.session_state["sport"] = lg
    st.session_state["_goto_page"] = "live_games"


@st.fragment(run_every=60)
def _live_now(leagues, day_s):
    """Nov 27 (owner: catch live bets): every game in progress, one tap from its live read on the Live page."""
    import live_games as _LG
    import live_now as _LN
    games = _LN.in_progress(leagues, lambda lg: _live_board(lg, day_s))
    if not games:
        return
    counts = _live_edge_counts(day_s)
    items = []
    for g in games:
        pre = None
        if g["league"] not in ("NFL", "NCAAF"):                 # football reads start from the books' line (Live page)
            try:
                pre = _LG.pregame_for(g, _live_picks(g["league"], day_s))
            except Exception:                                   # noqa: BLE001
                pre = None
        items.append(_LN.item(g, pre, counts.get(str(g.get("id")), 0)))
    items = _LN.order(items)
    with st.container(border=True):
        st.markdown(f"**🔴 Live now — {len(items)} game{'s' if len(items) != 1 else ''} in progress**")
        for x in items[:_LN.MAX_SHOWN]:
            a, b = st.columns([5, 1])
            a.markdown(_LN.line(x))
            if b.button("Live →", key=f"golive_{x['league']}_{x['id']}",
                        help="Open this sport's Live page: win chance, projected final, the books' live lines and props."):
                _go_live(x["league"])
                st.rerun()                                      # the whole app: the menu is rebuilt for the sport
        if len(items) > _LN.MAX_SHOWN:
            st.caption(f"+{len(items) - _LN.MAX_SHOWN} more on the Live page.")
        st.caption("Updates every minute. 🔥 = live lines the model priced 5%+ better than the book today, kept and "
                   "graded on the Live page.")


if not _past:
    try:
        import live_now as _LNM
        _lv = [k for k in _LNM.LEAGUES if k in _bar and (not picked or k in picked)]
        if _lv:
            with _PF.timed("Live now strip"):
                _live_now(tuple(_lv), _day)
    except Exception:                                           # noqa: BLE001 -- never costs the page
        pass

# Nov 25 (owner: "the ability to click a card and have it jump to a game or prop"): a Cards view -- every pick and game
# opens its player card or game card (today_visual.py). Commercial layout only (this page already is); the tables are
# one click away, and if the cards ever fail the page falls back to the tables.
try:
    import nav_layout as _NL
    _commercial = _NL.is_commercial(st.secrets.get("AUDIENCE", "owner"), st.session_state.get(_NL.PREVIEW_KEY))
except Exception:                                               # noqa: BLE001
    _commercial = False
_view = "Table"
if _commercial:
    try:                                                        # Nov 25 (PropSeason scrub item 7): first-visit tour
        import tour as _TOUR
        _TOUR.render()
    except Exception:                                           # noqa: BLE001
        pass
    import view_mode as _VM                                     # Nov 25: one Cards | Table choice for the whole site
    _view = _VM.choose("today", "Cards: tap Open on any pick or game for its player card or game card. Table: every "
                                "pick in one list. Your choice follows you to every page.")
_cards_ok = False
if _view == "Cards":
    try:
        import today_visual as _TV
        try:
            with _PF.timed("Every playable pick (search rows)"):
                _all = _injury_screen(_search_rows(_day, tuple(props_sports)))
        except Exception:                                       # noqa: BLE001
            _all = []
        _TV.render([sports.get(k) for k in _bar if (not picked or k in picked)], rows, winners, _day,
                   records_for=_tag_recs,
                   search_rows=_all)
        _cards_ok = True
    except Exception:                                           # noqa: BLE001 -- the tables below are the fallback
        st.caption("The card view couldn't load just now, so here are the tables.")

PCT = {"Chance": st.column_config.NumberColumn(format="percent")}
if not _cards_ok:
    C.section_header("🎯", "Player picks")
    if props:
        import card_links as _CL                                # Nov 25: a row opens the player card

        def _src(d):
            pick = str(d.get("Pick") or "").replace(" ⚠️ questionable", "")
            return next((r for r in rows if r.get("sport") == d.get("Sport") and r.get("pick") == pick), d)
        _CL.table(pd.DataFrame(props), key="today_props_table", items=[_src(d) for d in props],
                  open_fn=lambda r: _CL.open_player(r.get("sport") or r.get("Sport") or "")(r),
                  hide_index=True, width="stretch", column_config=PCT,
                  caption="Tick the box at the left of a row to open the player's card.")
    else:
        st.info(CT.NO_PROPS
                + ("" if include_new else " Switch on the toggle above to include pick types that are too new to "
                   "judge."))

    C.section_header("🏟️", "Game lines")
    if lines:
        import card_links as _CL
        _CL.table(CT.lines_frame(lines), key="today_lines_table", items=lines,
                  open_fn=_CL.open_game(lambda d: d.get("Sport")), hide_index=True, width="stretch",
                  column_config=PCT, caption="Tick the box at the left of a row to open the game card.")
    else:
        st.info(CT.NO_LINES)

# Nov 30 (pro-desk decision 3): the strongest pick'em lines -- on nights the sportsbook board is thin, the pick'em
# board often has dozens of lines clearing break-even. Read from the Pick'em board's saved lines (no new fetch).
@st.cache_data(ttl=600, show_spinner=False)
def _pk_saved(app_k, day_s, today_d):
    import pickem_slip as _PKS
    b = _PKS.board(app_k, day_s) or {}
    try:
        rec = _PKS.record(app_k, today_d)
    except Exception:                                           # noqa: BLE001
        rec = {}
    return b.get("latest") or [], rec, b.get("at")


if not _past:
    try:
        import my_books as _MBK
        import pickem as _PKE
        _app = _MBK.app()
        _pk_cfg = _PKE.APPS.get(_app) or {}
        with _PF.timed("Pick'em edges"):
            _pk_latest, _pk_rec, _pk_at = _pk_saved(_app, _day, _today)
        _pk_n = 3 if 3 in (_pk_cfg.get("power") or {}) else None
        _pk_floor = _PKE.breakeven(_pk_cfg["power"][_pk_n], _pk_n) if _pk_n else 0.5
        _pk_legs = [x for x in _pk_latest if not picked or x.get("sport") in picked]
        _pk_top = CT.pickem_edges(_pk_legs, _pk_floor, now=_now, parse_time=C._kick_dt)
        if _pk_top:                                             # Dec 2: the 60% bar replaces the old proven gate
            C.section_header("🎟️", f"Pick'em edges — {_pk_cfg.get('name', _app)}",
                             "On the official record from Dec 2, 11 AM — every line here is graded, win or lose.")
            _cl.auto_table(pd.DataFrame([{
                "Sport": x.get("sport"), "Player": x.get("player"),
                "Pick": f"{x.get('side')} {x.get('app_line'):g} {x.get('market')}",
                "Chance": x.get("chance"), "Needs": __import__("pick_gate").pickem_bar(_pk_floor, x.get("needed")),
                "Game": x.get("game")} for x in _pk_top]),
                hide_index=True, width="stretch",
                column_config={"Chance": st.column_config.NumberColumn(format="percent"),
                               "Needs": st.column_config.NumberColumn(format="percent")})
            _cap = (f"Each line is checked against the sportsbooks' own prices, one per game, and clears the "
                    f"{_pk_floor:.1%} a pick needs in a {_pk_n}-pick {_pk_cfg.get('name', _app)} entry"
                    if _pk_n else "Each line is checked against the sportsbooks' prices and clears its own price")
            _cap += ". Only lines at 60% or better: lower than that, the boards' lines hit under break-even"
            _at = C._kick_dt(_pk_at) if _pk_at else None
            st.caption(_cap + (f". Lines as of {_at:%-I:%M %p}" if _at else "")
                       + ". Build the entry on the Pick'em board (sidebar).")
    except Exception:                                           # noqa: BLE001 -- never costs the page
        pass

# Nov 25 (PropSeason scrub item 4): stack filters over every playable pick, not just the top ones
try:
    import screener as _SCR
    _pool = [r for r in _injury_screen(_search_rows(_day, tuple(props_sports)))
             if not picked or r.get("sport") in picked]
    with st.expander(f"🔎 Screener — filter all {len(_pool)} playable player picks", expanded=_view == "Table"):
        _SCR.render(_pool, key="today_scr", parse_time=C._kick_dt)
except Exception:                                               # noqa: BLE001
    pass

st.caption("Every game, every lean and the full board are under Games and All picks in the sidebar. "
           "How these pick types have graded is under Pick-type history; the bets themselves are on the Official record.")

st.caption("Beta sports are tracking only: their record is not proven yet, and they are not counted in the picks above.")
st.caption(CT.DISCLAIMER)
_PF.panel("Today")
