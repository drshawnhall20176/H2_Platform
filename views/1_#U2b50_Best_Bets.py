"""
Best Bets — the model's strongest leans across the whole slate, with reasoning.
"""

import card_links as _cl  # Dec 2: every table opens its player / game card
import streamlit as st
import styling  # installs theme-proof .theme_gradient (readable in light + dark)
import components as C
import pandas as pd
from datetime import datetime
import pytz

import sports
import basketball_markets as BM
import best_bets_data as BBD
import grading
import props_engine as BBD_PE
import quick_log
from streamlit_page_cache import compute_once, invalidate_page

_active = sports.active()
E, P = _active.engine, _active.projections

C.base_css()
import sport_scope as _SC  # noqa: E402                          Dec 4 (owner): All picks opens on 🌐 All sports
if _SC.current() in (_SC.ALL, _SC.MANY):
    C.page_header("⭐", "All picks", "🌐 All sports — every sport's playable picks and game lines in one list, the "
                                     "strongest first within each start time")
    import all_sports_views as _AV  # noqa: E402
    _AV.picks()
    st.stop()
C.page_header("⭐", "Best Bets",
             f"Today's open positions, ranked by conviction. The model's strongest leans "
             f"across the slate — ranked, reasoned, and by time slot "
             f"— {_active.icon} {_active.label}")
st.caption("💡 **Conviction**, in one line: how many times more likely this play is to hit than "
          "a typical play in that same market — a 3.2× means this specific pick's real "
          "probability is 3.2 times the usual rate for that stat, not a 0–100 score. Full "
          "explanation in \"How 'best' is defined here\" at the bottom of this page.")

if st.button("🌐 Back to all sports", key="bb_all_sports"):
    _SC.choose(_SC.ALL)
    st.rerun()

if not sports.require_live_engine("Best Bets"):
    st.stop()

eastern = pytz.timezone("US/Eastern")
game_dt, slot_of, SLOT_ORDER = sports.game_dt, sports.slot_of, sports.SLOT_ORDER   # now shared — see sports.py


@st.cache_data(ttl=300, show_spinner=False)
def load_best_bets_mlb(date_str: str, fip_constant: float, preferred_book: str,
                       venue_split=None, time_split=None):
    plays, meta, available_books = BBD.load_mlb_best_bets_board(
        date_str, fip_constant, preferred_book, venue_split, time_split)
    slot_by_game = {m["label"]: (game_dt(m.get("game_date")), m.get("venue")) for m in meta}
    for pl in plays:
        dt, _ = slot_by_game.get(pl["Game"], (None, None))
        pl["Slot"] = slot_of(dt)
        pl["Time"] = dt.strftime("%I:%M %p").lstrip("0") + " ET" if dt else "TBD"
    return plays, meta, available_books


@st.cache_data(ttl=300, show_spinner=False)
def load_best_bets_generic(sport_key: str, date_str: str, preferred_book: str = BBD.O.DEFAULT_BOOK):
    """Any sport whose engine/projections don't need MLB's statcast/weather enrichment path —
    currently NFL, WNBA, and any future sport built the same way."""
    plays, meta, available_books = BBD.load_generic_best_bets_board(sport_key, date_str, preferred_book)
    slot_by_game = {m["label"]: game_dt(m.get("game_date")) for m in meta}
    for pl in plays:
        dt = slot_by_game.get(pl["Game"])
        pl["Slot"] = slot_of(dt)
        pl["Time"] = dt.strftime("%I:%M %p").lstrip("0") + " ET" if dt else "TBD"
    return plays, meta, available_books


# --- controls ---------------------------------------------------------------
# Load first (to get the real available_books from tonight's API response),
# then render the selector with the real list. On the very first load, session
# state is empty so the selector shows all books as a fallback; after the load
# completes and stores the real list, a rerun updates the selector automatically.
if _active.key == "MLB":
    c1, c2, c3 = st.columns([3, 1, 2])
    with c1: target = st.date_input("Slate date", datetime.now())
    with c2: fip_constant = st.number_input("FIP constant", value=E.FIP_CONSTANT_DEFAULT, step=0.01)
    date_str = target.strftime("%Y-%m-%d")
    with c3: preferred_book = BBD.render_book_selector(key_prefix="best_bets", date_str=date_str)
    venue_split, time_split = BBD.render_split_selector(key_prefix="best_bets")
    with st.spinner("Scanning the slate..."):
        plays, meta, available_books = compute_once("best_bets_mlb", load_best_bets_mlb,
            date_str, fip_constant, preferred_book, venue_split, time_split)
    # Guarantees THIS session's own quick_log real-price side-channel is populated, regardless
    # of whether load_best_bets_mlb above was a cache hit for this session specifically -- see
    # ensure_mlb_offers_session_state's own docstring for the real, confirmed cross-session bug
    # this fixes. Called here, in genuinely uncached top-level page code, not inside any
    # @st.cache_data-wrapped function (which would silently reintroduce the identical bug).
    BBD.ensure_mlb_offers_session_state(date_str, BBD.get_odds_api_key(), preferred_book)
    plays = BBD.filter_by_split_situation(plays, venue_split, time_split)
    ss_key = f"_available_books_{date_str}"
    if st.session_state.get(ss_key) != available_books:
        st.session_state[ss_key] = available_books
        st.rerun()
else:
    if not _active.has_projections:
        st.info("🥊 This page doesn't apply to UFC — fights are outcome-based, not "
                "counting-stat-based. Head to **UFC Fight Card** in the sidebar.")
        st.stop()
    c1, c2 = st.columns([2, 1])
    with c1: target = st.date_input("Slate date", datetime.now(eastern))
    date_str = target.strftime("%Y-%m-%d")
    C.season_notice(_active.key, date_str)   # NBA preseason / early-season data warning (no-op otherwise)
    with c2: preferred_book = BBD.render_book_selector(
        key_prefix=f"{_active.key.lower()}_best_bets", date_str=date_str)
    # Retrospective's own load_retro_generic still reads this same session-state key
    # independently (a real, separate real-lines fetch there) -- kept for that real cross-page
    # dependency, even though load_best_bets_generic no longer needs it read back internally.
    st.session_state[f"_preferred_book_{_active.key.lower()}"] = preferred_book
    with st.spinner("Scanning the slate..."):
        try:
            plays, meta, available_books = compute_once(
                f"best_bets_{_active.key}", load_best_bets_generic,
                _active.key, date_str, preferred_book)
        except Exception:
            if _active.key == "NFL":
                st.warning(f"No NFL slate data available for {date_str}. "
                          "**Preseason games (August) aren't supported** — the projection model "
                          "requires recent game logs that don't exist yet for 2026. "
                          "NFL Best Bets will be live when the regular season starts "
                          "(Week 1 begins September 4, 2026).")
            else:
                st.warning(f"No slate data available for {_active.label} on {date_str}. "
                          "Try a date when games are scheduled.")
            st.stop()
    BBD.board_pending_note(_active.key, date_str, preferred_book)   # Nov 20: heavy sports load the saved board
    ss_key = f"_available_books_{_active.key}_{date_str}"
    if st.session_state.get(ss_key) != available_books:
        st.session_state[ss_key] = available_books
        st.rerun()

    diag = st.session_state.get(f"_real_lines_diag_{_active.key}_{date_str}")
    if diag:
        if diag["error"]:
            st.caption(f"⚪ Live line fetch failed ({diag['error']}) — showing the model's own "
                      f"default lines instead of real {preferred_book} numbers.")
        elif not diag["attempted"]:
            reason = "no Odds API key configured" if not diag["api_key_present"] else \
                     f"{_active.label} has no markets configured yet"
            st.caption(f"⚪ Live line fetch not attempted ({reason}) — showing the model's own "
                      f"default lines.")
        elif diag["offers"] == 0:
            st.caption(f"⚪ The live fetch ran, but {preferred_book} (or the Odds API) has 0 "
                      f"props posted for {_active.label} on this date yet — showing the model's "
                      f"own default lines, not real book numbers. Common well before a season "
                      f"starts or for lower-profile games.")
        elif diag["matched_lines"] == 0:
            st.caption(f"⚪ The live fetch found {diag['offers']} real offer(s), but none matched "
                      f"a player/market on this slate by name — showing the model's own default "
                      f"lines. Worth a closer look if this persists once real games are close.")
        else:
            st.caption(f"🟢 Using real {preferred_book} lines where available "
                      f"({diag['matched_lines']} player/market line(s) matched from "
                      f"{diag['offers']} live offer(s)) — the model's own defaults fill in the rest.")

try:                                                            # Nov 24 (owner): college = a game-line sport
    import college_lines as _CL
    _CL.render(_active.key, date_str, plays or [])
except Exception:                                               # noqa: BLE001 — the props board still renders
    pass

if not plays:
    if not _active.has_projections:
        st.info("🥊 Best Bets doesn't apply to UFC — fights are outcome-based, not counting-stat-based. "
               "Head to **UFC Fight Card** in the sidebar for tonight's bouts, moneyline odds, "
               "method of victory lines, and fight duration props.")
    else:
        st.info("No plays for this date.")
    st.stop()

# --- filters ---------------------------------------------------------------
plays, meta = C.scope_plays(_active.key, _active.label, plays, meta, date_str)
if not plays:
    st.info("No plays for the games in this view — switch Games shown to This week, or pick another date.")
    st.stop()
# Nov 16: "Start here" -- the few reads worth opening the page for, before the filters and the full board
# (start_here.py: playable, no news hold or warning, never a losing pick type; one per player).
import start_here as SH


@st.cache_data(ttl=1800, show_spinner=False)
def _tag_recs(sp):
    import pick_records as _PR
    return _PR.tag_records(sp)


_short = SH.shortlist(_active.key, plays, records_for=_tag_recs)
if _short:
    C.section_header("👉", "Start here", "The strongest reads on today's board. The full board and its filters are below.")
    for _col, _r in zip(st.columns(len(_short)), _short):
        with _col.container(border=True):
            st.markdown(f"**{'💰 ' if _r.get('money') else ''}{'🔒 ' if _r['lock'] else ''}{_r['pick']}**")
            st.metric("Chance", "—" if _r["chance"] is None else f"{_r['chance']:.0%}", label_visibility="collapsed")
            st.caption(f"{_r['price']}  \n{_r['game']}" + (f" · {_r['time']}" if _r["time"] else ""))
            st.caption(_r["standing"] + (f"  \n{_r['record']}" if _r["record"] else ""))
    st.caption("Chance is the earned chance — the same number every page and card shows. The record is how that kind "
               "of pick has done over the last 30 days; pick types that have been losing are left out.")
    st.divider()
    C.section_header("📋", "The full board")
else:                                                           # Dec 2 re-scrub: say so, like Today does
    st.info("👉 **Nothing on this board earned a pick today** — no read clears its break-even from a pick type with a "
            "record worth trusting. The full board below is every read, for research; Today shows the same answer.")

# Nov 29 (grades plan 5: on a phone the board sat below a screen of filters): on a phone the full board's filters fold
# into one closed box ("Start here" above stays open)
try:
    import table_style as _TS_bb
    _phone = bool(_TS_bb.phone_mode())
except Exception:                                               # noqa: BLE001
    _phone = False
with (st.expander("🔎 Filters — time slot, game, markets, conviction", expanded=False) if _phone else st.container()):
    slots_present = sorted({p["Slot"] for p in plays}, key=lambda s: SLOT_ORDER.get(s, 9))
    f1, f2 = st.columns(2)
    with f1:
        slot_pick = st.selectbox("Time slot", ["All slate"] + slots_present)
    slot_plays = plays if slot_pick == "All slate" else [p for p in plays if p["Slot"] == slot_pick]

    # Game filter, added directly on request — the same shared pattern Graded Picks/Bullpen Watch/
    # Game Watch already use: chronological by each game's own real start time, "Game" defaulting to
    # "All games in this slot" so nothing is hidden unless actively narrowed. Built from meta (now
    # returned in full by both loaders above) rather than re-deriving game times from the plays
    # list's own already-formatted "Time" strings, which aren't safe to sort chronologically as
    # plain text (e.g. "10:15 AM ET" would incorrectly string-sort before "3:07 PM ET").
    game_date_by_label = {m["label"]: m.get("game_date") for m in meta}
    games_in_slot = sorted({p["Game"] for p in slot_plays},
                           key=lambda g: game_date_by_label.get(g) or "~")


    def _game_label_fmt(g: str) -> str:
        dt = game_dt(game_date_by_label.get(g))   # already Eastern-localized by game_dt itself
        return g if dt is None else f"{C.kickoff_label(dt)} — {g}"


    with f2:
        game_pick = st.selectbox("Game", ["All games in this slot"] + games_in_slot,
                                 format_func=lambda g: _game_label_fmt(g)
                                 if g != "All games in this slot" else g)
    slot_plays = (slot_plays if game_pick == "All games in this slot"
                 else [p for p in slot_plays if p["Game"] == game_pick])
    C.weather_note(_active.key, date_str, games_in_slot if game_pick == "All games in this slot" else [game_pick])

    f3, f4, f5 = st.columns(3)
    with f3:
        markets = sorted({p["Market"] for p in plays})
        # Nov 1: football boards mix offense, defense (sacks/tackles) and kicking -- narrow the Markets list by unit.
        _all_markets = list(markets)
        markets = C.market_group_filter(markets, key="bb_market_unit")
        # Same real, deliberate curation as Suggested Parlays/Graded Picks/Speculative Basket -- see
        # sports.py's own comment for the full reasoning. Intersected with markets so a curated-in
        # market genuinely absent from tonight's board never appears as a phantom default; falls
        # back to every market for any sport without a curation yet.
        _default_markets = (_active.board_defaults() or markets)       # curated defaults + the sport's featured markets (MLB: HR, Stolen Bases)
        _default_mkt_pick = [m for m in _default_markets if m in markets] or markets
        if not markets:
            st.caption("No markets in this group on tonight's board.")
        # Nov 24 (owner: "the full board at the bottom does not have game lines as a filter ... across the site"): the
        # game lines (spread / total / moneyline) are Markets too, on every sport with a game-line board
        import todays_best as _TBM
        import college_lines as _CLB
        _gl_opts = (list(_CLB.GL_MARKETS) if _active.key in _TBM.WINNER_LEAGUES and len(markets) == len(_all_markets)
                    else [])                                        # a narrowed unit (Defense, Kicking) is props only
        mkt_pick = st.multiselect("Markets", _gl_opts + markets, default=_gl_opts + _default_mkt_pick)
    # NBA reads players through the Player props model (slate_props): every play is a Position Matchups read at the
    # book's line, and only the ones Player props leans on carry Conviction above 1.0.
    _props_model = any(p.get("Model") == "player-props" for p in plays)
    with f4: min_conv = st.slider("Min conviction", 1.0, 3.0, 1.0 if _props_model else 1.2, 0.1,
                                  help="Conviction is now measured against the real, live no-vig "
                                       "market probability for a play whenever one exists (📊 on "
                                       "the grade badge elsewhere on this platform), not always this "
                                       "platform's own hand-typed guess at what's typical for the "
                                       "market. That's a genuinely harder, more honest bar to clear "
                                       "— seeing fewer plays pass the same threshold than you might "
                                       "remember isn't a bug, it's real market data replacing a "
                                       "guess.")
    with f5:
        # A separate, ABSOLUTE floor from Min conviction above -- Conviction is relative to each
        # market's own typical reference rate, so the same Conviction value means different real
        # probability depending on the market. Added directly on request: a real, sharp trader's
        # own manual process wanted "only show me plays at least X% likely," which Conviction alone
        # doesn't directly answer. Defaults to 0 (no floor) so nobody's existing view changes unless
        # they actively set one.
        min_prob_pct = st.slider("Min probability %", 0, 100, 0, 5,
                                 help="Raw ModelProb floor, independent of Min conviction -- 0 means "
                                     "no floor. Two plays can share the same Conviction at very "
                                     "different raw probabilities, since Conviction is relative to "
                                     "each market's own typical reference rate.")

# A REAL BUG FIX, caught directly in production: clearing the Markets multiselect down to zero
# selections used to raise a raw KeyError, not a friendly message. Root cause: pd.DataFrame([])
# on an empty `view` produces a DataFrame with ZERO COLUMNS (nothing to infer them from), and the
# very next line selects specific columns out of it -- a KeyError, since none of those columns
# exist on a columnless frame. A "no plays match" info message already existed further down the
# page, but only right before the Diagnostic Inspector section, well AFTER the crash-prone
# DataFrame code -- it could never actually be reached in this exact scenario. Fixed by checking
# BEFORE building the board, with a specific, more directly actionable message for the single
# most common real cause (zero markets selected) separate from the general "adjust your filters"
# case.
if not mkt_pick:
    st.info("Select at least one market above to see plays.")
    st.stop()
_gl_pick = [m for m in mkt_pick if m in _CLB.GL_MARKETS]
if _gl_pick:                                                    # Nov 24: the game lines, same filters, same icons
    try:
        _glr = _CLB.gl_board(_active.key, date_str, _gl_pick, slot_pick, game_pick)
    except Exception:                                           # noqa: BLE001
        _glr = []
    st.markdown("##### 📏 Game lines")
    import game_previews as _GPgl
    _glk = _GPgl.bet_filter("bb_gl_bet") if _glr else set()
    _glr = [r for r in _glr if r["Bet?"] in _glk]
    if _glr:
        _CLB.show_table(_glr, key="bb_gl_tbl", day=date_str)
        st.caption(_CLB.ICON_KEY + " Tick the box at the left of a row for the game card.")
    else:
        st.caption("No game lines match these filters.")
    if not [m for m in mkt_pick if m not in _CLB.GL_MARKETS]:
        st.stop()
    st.markdown("##### 🎯 Player props")

_USE_FILTER = {"All playable": ("🎟️ Parlay + Single", "🎟️ Parlay leg", "🎯 Single only"),
               "Singles": ("🎟️ Parlay + Single", "🎯 Single only"),
               "Parlay legs": ("🎟️ Parlay + Single", "🎟️ Parlay leg"),
               BBD_PE.MOST_PROBABLE: (),      # Nov 2: 60%+ to hit, 15%+ cushion, not held for news (any Use tag)
               BBD_PE.MONEY_PICK + "s": (),   # Nov 19: the edge band that has returned money in testing
               "Every read": ()}              # Nov 29 (owner: a complete list): ⚪ No edge and reference rows too
if _active.key == "NCAAMB" and _props_model:       # Nov 20 (weekend audit): say it where the picks are
    st.warning("College basketball props are new and running hot: their first ~70 graded picks said 53–57% and hit "
               "44–46%. Treat these chances as optimistic until the record catches up — the game-line 💰 picks "
               "(Money Score) are the tested college basketball play.", icon="⚠️")
_use_pick = (st.radio("Show", list(_USE_FILTER), horizontal=True, key="bb_use_filter",
                      help="🎟️ Parlay legs: 15%+ cushion, 60%+ to hit, a positive edge, no warnings. 🎯 Singles: a real "
                           "edge (+3% at the price) — some are too close to the number to chain into a parlay. 🔒 Most probable: "
                           "60%+ to hit with the projection 15%+ past the line, not held for a news check — the reads "
                           "that have hit most often so far, and (Nov 20) only at a price that pays: a likely pick at a price "
                           "that doesn't isn't promoted. A line only a pick'em app posts "
                           "is never a 🔒: no sportsbook price checks it. " + BBD_PE.MONEY_HELP)
             if _props_model else "All playable")
if _props_model and _use_pick != "Every read" and any(p.get("RefOnly") and p["Market"] in mkt_pick for p in slot_plays):
    st.caption("Anytime TD scorers under 50% are listed only under **Every read**: they're there so the market is "
               "complete, not as picks.")
# Nov 1: Over / Under only (other sides -- a team, "Yes" -- show under All Sides).
_side_pick = C.side_filter(slot_plays, key="bb_side_filter")
view = [p for p in slot_plays if p["Market"] in mkt_pick and p["Conviction"] >= min_conv
        and (not _props_model or (BBD_PE.play_is_lock(p) if _use_pick == BBD_PE.MOST_PROBABLE else
                                  BBD_PE.play_is_money(_active.key, p) if _use_pick == BBD_PE.MONEY_PICK + "s" else
                                  True if _use_pick == "Every read" else p.get("Use") in _USE_FILTER[_use_pick]))
        and (_side_pick == "All Sides" or p.get("Side") == _side_pick)]
_held = [p for p in slot_plays if p["Market"] in mkt_pick and p.get("Lean") == "Check news"]
view = grading.filter_min_probability(view, min_prob_pct / 100.0)
# A REAL, CONFIRMED FIX, not the original design -- re-sorted here by ModelProb (real
# probability of hitting), not left in the plays list's own Conviction-descending order. Same
# real reasoning as the fix already made to Command Center's "Tonight's top leans": Conviction
# measures edge relative to a market-typical reference rate, not absolute likelihood, and a real
# betting decision should lead with "how likely is this," not "how much better than typical is
# this market's own reference rate." min_conv above still requires real, validated edge before a
# play is even eligible -- this reorders WITHIN that already-graded set, it doesn't remove the
# floor.
view.sort(key=lambda p: p["ModelProb"], reverse=True)
view = C.by_kickoff(view, lambda p: p.get("GameTime") or p.get("Time"))   # Nov 11: game time first, then chance

# Nov 24 (owner: "the ability to click into a player ... to see things"; "point me to a player card"): one prop on
# one screen, in H2's look -- any player on tonight's board (every prop in the chosen markets, not only the playable
# ones the table lists), so it's there even when the filters leave the table empty
if _props_model:
    _pool = C.by_kickoff([p for p in slot_plays if p["Market"] in mkt_pick],
                         lambda p: p.get("GameTime") or p.get("Time"))
    if _pool:
        _pc = st.selectbox(f"🔎 Open a player card ({len(_pool)} props on tonight's board)", [None] + list(range(len(_pool))),
                           key=f"bb_pc_{_active.key}",
                           format_func=lambda i: "Pick a player…" if i is None else
                           f"{_pool[i].get('Player')} — {_pool[i].get('Side')} "
                           f"{_pool[i].get('Line') if _pool[i].get('Line') is not None else ''} {_pool[i].get('Market')}"
                           f" ({_pool[i].get('Time') or ''})",
                           help="His recent games against tonight's line, the projection, the chances and the read.")
        if _pc is not None:
            try:
                import player_card as _PCD
                import game_previews as _GPpc
                _pp = _pool[_pc]
                with st.container(border=True):
                    _PCD.render(_pp, _active.key, bet=_GPpc.prop_bet(_active.key, str(_pp.get("Use") or ""), _pp))
            except Exception as _exc:                           # noqa: BLE001
                st.caption(f"(Player card unavailable: {type(_exc).__name__})")
if not view:
    if _active.key in ("NCAAMB", "NCAAF"):
        st.info("No player props pass the filters — normal for college: the sportsbooks price props on only a few "
                "games, and pick'em-app lines carry no tested edge. The game-line plays at the top are the day's "
                "college bets.")
    else:
        st.info("No plays match the current filters — adjust the time slot, game, markets, min "
               "conviction, or min probability.")
    st.stop()

# ADDED DIRECTLY ON REQUEST, a real, confirmed fix for a real, repeated community pain point:
# "blowouts causing failed parlays" and "the fact that the players seem to forget how to play
# after halftime" -- both real descriptions of the same real basketball phenomenon (garbage
# time). A real signal for this already existed (basketball_projections.blowout_risk_tag,
# driven by real, live sportsbook spreads) but was only ever wired into Hot Hand Engine, a page
# the real community data barely mentions -- completely absent from this page, where picks
# actually get built. Gated by hasattr, not a hardcoded sport list -- MLB/NFL genuinely have no
# real blowout_risk_tag concept; every current and future basketball sport does, automatically.
# Deliberately opt-in (a real, live spreads fetch costs real odds-API quota, unlike everything
# else already shown here) and deliberately still separate from ModelProb/Grade -- same real
# design principle the original Hot Hand Engine wiring already established.
_show_blowout_risk = False
if hasattr(P, "blowout_risk_tag"):
    _show_blowout_risk = st.checkbox(
        "⚠️ Show blowout risk (uses live odds API quota)", key=f"{_active.key.lower()}_bb_blowout",
        help="Fetches tonight's real, live point spreads and flags each pick's own team as "
            "elevated blowout risk when the game looks lopsided -- the real, structural reason "
            "stars can see reduced minutes and props can fail even on a genuinely good read. A "
            "real, separate signal, never folded into Model % or Conviction above.")
    if _show_blowout_risk:
        import basketball_shared_cache as BSC
        _spreads, _spreads_info = BSC.load_team_spreads_cached(_active.key, date_str, BBD.get_odds_api_key())
        for p in view:
            p["_blowout_risk"] = BSC.blowout_risk_for_team(p.get("Team"), _spreads, P)

# --- the board -------------------------------------------------------------
for p in view:
    if p.get("_bullpen_blended"):
        p["Player"] = f"🔄 {p['Player']}"   # compact, visible marker — no new column needed
    # Mark each play's line source directly in the Line column display so nobody is ever
    # looking at a line without knowing whether it's a real, live number or a generic
    # placeholder -- "📊 3.5" for a real book line, plain "3.5" for the default. Added directly
    # on request after a real, reported discrepancy (a play showing "Under 5.5" for a pitcher
    # whose real DraftKings line was 3.5). The 📊 marker is the same posture as 🔄 above --
    # visible in the existing Line column, no extra column needed.
    if p.get("LineSource") == "book":
        p["_display_line"] = f"📊 {p['Line']:g}"
    else:
        p["_display_line"] = f"{p['Line']:g}" if p.get("Line") is not None else "—"
    # Same real-vs-placeholder marker applied to the PRICE, not just the line -- a real, confirmed
    # systemic gap this closes: the line has been real since the July 24 wiring, but the price
    # shown alongside it was ALWAYS the model's own theoretical number (Fair), with zero attempt
    # to check for a real captured price at that same real line. "📊 -140" is a real DraftKings
    # price; a plain "+138" with no marker is still the model's own independent estimate.
    if p.get("Pickem"):
        p["_display_price"] = f"📊 {BBD.O.book_label(p.get('PricedAt'))} (multiplier)"
    elif p.get("PriceSource") == "book" and p.get("RealPrice") is not None:
        p["_display_price"] = f"📊 {p['RealPrice']:+.0f}"
        _bk = p.get("RealPriceBook")
        if _props_model and _bk and preferred_book not in (None, "best") and _bk != preferred_book:
            p["_display_price"] += f" ({BBD.O.book_label(_bk)})"     # your book doesn't post him
    else:
        p["_display_price"] = f"{p['Fair']:+.0f}" if p.get("Fair") is not None else "—"
_cols = ["ModelProb", "Conviction", "Time", "Slot", "Player", "Team", "TeamTrend",
        "Market", "Side", "_display_line", "_display_price", "Game", "Why"]
if _active.key in C.WEATHER_SPORTS:                             # Nov 8: kickoff weather beside the game
    for p in view:
        p["Weather"] = C.weather_label(_active.key, date_str, p.get("Game"))
    _cols.insert(_cols.index("Game") + 1, "Weather")
_rename = {"ModelProb": "Model %", "_display_line": "Line",
          "_display_price": "Fair", "Why": "Why the model likes it",
          "TeamTrend": "Team Trend"}
if _props_model:
    _cols.insert(_cols.index("Side") + 1, "Projection")
    for p in view:
        p["_cushion"] = BBD_PE.cushion_text(p.get("Cushion"))
        p["_warn"] = " · ".join(p.get("Warnings") or []) or "—"
        try:                                                    # Nov 20: the props Money Score (props_money.py)
            import props_money as _PMS
            p["_mscore"] = _PMS.play_score(_active.key, p)
            p["_earned"] = _PMS.play_earned(_active.key, p)     # Nov 21: the chance its record has earned
        except Exception:                                       # noqa: BLE001
            p["_mscore"] = p.get("_earned")
        p["_stake"] = (f"{BBD_PE.stake_units(p.get('ModelProb'), p.get('RealPrice')):g}u"
                       if BBD_PE.play_is_money(_active.key, p)
                       and BBD_PE.stake_units(p.get("ModelProb"), p.get("RealPrice")) else "")
        try:
            import shutoff as _SO
            _lock_off = _SO.is_off(_active.key, p.get("Market"), "lock")
        except Exception:                                       # noqa: BLE001
            _lock_off = False
        p["_use"] = (("💰 " if BBD_PE.play_is_money(_active.key, p) else "")
                     + ("🔒 " if BBD_PE.play_is_lock(p) and not _lock_off else "")
                     + str(p.get("Use") or ""))                 # Nov 19: 💰 Money pick / 🔒 Most probable icons
    _cols.insert(_cols.index("_display_line") + 1, "_cushion")
    # Nov 20 (weekend audit): how often he cleared tonight's line for this side, last 5 / last 10 games
    for p in view:
        p.setdefault("L5", None)
        p.setdefault("L10", None)
    _cols.insert(_cols.index("_cushion"), "L5")
    _cols.insert(_cols.index("_cushion"), "L10")
    _cols.insert(_cols.index("_cushion") + 1, "_use")
    _rename["_use"] = "Use"
    if any(p.get("_mscore") is not None for p in view):       # Nov 20: the Money Score, information beside 💰
        _cols.insert(_cols.index("_use") + 1, "_mscore")
        _rename["_mscore"] = "Money score"
    if any(p.get("_stake") for p in view):                    # Nov 20: a stake on each 💰 (Nov 21: flat 1u, 1u = 1%)
        _cols.insert(_cols.index("_use") + 1, "_stake")
        _rename["_stake"] = "Stake"
    if any(p.get("_earned") is not None for p in view):      # Nov 21: earned chance beside the model's
        _cols.insert(_cols.index("ModelProb") + 1, "_earned")
        _rename["_earned"] = "Earned %"
    _cols.append("_warn")
    _rename.update({"_cushion": "Cushion", "_warn": "Warnings"})
if _show_blowout_risk:
    _cols.insert(_cols.index("Team") + 1, "_blowout_risk")
    _rename["_blowout_risk"] = "Team blowout flag"
# Nov 24 (owner, full scrub: "all data tables should include the additional columns ... we discussed with the game
# labs"): the game's Blowout risk (free -- simulated from the saved game picks, no odds quota) and whether the price
# leans the same way as the model, then one column order everywhere: time, game, the pick, the call, the rest.
try:
    import game_previews as _GPB
    _gblow = _GPB.game_blowouts(_active.key, [p.get("Game") for p in view])
    for p in view:
        p["_gblow"] = _gblow.get(p.get("Game"), "—")
        p["_agree"] = (_GPB.prop_agreement(p.get("ModelProb"), p.get("RealPrice"))
                       if p.get("PriceSource") == "book" and not p.get("Pickem") else "—")
    if any(p["_gblow"] != "—" for p in view):
        _cols.append("_gblow")
        _rename["_gblow"] = "Blowout risk"
    if any(p["_agree"] != "—" for p in view):
        _cols.append("_agree")
        _rename["_agree"] = _GPB.AGREE
except Exception:                                               # noqa: BLE001
    pass
import game_previews as _GPbb
for p in view:                                                  # Nov 24 (owner): a Bet? column, 🧪 for tracked rules
    p["_bet"] = _GPbb.prop_bet(_active.key, str(p.get("_use") or p.get("Use") or ""), p)
_bbk = _GPbb.bet_filter("bb_bet")                                # and the 🃏 / 🧪 / Info only filter buttons
view = [p for p in view if p["_bet"] in _bbk]
if not view:
    st.info("No props of the Bet? kinds picked — tick another kind above.")
    st.stop()
_cols.append("_bet")
_rename["_bet"] = "Bet?"
for p in view:
    p["_league"] = _active.key
_cols.append("_league")
_rename["_league"] = "League"
# Nov 27 (owner build list, PropSeason's matchup letter): how much tonight's defense gives up in the pick's stat to the
# player's role, A+ (the most) to F -- one pass over the board, the league tables cached 3 hours (soft_spots)
try:
    import role_history as _RH
    import soft_spots as _SSb
    if _props_model and _active.key in _SSb.SPORTS:
        _lg = _SSb.cached_league(_active.key, date_str)
        _tbls: dict = {}
        for p in view:
            p["_matchup"] = _RH.grade_text(_RH.matchup_grade(_active.key, _lg, p.get("Player") or "", p.get("Team") or "",
                                                             p.get("Game") or "", p.get("Market") or "", tables=_tbls))
        if any(p["_matchup"] != "—" for p in view):
            _cols.append("_matchup")
            _rename["_matchup"] = "Matchup"
except Exception:                                               # noqa: BLE001 -- the board never depends on it
    pass
# Nov 29 (owner: My Coach's grade on every table): the coach's call on each pick as a single (owner build)
try:
    import log_ui as _LUc
    import player_card as _PCc
    _cg = _LUc.coach_grader(date_str)
    if _cg and view:
        for p in view:
            p["_coach"] = _cg(_PCc.log_item(p, _active.key))
        _cols.append("_coach")
        _rename["_coach"] = "Coach"
except Exception:                                               # noqa: BLE001 -- the board never depends on it
    pass
_FIRST = ["_league", "Time", "Game", "_bet", "_coach", "Player", "Team", "Market", "Side", "_display_line", "_display_price", "ModelProb",
          "_earned", "_use", "_matchup", "_gblow", "_agree", "_blowout_risk", "Projection", "L5", "L10", "_cushion"]
_cols = [c for c in _FIRST if c in _cols] + [c for c in _cols if c not in _FIRST]
# Nov 27 (owner build list, PropSeason's simple / advanced): the columns a decision needs, the rest one switch away --
# the same switch the Test list has
_CORE = ["_league", "Time", "Game", "_bet", "_coach", "Player", "Market", "Side", "_display_line", "_display_price", "_earned",
         "_use", "_matchup", "L10"]
if _props_model and not st.toggle("Show all columns", value=False, key="bb_all_cols",
                 help="Adds the team, Model %, the projection, L5, the cushion, blowout risk, whether the model and the "
                      "market agree, the Money score, the stake, warnings and why the model likes it."):
    _cols = [c for c in _cols if c in _CORE] or _cols
df = pd.DataFrame(view)[_cols]
df = df.rename(columns=_rename)
import card_links as _CL                                        # Nov 25 (owner): a row opens the player card
_CL.table(df.style.format({"Model %": "{:.0%}", "Earned %": "{:.0%}", "Conviction": "{:.2f}×", "Projection": "{:.1f}",
                           "Money score": "{:+.1%}"}, na_rep="—")
          .theme_gradient(cmap="Greens", subset=["Model %"]),
          key=f"bb_table_{_active.key}", items=view, open_fn=_CL.open_player(_active.key),
          caption="Tick the box at the left of a row to open the player's card — every prop he has tonight, his games, the matchup.",
          width="stretch", hide_index=True, height=400)
if "Blowout risk" in df.columns or "Model & market agree?" in df.columns:
    st.caption("**Blowout risk**: the game's chance of a lopsided finish (🟩 low · 🟨 medium · 🟥 high) — starters can "
               "sit late, which hurts Overs and helps Unders. **Model & market agree?**: whether the book's price leans "
               "the same way as the model (✅ yes · ⚠️ the price says the other side · ➖ about even).")
if _props_model:
    st.caption("🧭 Projection, Model % and Side are the same numbers every player card shows, at the book's line. "
               "Only priced plays it leans on are listed. A price with a book name in "
               "brackets is the best price elsewhere — your book doesn't post that player. **L5 / L10**: how many of "
               "his last 5 / 10 games cleared tonight's line on the pick's side. **Matchup**: how much tonight's "
               "defense gives up in this stat to his role, A+ (the most in the league) to F — a description, not a "
               "chance (the projection already counts it). **Money score**: what the price pays "
               "per $1, from a chance that trusts the model only as far as its record against the books has earned "
               "(refit every morning). Shown beside 💰 while it builds a live record — see Pick-type history for how 💰 picks "
               "have actually done. **Earned %**: the model's chance corrected to its track "
               "record (the books' chance plus the part of the model's disagreement that has paid off) — the model's "
               "60–80% picks have hit about 55%, and Earned % says so. Judge a pick by Earned %, not Model %.")
    if _held:
        with st.expander(f"⚠️ Model vs the books — check the news before betting ({len(_held)})"):
            st.caption("The book's line is far from the projection — usually minutes, a role change or an injury the "
                       "box scores don't show yet. Not ranked until the news is checked — open the player's card.")
            _cl.auto_table(pd.DataFrame([{"Player": p["Player"], "Team": p["Team"], "Market": p["Market"],
                                        "Line": p["Line"], "Projection": p.get("Projection"),
                                        "Why": p.get("Why")} for p in _held]),
                         hide_index=True, width="stretch")
st.caption("Team Trend: this player's own team, scoring recently vs. their season norm -- 📈 Hot "
          "means the whole offense has been running above its own baseline lately, 📉 Cold below "
          "it, ➡️ Steady in between or not enough data yet. A real, separate signal from this "
          "specific player's own conviction above -- worth weighing together, not a tiebreaker "
          "rule (a hot team with a cold individual matchup is still a real, different situation "
          "than a hot team with a hot individual one).")

# Quick-log widget, added directly on request: during a real, narrow pick-making window, having
# to separately re-enter a pick into Bet Log is real friction that gets skipped in favor of just
# making the pick. Owner-only (quick_log itself enforces this).
# _real_offers side-channel: the SAME real sportsbook offers this page already fetched to price
# its own board (see best_bets_data.load_generic_best_bets_board) -- reused here so a logged
# pick gets a real captured price when one exists, instead of quick_log always falling back to
# the model's own Fair odds.
_real_offers = st.session_state.get(f"_real_offers_{_active.key}_{date_str}") or []
quick_log.render_quick_log(view, date_str, _active.key, key_prefix="best_bets", offers=_real_offers)

if any(p.get("_bullpen_blended") for p in view):
    st.caption("🔄 = re-priced using this hitter's own real vs-starter/vs-bullpen exposure split, "
              "not just the starter's rate applied to all of his projected plate appearances — a "
              "real, confirmed correction (see \"Why the model likes it\" for that specific play's "
              "own exposure split). Scoped to the top hitter-market candidates only, not the "
              "whole slate, for real cost reasons — a play outside that scope still uses the "
              "starter-only read, which is usually the same number anyway when a hitter has "
              "little or no real bullpen exposure to begin with.")
if any(p.get("LineSource") == "book" for p in view):
    st.caption("📊 = a real, live sportsbook number, shown in BOTH the Line and Fair columns independently — a "
              "real line doesn't guarantee a real price, and vice versa, so each is marked on "
              "its own. **Line:** the probability and grade are computed against this real "
              "number, not a generic placeholder. **Fair:** this is the real captured price a "
              "book is actually offering right now, not the model's own theoretical estimate. "
              "A plain number with no 📊 in either column means no sportsbook posted that "
              "player/market/side, so the platform's own placeholder (for Line) or the model's "
              "own independent estimate (for Fair) is shown instead.")   # Nov 30: no setup text for members

# --- DIAGNOSTIC INSPECTOR --------------------------------------------------
st.divider()
C.section_header("🔍", "Inspect Bet Diagnostics")

# No "if not view" check needed here -- the earlier checks (zero markets selected, or zero plays
# matching the rest of the filters) already st.stop() the whole page before this point, so `view`
# is guaranteed non-empty by the time execution reaches here.

# Searchable picker: the box is type-to-search, so just start typing a player's name to jump to
# them — no scrolling. Plays are already ordered by ModelProb, so the most likely leans are on top.
selected_idx = st.selectbox(
    "Select a play to inspect how its number was built (type a name to search)",
    options=range(len(view)),
    format_func=lambda i: (f"{view[i]['ModelProb']:.0%}  ·  {view[i]['Player']}  ·  "
                           f"{view[i]['Market']} {view[i]['Side']} {view[i]['Line']:g}"))

p = view[selected_idx]
with st.expander("Diagnostic Inspector", expanded=True):
    # What's real vs. model-generated for THIS specific play, all in one place -- Conviction is
    # a raw numeric column in the main table above (can't carry an inline 📊 marker the way the
    # Line/Fair text columns can), so this is the actual place to see it clearly per play.
    rc1, rc2, rc3 = st.columns(3)
    conv_src = p.get("ConvictionSource", "model_typical")
    rc1.metric("Conviction basis",
              "📊 Real market" if conv_src == "book" else "Model-typical guess",
              help="Whether this play's Conviction (and therefore its grade and rank) is "
                   "measured against the real, live no-vig market probability for this exact "
                   "bet, or this platform's own hand-set estimate of what's typical for this "
                   "market category. Real market data is the more rigorous, more honest "
                   "comparison — it reflects what's actually being offered right now, not a "
                   "guess.")
    price_src = p.get("PriceSource", "model_fair")
    rc2.metric("Price basis", "📊 Real book price" if price_src == "book" else "Model estimate")
    line_src = p.get("LineSource", "default")
    rc3.metric("Line basis", "📊 Real book line" if line_src == "book" else "Platform default")
    if conv_src != "book":
        st.caption("No real two-sided book price was available for this specific play, so its "
                  "Conviction/grade fell back to this platform's own reasoned-but-unvalidated "
                  "estimate of a typical rate for this market. Not wrong, just less rigorous "
                  "than a real market comparison — worth knowing before trusting the grade at "
                  "face value.")

    if _active.key == "MLB":
        pa = p.get("PA")
        phr = p.get("ParkHR", 1.0)
        wxc = p.get("WxHR", 1.0)
        temp = p.get("Temp")
        temp_pct = p.get("WxTempPct")
        wind_pct = p.get("WxWindPct")
        wind_desc = p.get("WxDesc")
        driver = p.get("WxDriver")

        col1, col2, col3 = st.columns(3)
        # Plate appearances with a graduated confidence label (not just a binary warning)
        if pa is None:
            col1.metric("Plate Appearances (PA/BF)", "N/A")
        else:
            sample = "thin" if pa < 50 else "moderate" if pa < 200 else "robust"
            col1.metric("Plate Appearances (PA/BF)", f"{pa:.1f}", help="Season sample behind the projection")
            col1.caption(f"sample: **{sample}**")
        col2.metric("Park HR Factor", f"{phr:.2f}", help="Multi-year park data — stable, high-confidence")
        col3.metric("Weather Factor", f"{wxc:.2f}")

        # --- weather decomposition: split the factor into temperature vs wind, with a trust note ---
        if temp_pct is not None or wind_pct is not None:
            t_txt = (f"Temperature {int(temp)}°F ({temp_pct:+.0f}%)" if temp is not None
                     else f"Temperature ({temp_pct:+.0f}%)")
            w_txt = f"Wind — {wind_desc} ({wind_pct:+.0f}%)" if wind_desc else f"Wind ({wind_pct:+.0f}%)"
            st.markdown(f"**Weather {wxc:.2f} =** {t_txt}  ·  {w_txt}")
            if wind_pct is not None and abs(wind_pct) < 1:
                st.caption("↳ The wind is a crosswind / negligible — this factor is essentially **all "
                           "temperature**, a robust and well-understood effect. Trust it.")
            elif driver == "wind":
                st.caption("↳ This boost **leans on the wind** (the out-to-CF component), which is more "
                           "variable than heat — worth a glance at the actual conditions before leaning on it.")
            else:
                st.caption("↳ Driven mostly by **temperature** (robust), with a modest wind contribution.")

        # --- warnings, now confidence-aware ---
        if pa is not None and pa < 50:
            st.warning(f"⚠️ Low sample: projecting on only ~{pa:.0f} PA — regress hard, treat with caution.")

        stack = phr * wxc
        if stack > 1.15:
            # A stack driven by heat + park (both high-confidence) is NOT a 'perfect storm'. Only the
            # WIND-driven portion is genuinely fragile, so only sound the alarm when wind is doing the work.
            if wind_pct is not None and wind_pct >= 5:
                st.warning(f"⚠️ Multiplier stack (+{(stack - 1) * 100:.0f}%) leans on a **wind boost "
                           f"(+{wind_pct:.0f}%)** — the least reliable input. Verify the wind is real before trusting it.")
            else:
                st.info(f"ℹ️ Park × weather is ~+{(stack - 1) * 100:.0f}%, but it's driven by **heat and park** "
                        "(high-confidence inputs), not a phantom wind boost — reasonable to trust.")
    else:
        # No park/weather/platoon signals exist for basketball — the honest inspector here is
        # just the receipts: the player's actual last-N games for this exact stat, so you can see
        # precisely what the bootstrap model resampled from rather than trusting a black box.
        log = p.get("_game_log") or []
        stat_key = p.get("_stat_key")
        # Combos (Pts+Reb+Ast, Blocks+Steals, ...) are summed from the game's parts; games that lack a stat are left out.
        sample = [g for g in log if BM.game_value(g, stat_key) is not None] if stat_key else []
        if not log or not stat_key or not sample:
            st.caption("No recent-game log attached to this play." if not log or not stat_key
                       else "This player's recent game lines don't include that stat yet.")
        else:
            n = len(sample)
            hits = sum(1 for g in sample if (BM.game_value(g, stat_key) > p["Line"] if p["Side"] == "Over"
                                              else BM.game_value(g, stat_key) < p["Line"]))
            avg = sum(BM.game_value(g, stat_key) for g in sample) / n
            c1, c2, c3 = st.columns(3)
            c1.metric("Games sampled", n, help="How many recent games the bootstrap model drew from")
            c2.metric(f"Cleared {p['Line']:g}", f"{hits}/{n}")
            c3.metric("Recent average", f"{avg:.1f}")
            if n < 6:
                st.warning(f"⚠️ Short sample: only {n} recent games — the model can't yet see outcomes "
                           "this player hasn't produced in that window. Treat with extra caution.")

            def _fmt_date(iso):
                try:
                    return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %-d")
                except (ValueError, TypeError, AttributeError):
                    return iso or "—"

            log_df = pd.DataFrame([{"Date": _fmt_date(g.get("date")), "Opponent": g.get("opp") or "—",
                                    stat_key.upper(): BM.game_value(g, stat_key) or 0, "Minutes": g.get("min", 0)}
                                   for g in log])
            _cl.auto_table(log_df, hide_index=True, width="stretch")
            st.caption("Most recent game first. This is the exact data the bootstrap resampled from, before "
                       "the matchup and minutes adjustments shown on the player card.")

# --- footer ----------------------------------------------------------------
st.caption("Conviction shades darker for stronger leans — the same real number driving the "
          "grade badge and the ranking above, not a separate visual-only scale.")
with st.expander("How 'best' is defined here (read me)"):
    st.markdown(
        "**Conviction is relative, not absolute.** It's how many times more likely a play is "
        "to hit than a *typical* play in that same market — a Conviction of 3.2× means this "
        "specific pick's real probability is 3.2 times the usual hit rate for that stat, not a "
        "0–100 score or a raw percentage. Two plays can carry the same Conviction number at "
        "very different actual probabilities, since \"typical\" itself differs by market — a "
        "25% chance in a market where 11% is normal (2.3×) reads very differently than a 60% "
        "chance in a market where 55% is normal (1.1×), even though the second one is far more "
        "likely to actually happen.\n\n"
        "**That's why grade and probability are shown side by side, on purpose.** The letter "
        "grade (Top Lean / Strong Lean / Lean / Watch) is Conviction translated into a quick "
        "visual scan — it answers \"how much edge does this play have over what's typical here,\" "
        "not \"how likely is this to hit.\" For that second question, look at Model % directly, "
        "the play's own real, absolute probability. A rare-market prop can carry a strong grade "
        "with real edge while still being a genuinely risky single leg on its own — that's not a "
        "contradiction, it's exactly what \"edge relative to typical\" is supposed to capture.\n\n"
        "**\"Best\" here means highest real Conviction that clears this platform's own grading "
        "floor**, not highest raw probability and not lowest risk — a deliberate choice, since a "
        "list sorted purely by probability would just surface the safest, most boring favorites "
        "on the slate every night, not where the model actually sees the strongest mispricing.")
