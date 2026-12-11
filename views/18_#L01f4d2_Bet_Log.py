"""
Bet Log — the proof layer, AND the working ledger.

Log every bet, capture closing lines, settle results, and see whether the model actually
works: ROI, CLV (did you beat the closing line?), and a calibration curve (do your 60%s
hit 60%?). This is the evidence a subscriber pays for and a pick-seller can't fake.

VS TRACK RECORD, CLARIFIED DIRECTLY ON REQUEST AFTER A PLATFORM AUDIT: both pages present
real evidence from the SAME logged-bet data (CLV, calibration, per-market performance) --
genuinely overlapping content, not a mistake. The real difference: this page is the FULL
working tool -- log a bet, settle it, see the raw numbers update immediately, no narrative
framing. Track Record is the polished, plain-English presentation of that same evidence,
built for an audience who wants the STORY the numbers tell, not the ledger itself -- and
currently gated for the same reason this page is (not enough real history yet to show), with
the explicit intent to un-gate it publicly once it has enough to demonstrate. Until then, both
being owner-only means this distinction isn't doing its real job yet -- worth revisiting once
Track Record goes public and the two pages actually serve two different audiences.
"""

import card_links as _cl  # Dec 2: every table opens its player / game card
import streamlit as st
import components as C
import styling  # installs theme-proof .theme_gradient (readable in light + dark)
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime

import sports
import betlog as B
if not hasattr(B, "fix_fields"):            # Nov 18: a redeploy can leave the old betlog module loaded -- pick up the new one
    import importlib
    B = importlib.reload(B)
import bet_settlement
import prop_settlement as PS
import mlb_engine as E

_active = sports.active()
C.base_css()
C.page_header("📒", f"Bet Log — proof layer  ·  {_active.icon} {_active.label}",
             "Track CLV, ROI, and calibration. The record that proves the model works. "
             "Switch sports in the sidebar to see that sport's bets — every bet is logged with "
             "the sport it was placed under.")
# REAL, CONFIRMED FIX -- this link used to be unconditional, but Track Record hides itself
# entirely from the sidebar for any sport with has_projections=False (UFC today). st.page_link
# to a page that isn't part of the CURRENT navigation set raises StreamlitPageNotFoundError, not
# a graceful "page doesn't exist" -- this crashed Bet Log outright for a UFC/owner viewer. Same
# has_projections condition Track Record itself gates on, so the link and its target can never
# drift out of sync again.
if _active.has_projections:
    st.page_link("views/19_Track_Record.py",
                 label="📊 Want the polished, narrative version of this same evidence? See Track Record →",
                 icon="📊")

if not sports.require_trading_access("Bet Log"):
    st.stop()

 
if B.USING_POSTGRES:
    pass                                                        # Nov 29 (audit): only a problem is worth a banner
else:
    st.warning("**Ephemeral storage.** Bets are in a local SQLite file (`data/bets.db`). That's fine "
               "on your own machine, but on Streamlit Cloud this file **resets on every reboot/redeploy — "
               "logged bets can be lost.** Set a `DATABASE_URL` secret (Supabase) for durable storage; "
               "see SUPABASE_SETUP.md.", icon="⚠️")
 
MARKETS = list(_active.market_map.keys()) + ["Other"] if _active.market_map else ["Other"]
# Basketball prop markets the books post that aren't in the odds feed's market map (combos, blocks, steals) --
# the same list Position Matchups' Player props tab prices, so a pick logged from there or by hand matches.
if _active.key in ("NBA", "WNBA", "NCAAMB"):
    import player_props as _PPR
    MARKETS = [m for m in _PPR.MARKETS if m not in MARKETS[:-1]] + MARKETS
elif _active.key in ("NFL", "NCAAF"):                     # Position Matchups' football Player props markets
    import football_props as _FP
    MARKETS = [m for m in _FP.MARKETS if m not in MARKETS[:-1]] + [m for m in MARKETS if m not in _FP.MARKETS]
# Nov 23 (owner): game lines too -- a spread, total or moneyline typed in here (e.g. a game already under way, which
# the Game Lab no longer lists) settles itself: the capture matches it to its game by date and the Away @ Home teams.
# Game: "Away @ Home"; Side: the team (spread / moneyline) or Over / Under (total); leave Player blank.
if _active.key in ("NBA", "NCAAMB", "NHL", "NFL", "NCAAF", "WNBA"):
    MARKETS = ["Spread", "Total", "Moneyline"] + [m for m in MARKETS if m not in ("Spread", "Total", "Moneyline")]
 
# --- Log a bet --------------------------------------------------------------
with st.expander("➕ Log a bet", expanded=False):
    try:                                                        # Nov 29: My Coach's daily lines before any log
        import coach as _COd
        from datetime import datetime as _dtd
        import pytz as _pzd
        st.info(_COd.day_line(B.list_bets(), _dtd.now(_pzd.timezone("US/Eastern")).strftime("%Y-%m-%d")))
    except Exception:                                           # noqa: BLE001
        pass
    # Player search — deliberately OUTSIDE the form below: st.form doesn't rerun reactively per
    # keystroke or on a search button press until the whole form submits, so a live search can't
    # live inside one. Added directly to fix a real, confirmed root cause: bets logged without a
    # real player_id could never be auto-settled (bet_settlement.py has no way to find them in a
    # boxscore) -- 5 real player-prop bets stuck exactly this way in a live settlement log.
    if _active.key == "MLB":
        st.caption("🔍 **Find the player first** (MLB only, for now) — this attaches a real "
                  "player ID so the bet can auto-settle later. Skip it and type the name "
                  "manually below if you prefer; auto-settle just won't be able to find that "
                  "bet without a real ID.")
        sc1, sc2 = st.columns([3, 1])
        with sc1:
            player_query = st.text_input("Search for a player", placeholder="e.g. Wade Meckler",
                                         key="player_search_query", label_visibility="collapsed")
        with sc2:
            search_clicked = st.button("🔍 Search", width="stretch")
        if search_clicked and player_query.strip():
            st.session_state["player_search_results"] = E.search_players(player_query)
        results = st.session_state.get("player_search_results") or []
        if search_clicked and not results:
            st.caption("No real matches found — you can still type the name manually below "
                      "(auto-settle won't be able to find it later without a real ID, though).")
        if results:
            options = ["— none selected, I'll type the name manually —"] + [
                f"{r['name']} — {r['team'] or 'no current team'} ({r['position'] or '?'})"
                f"{'' if r['active'] else '  [inactive]'}"
                for r in results
            ]
            picked_idx = st.selectbox("Real matches — pick one to attach a real player ID",
                                      range(len(options)), format_func=lambda i: options[i])
            if picked_idx > 0:
                chosen = results[picked_idx - 1]
                st.session_state["selected_player_id"] = chosen["id"]
                st.session_state["selected_player_name"] = chosen["name"]
                st.success(f"✅ Attached: {chosen['name']} (ID {chosen['id']}) — this bet will "
                          f"be auto-settleable once the game is Final.")
            else:
                st.session_state["selected_player_id"] = None

    # ADDED DIRECTLY ON REQUEST, a real, confirmed fix: "Player" used to be required and "Side"
    # was a fixed selectbox (Over/Under/Yes only) with no way to enter a team or fighter name --
    # meaning a genuine team-level or fighter-level moneyline pick (MLB, UFC, or any other
    # sport) could never actually be logged correctly through this manual form at all, for any
    # sport, not just UFC. Confirmed directly: no downstream code (betlog.py, bet_settlement.py,
    # quick_log.py) assumes Side is one of those three specific values, so widening it to free
    # text is safe. Sport-aware examples replace the old, always-MLB "HOU @ DET"/"Jose Altuve"
    # placeholders, which read as genuinely wrong (and confusing) once UFC bet logging shipped.
    _FORM_EXAMPLES = {
        "MLB":   {"game": "HOU @ DET", "player": "Jose Altuve", "side": "Over"},
        "WNBA":  {"game": "Aces @ Fever", "player": "A'ja Wilson", "side": "Over"},
        "NBA":   {"game": "Celtics @ Knicks", "player": "Jayson Tatum", "side": "Over"},
        "NHL":   {"game": "Oilers @ Avalanche", "player": "Connor McDavid", "side": "Over"},
        "NCAAMB": {"game": "Duke @ North Carolina", "player": "e.g. a starting guard", "side": "Over"},
        "NFL":   {"game": "KC @ BUF", "player": "Patrick Mahomes", "side": "Over"},
        "NCAAF": {"game": "Georgia @ Alabama", "player": "e.g. a skill player", "side": "Over"},
        "UFC":   {"game": "Islam Makhachev vs. Arman Tsarukyan", "player": "leave blank for a fight-level pick",
                  "side": "Islam Makhachev"},
    }
    _ex = _FORM_EXAMPLES.get(_active.key, _FORM_EXAMPLES["MLB"])

    with st.form("log_bet", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            d = st.date_input("Slate date", datetime.now())
            game = st.text_input("Game", placeholder=_ex["game"])
            _prefill_name = st.session_state.get("selected_player_name", "")
            player = st.text_input("Player (optional — leave blank for a team/fighter-level pick)",
                                   value=_prefill_name, placeholder=_ex["player"],
                                   help="Pre-filled from the search above, if you used it. You "
                                        "can still edit this — just know editing it away from "
                                        "the searched name won't change which player_id gets "
                                        "attached below. Leave entirely blank for a moneyline, "
                                        "fight-winner, or other team/fighter-level pick that has "
                                        "no real individual player at all.")
        with c2:
            market = st.selectbox("Market", MARKETS)
            side = st.text_input("Side", placeholder=_ex["side"],
                                 help="Over/Under/Yes for a prop, or the real team/fighter name "
                                     "for a moneyline/fight-winner pick.")
            line = st.number_input("Line", value=1.5, step=0.5)
        with c3:
            entry_odds = st.number_input("Entry odds (American)", value=-110, step=5)
            model_prob = st.number_input("Model prob", min_value=0.0, max_value=1.0, value=0.55, step=0.01,
                                         help="The model's probability for this side, from the Edge Board.")
            stake = st.number_input("Stake ($)", min_value=0.0, value=2.50, step=0.5)
        col_b, col_t = st.columns(2)
        with col_b:
            # Default to whichever book was last selected on Best Bets / Graded Picks.
            # Session state keys follow the pattern set by render_book_selector:
            # "best_bets_book_selector", "graded_picks_book_selector", etc.
            try:                                                # Nov 25: the site-wide 📖 My sportsbook first
                import my_books as _MBl
                _mine_label = _MBl.book_label()
            except Exception:                                   # noqa: BLE001
                _mine_label = None
            _ss_book = (_mine_label or st.session_state.get("best_bets_book_selector")
                        or st.session_state.get("graded_picks_book_selector")
                        or st.session_state.get("speculative_basket_book_selector")
                        or st.session_state.get("suggested_parlays_book_selector")
                        or st.session_state.get("slip_lab_book_selector"))
            from odds_api import ALL_BOOKS as US_BOOKS, DEFAULT_BOOK   # incl. PrizePicks / Pick6 / Bet365
            _book_keys = list(US_BOOKS.keys())
            _book_labels = [US_BOOKS[k] for k in _book_keys]
            # _ss_book is already the display label from the selectbox widget
            _default_label = _ss_book if _ss_book in _book_labels else US_BOOKS.get(DEFAULT_BOOK, "DraftKings")
            _default_idx = _book_labels.index(_default_label) if _default_label in _book_labels else 0
            book_label = st.selectbox("Book", _book_labels, index=_default_idx,
                                      help="Defaults to whichever book you selected on Best Bets / Graded Picks.")
            book = _book_keys[_book_labels.index(book_label)]
        with col_t:
            ticket = st.text_input("Parlay ticket (optional)", placeholder="e.g. Parlay 6/28 #1",
                                   help="Give every leg of the same parlay the SAME tag to group them. "
                                        "Leave blank for a straight single.")
        col_c, col_n = st.columns([1, 2])
        with col_c:
            _cat_default = B.CATEGORIES.index(B.default_category(_active.key, from_model=False))
            category = st.selectbox(
                "Category", B.CATEGORIES, index=_cat_default,
                format_func=lambda c: f"{c} — {B.CATEGORY_HELP[c]}",
                help="What kind of bet this is. Only H2 / H2-beta bets count toward the model's "
                     "record and calibration; everything else stays visible but separate.")
        with col_n:
            notes = st.text_input("Notes", placeholder="optional — e.g. a one-line pre-game thesis")
        st.caption("Enter the **actual** book, price and stake you got — this form records a real "
                   "fill, so it counts toward real-price CLV. The model prob is only stored for "
                   "H2 / H2-beta bets (an off-model bet has no model probability to calibrate).")
        if st.form_submit_button("Log bet", type="primary"):
            if game and side:
                _pid = st.session_state.get("selected_player_id")
                # Only trust the attached player_id if the typed name still matches what was
                # searched -- if someone selected a player then edited the name field afterward,
                # attaching the OLD id to a DIFFERENT typed name would be a real, silent
                # correctness bug (settling the wrong player's bet), worse than no id at all.
                if _pid is not None and player.strip() != st.session_state.get("selected_player_name", "").strip():
                    _pid = None
                # A blank Player field means a genuine team/fighter-level pick -- stored as a
                # real None, the same explicit convention quick_log.py's own moneyline logging
                # already uses (Player=None), not a silent, ambiguous empty string.
                _player = player.strip() or None
                B.add_bet(slate_date=d.isoformat(), game=game, player=_player, player_id=_pid,
                          market=market, side=side, line=line, entry_odds=int(entry_odds),
                          model_prob=(model_prob if category in ("H2", "H2-beta") else None),
                          stake=stake, book=book, notes=notes,
                          ticket=ticket.strip(), sport=_active.key,
                          category=category, entry_odds_source="book")
                id_note = (f" (player ID {_pid} attached — will auto-settle)" if _pid else
                           " (no player ID attached — will need manual settlement)" if _active.key == "MLB" else
                           " — settles overnight by the player's name when the model posted that player; "
                           "otherwise settle it below in Fix or remove a bet")   # Dec 11: honest about the reach
                _label = f"{_player} " if _player else ""
                st.success(f"Logged: {_label}{market} {side} {line}{id_note}"
                           + (f"  ·  ticket “{ticket.strip()}”" if ticket.strip() else ""))

                # ADDED DIRECTLY ON REQUEST, a real, confirmed fix for a real, reported pattern:
                # "If onky i put the under on red sox instead.of money line what a joke... I
                # officially hate red sox fked me 2 days in a row." Deliberately a neutral,
                # informational note, not a judgment call on whether the two real bets are
                # "opposed" -- see same_team_recent_bets' own docstring for why. Splits the real
                # "game" string on " @ " (this platform's own established Away @ Home format) so
                # both real teams involved get checked, not just whichever one happens first.
                _all_bets_this_sport = B.list_bets(sport=_active.key)   # one real fetch, reused below
                _prior_bets_this_team = []
                for _team_part in game.split(" @ "):
                    _team_part = _team_part.strip()
                    if _team_part:
                        _prior_bets_this_team.extend(
                            B.same_team_recent_bets(_team_part, _all_bets_this_sport,
                                                    before_date=d.isoformat()))
                if _prior_bets_this_team:
                    _lines = "\n".join(
                        f"- {b.get('slate_date', '?')}: {b.get('market', '?')} {b.get('side', '?')} "
                        f"{b.get('line', '')} ({b.get('game', '?')})"
                        for b in _prior_bets_this_team)
                    st.info(f"📋 You've also bet on this same team in the last few real days:\n\n{_lines}\n\n"
                           "Not a judgment on whether these agree — just a real, honest reminder "
                           "so you can check for yourself before the real bet goes in.")
                st.session_state["selected_player_id"] = None
                st.session_state["selected_player_name"] = ""
                st.session_state["player_search_results"] = []
            else:
                st.warning("Game and Side are required. Player is optional — leave it blank for a team/fighter-level pick.")
 
# --- Log a parlay ticket (Oct 31) --------------------------------------------
# A same-game parlay is one bet: one stake, one total price, one payout. Logged as one ticket, the Bet Log books it
# once (not as N straight bets at -110), and each leg is still graded so the Scorecard learns from the picks.
with st.expander("🎫 Log a parlay ticket (one stake, one total price)", expanded=False):
    try:                                                        # Nov 29: My Coach's daily lines before any log
        import coach as _COd
        from datetime import datetime as _dtd
        import pytz as _pzd
        st.info(_COd.day_line(B.list_bets(), _dtd.now(_pzd.timezone("US/Eastern")).strftime("%Y-%m-%d")))
    except Exception:                                           # noqa: BLE001
        pass
    _all_sport = B.list_bets(sport=_active.key)
    _headed = B.headed_tickets(_all_sport)
    _legacy = {}
    for _b in _all_sport:
        _t = (_b.get("ticket") or "").strip() if isinstance(_b.get("ticket"), str) else ""
        if _t and _t not in _headed:
            _legacy.setdefault(_t, []).append(_b)
    st.caption("One leg per line: **Player | Market | Side | Line** (add **| Away @ Home** for a leg from another "
               "game). Example: `John Collins | Rebounds | Over | 6.5`. Game lines leave the player blank and name the team: "
               "`| Spread | Aris | -9.5 | Le Mans @ Aris` or `| Moneyline | Maxima Roma | | Maxima Roma @ U-BT Cluj-Napoca`. "
               "A ticket whose legs you already logged one by "
               "one can be converted instead: pick it below and leave the legs box empty.")
    with st.form("log_parlay", clear_on_submit=True):
        p1, p2, p3 = st.columns(3)
        with p1:
            p_date = st.date_input("Slate date", datetime.now(), key="pl_date")
            p_game = st.text_input("Game (Away @ Home)", placeholder=_ex["game"], key="pl_game")
            p_ticket = st.text_input("Ticket name", placeholder="e.g. Deezy SGP 10/30", key="pl_ticket")
        with p2:
            p_odds = st.text_input("Total odds (American)", placeholder="+1200", key="pl_odds")
            p_stake = st.text_input("Stake ($)", placeholder="20", key="pl_stake")
            from odds_api import ALL_BOOKS as _PB
            p_book = st.selectbox("Book", list(_PB.values()), key="pl_book")
        with p3:
            p_existing = st.selectbox("…or convert legs already logged under", ["—"] + sorted(_legacy),
                                      key="pl_existing")
            p_notes = st.text_input("Notes", placeholder="optional", key="pl_notes")
        p_legs = st.text_area("Legs", height=150, key="pl_legs",
                              placeholder="John Collins | Rebounds | Over | 6.5\nJulius Randle | Points | Over | 14.5\n"
                                          "| Spread | Aris | -9.5 | Le Mans @ Aris\n| Moneyline | Maxima Roma | | Maxima Roma @ U-BT Cluj-Napoca")
        if st.form_submit_button("Log parlay ticket", type="primary"):
            _problems = []
            try:
                _odds = int(str(p_odds).replace("+", "").strip())
                if -100 < _odds < 100:
                    raise ValueError
            except ValueError:
                _problems.append("Total odds must be American odds like +1200 or -150.")
                _odds = None
            try:
                _stake = float(str(p_stake).replace("$", "").strip())
                if _stake <= 0:
                    raise ValueError
            except ValueError:
                _problems.append("Stake must be a dollar amount above 0.")
                _stake = None
            _legs, _bad = B.parse_leg_lines(p_legs, default_game=p_game.strip() or None)
            _problems += _bad
            _conv = _legacy.get(p_existing, []) if p_existing != "—" else []
            _name = (p_ticket.strip() or (p_existing if p_existing != "—" else ""))
            if not _name:
                _problems.append("Give the ticket a name.")
            if not _legs and not _conv:
                _problems.append("Add the legs (one per line), or pick logged legs to convert.")
            if _name in _headed:
                _problems.append(f"“{_name}” is already logged as a parlay ticket.")
            if _problems:
                st.error("Not logged:\n\n- " + "\n- ".join(_problems))
            else:
                _book_key = next((k for k, v in _PB.items() if v == p_book), p_book)
                _out = B.log_parlay_ticket(_name, _legs, _odds, _stake, p_date.isoformat(), _active.key,
                                           book=_book_key, game=p_game.strip() or None,
                                           notes=p_notes.strip() or None, existing=_conv)
                if _conv and _name != p_existing:      # a converted ticket keeps its old name on the legs
                    for _bid in _out["converted"]:
                        B.update_bet(_bid, ticket=_name)
                st.success(f"Logged parlay “{_name}”: {len(_legs) + len(_conv)} legs, ${_stake:,.2f} at "
                           f"{_odds:+d} — pays ${B.payout(_stake, _odds):,.2f} if it hits. It settles itself "
                           "once every leg is settled.")

# Nov 18: a logged bet can be corrected (category, model %, line, price, stake, notes) or removed -- the page had no way
# to fix a typo or a wrong category without the database
with st.expander("✏️ Fix or remove a bet", expanded=False):
    _recent = sorted(B.list_bets(sport=_active.key), key=lambda b: -int(b.get("id") or 0))[:60]
    if not _recent:
        st.caption("Nothing logged yet.")
    else:
        _by_id = {int(b["id"]): b for b in _recent}
        _fid = st.selectbox("Bet", list(_by_id), key="fix_pick", format_func=lambda i: B.bet_label(_by_id[i]))
        _fix = _by_id[_fid]
        f1, f2, f3 = st.columns(3)
        _cat_opts = B.CATEGORIES if (_fix.get("category") in B.CATEGORIES) else [""] + B.CATEGORIES
        _f_cat = f1.selectbox("Category", _cat_opts, index=_cat_opts.index(_fix.get("category") or ""),
                              key=f"fix_cat_{_fid}")
        _f_mp = f2.text_input("Model prob (0–1, blank = none)", value="" if B._missing(_fix.get("model_prob"))
                              else f"{float(_fix['model_prob']):g}", key=f"fix_mp_{_fid}")
        _f_odds = f3.text_input("Entry odds", value="" if B._missing(_fix.get("entry_odds"))
                                else f"{int(_fix['entry_odds']):+d}", key=f"fix_odds_{_fid}")
        g1, g2, g3 = st.columns(3)
        _f_side = g1.text_input("Side", value=_fix.get("side") or "", key=f"fix_side_{_fid}")
        _f_line = g2.text_input("Line (blank = none)", value="" if B._missing(_fix.get("line"))
                                else f"{float(_fix['line']):g}", key=f"fix_line_{_fid}")
        _f_stake = g3.text_input("Stake ($)", value="" if B._missing(_fix.get("stake"))
                                 else f"{float(_fix['stake']):g}", key=f"fix_stake_{_fid}")
        _n1, _n2 = st.columns([3, 1])
        _f_notes = _n1.text_input("Notes", value=_fix.get("notes") or "", key=f"fix_notes_{_fid}")
        _res_opts = list(B.RESULTS)                             # Dec 7 (owner): fix a result the grader got wrong
        _res_now = B._result(_fix)
        _f_res = _n2.selectbox("Result", _res_opts, index=_res_opts.index(_res_now) if _res_now in _res_opts else 0,
                               key=f"fix_result_{_fid}", format_func=lambda r: r or "open",
                               help="Change it when the book graded it differently (a tie, a stat correction). "
                                    "'open' sends it back to the settle table.")
        b1, b2 = st.columns(2)
        if b1.button("💾 Save changes", key=f"fix_save_{_fid}", type="primary"):
            _chg, _errs = B.fix_fields(_fix, category=_f_cat, model_prob=_f_mp, entry_odds=_f_odds, side=_f_side,
                                       line=_f_line, stake=_f_stake, notes=_f_notes, result=_f_res)
            if _errs:
                st.error("Not saved:\n\n- " + "\n- ".join(_errs))
            elif not _chg:
                st.info("Nothing changed.")
            else:
                B.update_bet(_fid, **_chg)
                st.success(f"Saved #{_fid}: " + ", ".join(sorted(_chg)) + ".")
        _sure = b2.checkbox("Remove this bet for good (can't be undone)", key=f"fix_sure_{_fid}")
        if b2.button("🗑️ Remove", key=f"fix_del_{_fid}", disabled=not _sure):
            B.delete_bet(_fid)
            st.success(f"Removed #{_fid}.")

bets = B.list_bets(sport=_active.key)
# A parlay ticket settles itself once its legs decide it (any loss, or every leg graded).
_ticket_updates = B.ticket_settlements(bets)
if _ticket_updates:
    for _u in _ticket_updates:
        B.update_bet(int(_u["id"]), **(_u.get("fields") or {"result": _u["result"]}))
    bets = B.list_bets(sport=_active.key)
if not bets:
    st.info(f"No {_active.label} bets logged yet. Use **Log a bet** above to start your record.")
    st.stop()
 
# --- Category filter ----------------------------------------------------------
# Model attribution needs the H2-sourced bets on their own: a record that mixes model plays with
# boosts, parlays, lottos and unmodeled sports can't say whether the MODEL works. Bets logged before
# categories existed show as "Uncategorized" -- never silently counted as H2.
_present_cats = sorted({(b.get("category") or "Uncategorized") for b in bets},
                       key=lambda c: (B.CATEGORIES + ["Uncategorized"]).index(c)
                       if c in B.CATEGORIES + ["Uncategorized"] else 99)
_default_cats = [c for c in _present_cats if c in ("H2", "H2-beta")] or _present_cats
_cats = st.multiselect(
    "Categories in the numbers below", _present_cats, default=_default_cats,
    help="Defaults to model-sourced bets (H2, H2-beta) so the headline answers 'is the model "
         "working?'. " + " · ".join(f"**{k}**: {v}" for k, v in B.CATEGORY_HELP.items()))
view_bets = B.filter_by_category(bets, _cats) if _cats else bets

s = B.summary(view_bets)
rp = B.real_price_clv_summary(view_bets)
adh = B.stake_adherence(view_bets)

# --- Summary ----------------------------------------------------------------
C.section_header("📈", "Performance")
m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("Record · " + (", ".join(_cats) if _cats else "every bet"), f"{s['wins']}-{s['losses']}",
          help=f"{s['open']} open, {s['settled']} settled. Dec 2: the categories picked above — Track record and Model "
               "performance count every bet, so their totals differ.")
m2.metric("Profit", f"${s['profit']:,.2f}")
m3.metric("ROI", f"{s['roi']:+.1f}%" if s["roi"] is not None else "—")
# Headline CLV is REAL-PRICE ONLY: a bet whose entry odds were the model's own fair price can't say
# whether you beat the market, so it's left out here (it still counts toward record/profit/ROI).
m4.metric("Avg CLV (real prices)", f"{rp['avg_clv']:+.2f}%" if rp["avg_clv"] is not None else "—",
          help=f"Over {rp['clv_n']} bets logged at a real book price with a closing line captured "
               f"({rp['n_real_price']} of {rp['n_total']} bets were logged at a real price). "
               f"All-bets CLV including fair-price rows: "
               f"{(format(s['avg_clv'], '+.2f') + '%') if s['avg_clv'] is not None else '—'}.")
m5.metric("Beat-close rate", f"{rp['beat_close_rate']:.0f}%" if rp["beat_close_rate"] is not None else "—",
          help="Share of real-price bets where you got a better price than the close. >50% is the goal.")
m6.metric("Followed sizing", f"{adh['rate']:.0f}%" if adh["rate"] is not None else "—",
          help=f"Of {adh['n_measured']} bets with a platform-suggested stake, how many you staked "
               f"within 10% (or $0.50) of it. Over: {adh['n_over']} · under: {adh['n_under']}.")
try:                                                            # Nov 24: with the model vs. your own calls
    _ms = B.model_split(view_bets)
    def _ln(d):
        if not d["settled"]:
            return "no settled bets"
        return (f"{d['wins']}-{d['losses']}, ${d['profit']:+,.2f}"
                + (f" ({d['roi']:+.1f}% ROI)" if d["roi"] is not None else ""))
    st.caption(f"🧭 **With the model** (🃏 Bet and 🧪 Tracking picks): {_ln(_ms['with'])} · "
               f"**Info-only leans** (ticked from a board without a tested tag): {_ln(_ms['lean'])} · "
               f"**Your own calls** (no model chance, or the model leaned the other way): {_ln(_ms['own'])}. "
               "Sticking with the model means the first group, not every lean — only 💰 / 🎯 tags have passed testing.")
except Exception:                                               # noqa: BLE001
    pass

# Nov 24 (owner): "metrics that show me how these specific picks are performing ... a dashed line that shows what a
# profitable baseline looks like" -- the 🃏 / 🧪 groups, the model's and his own, against a +5% pace
with st.expander("📈 How the 🃏 Bet and 🧪 Tracking picks are doing — against a profitable pace", expanded=True):
    try:
        import picks_performance as _PP
        import props_engine as _PEpp
        _PP.render(_PEpp._et_today(), bets=B.list_bets())
    except Exception as _exc:                                   # noqa: BLE001
        st.caption(f"(Pick performance unavailable: {type(_exc).__name__})")
if rp["n_total"] and rp["n_real_price"] < rp["n_total"]:
    st.caption(f"ℹ️ {rp['n_total'] - rp['n_real_price']} bet(s) here weren't logged at a real book "
               "price (model fair price, or logged before price-source tracking), so they're "
               "excluded from CLV.")

if rp["clv_n"] == 0:
    st.caption("💡 Enter **closing odds** when you settle bets below to unlock CLV — it's the "
               "fastest signal that you're beating the market, long before ROI stabilizes.")
 
# --- Open bets: settle ------------------------------------------------------
open_bets = [b for b in bets if not b.get("result")]
if open_bets:
    C.section_header("📝", f"Open bets ({len(open_bets)}) — enter closing odds & result, then save")

    # Auto-settle, added directly on request: betlog.py's own player_id column was added
    # specifically "for automated result settlement" (see its own schema comment) referencing
    # retro.py's existing grading machinery -- this is what actually uses it, wired to real,
    # already-tested logic (bet_settlement.py) rather than left as unused schema groundwork.
    # MLB ONLY FOR NOW, same honest scope as several other features on this platform.
    if _active.key == "MLB":
        st.markdown("**🔄 Auto-settle open bets**")
        st.caption("Checks each open bet's real game against the real MLB schedule and, only "
                  "for a game already confirmed Final, fills in the real result — win, loss, "
                  "push, or void (a real scratch/DNP settles as void, not a loss). Never "
                  "touches a bet whose game is still in progress. Shows a real preview below "
                  "before anything is saved — nothing changes in the Bet Log until you "
                  "explicitly confirm. Doesn't touch closing odds — enter those in the table "
                  "below same as always, auto-settle only fills in the real result.")
        if st.button("🔍 Check for settleable bets"):
            with st.spinner("Checking real schedules and box scores..."):
                st.session_state["settlement_plan"] = bet_settlement.build_settlement_plan(open_bets)

        plan = st.session_state.get("settlement_plan")
        if plan:
            proposed = plan["proposed"]
            still_pending = plan["still_pending"]
            unresolved = plan["unresolved"]

            if proposed:
                st.markdown(f"**{len(proposed)} bet(s) ready to settle:**")
                preview_df = pd.DataFrame(proposed)[["description", "old_result", "new_result"]]
                preview_df.columns = ["Bet", "Current", "New result"]
                _cl.auto_table(preview_df, hide_index=True, width="stretch")
                if st.button(f"✅ Confirm and apply {len(proposed)} settlement(s)", type="primary"):
                    n = bet_settlement.apply_settlement_plan(proposed)
                    st.session_state.pop("settlement_plan", None)
                    st.success(f"Settled {n} bet(s). Enter closing odds below if you have them, "
                              "then save.")
                    st.rerun()
            else:
                st.caption("Nothing is settleable right now — check the sections below for why.")

            if still_pending:
                with st.expander(f"⏳ {len(still_pending)} still pending — game not Final yet"):
                    _cl.auto_table(pd.DataFrame(still_pending)[["description", "game", "status"]]
                                .rename(columns={"description": "Bet", "game": "Game", "status": "Status"}),
                                hide_index=True, width="stretch")
            if unresolved:
                with st.expander(f"❓ {len(unresolved)} couldn't be auto-settled — needs manual entry"):
                    _cl.auto_table(pd.DataFrame(unresolved)[["description", "reason"]]
                                .rename(columns={"description": "Bet", "reason": "Why"}),
                                hide_index=True, width="stretch")

                    # Retroactive player-ID backfill — the other half of the same real gap the
                    # Log a bet form's own player search already fixes going forward. Only
                    # offered for bets whose reason is specifically the missing-player_id one:
                    # attaching a player_id wouldn't fix a different problem (a game that
                    # couldn't be matched at all, say), so those aren't listed here.
                    fixable = [u for u in unresolved if "no player_id" in u.get("reason", "")]
                    if fixable:
                        st.markdown("**🔗 Attach a real player ID to one of these**")
                        fix_options = {f"{u['description']} (bet #{u['bet_id']})": u for u in fixable}
                        fix_choice = st.selectbox("Which bet?", list(fix_options.keys()),
                                                  key="backfill_bet_choice")
                        target = fix_options[fix_choice]

                        bc1, bc2 = st.columns([3, 1])
                        with bc1:
                            backfill_query = st.text_input(
                                "Search for the real player", placeholder="e.g. Wade Meckler",
                                key="backfill_search_query", label_visibility="collapsed")
                        with bc2:
                            backfill_clicked = st.button("🔍 Search", key="backfill_search_button",
                                                         width="stretch")
                        if backfill_clicked and backfill_query.strip():
                            st.session_state["backfill_search_results"] = E.search_players(backfill_query)
                        backfill_results = st.session_state.get("backfill_search_results") or []
                        if backfill_clicked and not backfill_results:
                            st.caption("No real matches found — try a different spelling.")
                        if backfill_results:
                            backfill_labels = [
                                f"{r['name']} — {r['team'] or 'no current team'} ({r['position'] or '?'})"
                                f"{'' if r['active'] else '  [inactive]'}"
                                for r in backfill_results
                            ]
                            backfill_idx = st.selectbox(
                                "Real matches — pick the right one", range(len(backfill_results)),
                                format_func=lambda i: backfill_labels[i], key="backfill_pick")
                            if st.button("✅ Attach this player ID", key="backfill_attach_button",
                                        type="primary"):
                                chosen = backfill_results[backfill_idx]
                                B.update_bet(target["bet_id"], player_id=chosen["id"])
                                st.session_state.pop("settlement_plan", None)
                                st.session_state.pop("backfill_search_results", None)
                                st.success(f"Attached {chosen['name']} (ID {chosen['id']}) to "
                                          f"bet #{target['bet_id']}. Click 'Check for settleable "
                                          f"bets' again to see if it now settles.")
                                st.rerun()
        st.divider()
    elif PS.supported(_active.key):
        st.markdown("**🔄 Auto-settle open bets**")
        st.caption("Grades each open player prop against ESPN's final box score — the same grading the Postgame "
                   "Review uses — matching the player by name. A game that isn't final stays pending; a player "
                   "missing from the box (a DNP, or a different spelling) is listed for you to settle. Nothing "
                   "changes until you confirm.")
        if st.button("🔍 Check for settleable bets", key="ps_check"):
            with st.spinner("Checking ESPN box scores..."):
                st.session_state["prop_settlement_plan"] = PS.build_plan(open_bets, _active.key)
        pplan = st.session_state.get("prop_settlement_plan")
        if pplan:
            if pplan["proposed"]:
                st.markdown(f"**{len(pplan['proposed'])} bet(s) ready to settle:**")
                _cl.auto_table(pd.DataFrame(pplan["proposed"])[["description", "actual", "new_result"]]
                             .rename(columns={"description": "Bet", "actual": "Actual", "new_result": "Result"}),
                             hide_index=True, width="stretch")
                if st.button(f"✅ Confirm and apply {len(pplan['proposed'])} settlement(s)", type="primary",
                             key="ps_apply"):
                    for p_ in pplan["proposed"]:
                        B.update_bet(int(p_["bet_id"]), result=p_["new_result"])
                    st.session_state.pop("prop_settlement_plan", None)
                    st.success(f"Settled {len(pplan['proposed'])} bet(s).")
                    st.rerun()
            else:
                st.caption("Nothing is settleable right now — see below for why.")
            if pplan["still_pending"]:
                with st.expander(f"⏳ {len(pplan['still_pending'])} still pending"):
                    _cl.auto_table(pd.DataFrame(pplan["still_pending"])[["description", "why"]]
                                 .rename(columns={"description": "Bet", "why": "Why"}), hide_index=True,
                                 width="stretch")
            if pplan["unresolved"]:
                with st.expander(f"❓ {len(pplan['unresolved'])} need a person"):
                    _cl.auto_table(pd.DataFrame(pplan["unresolved"])[["description", "why"]]
                                 .rename(columns={"description": "Bet", "why": "Why"}), hide_index=True,
                                 width="stretch")
        st.divider()
    else:
        st.caption(f"Auto-settle isn't available for {_active.label} yet. Use **Quick settle** below or the table.")

    # Quick settle (Oct 31): plain controls -- pick bets, pick a result, save. The table below needs a double-click
    # per cell; this doesn't.
    with st.form("quick_settle", clear_on_submit=True):
        st.markdown("**⚡ Quick settle**")
        q1, q2 = st.columns([3, 1])
        with q1:
            q_ids = st.multiselect(
                "Bets", [int(b["id"]) for b in open_bets], key="qs_ids",
                format_func=lambda i: next((f"#{b['id']} {b.get('player') or ''} {b.get('market') or ''} "
                                            f"{b.get('side') or ''} {'' if b.get('line') is None else b.get('line')}"
                                            f"{' · ' + str(b.get('ticket')) if b.get('ticket') else ''}"
                                            for b in open_bets if int(b['id']) == i), f"#{i}"))
        with q2:
            q_res = st.selectbox("Result", ["win", "loss", "push", "void"], key="qs_result")
        if st.form_submit_button("Settle selected"):
            for i in q_ids:
                B.update_bet(int(i), result=q_res)
            if q_ids:
                st.success(f"Marked {len(q_ids)} bet(s) as {q_res}.")
                st.rerun()

    odf = pd.DataFrame(open_bets)[["id", "player", "market", "side", "line", "entry_odds",
                                   "model_prob", "stake", "close_odds", "result", "cashed_out_amount"]]
    edited = st.data_editor(
        odf, hide_index=True, width="stretch", key="settle_editor",
        disabled=["id", "player", "market", "side", "line", "entry_odds", "model_prob", "stake"],
        column_config={
            "close_odds": st.column_config.NumberColumn("Closing odds", help="The price at game time / close."),
            "result": st.column_config.SelectboxColumn("Result", options=["", "win", "loss", "push", "void"]),
            "model_prob": st.column_config.NumberColumn("Model %", format="%.2f"),
            "cashed_out_amount": st.column_config.NumberColumn(
                "Cashed out ($)", help="If you cashed this bet out early, enter what you actually "
                "received here. Leave blank if you held it — a blank is not the same as a $0 "
                "cash-out. You can enter this before the bet is graded; once the real result comes "
                "in (auto-settle or manual), the Cash-out vs. held report below can compare what "
                "you actually took against what holding would have paid."),
        },
    )
    _cl.picker_for(pd.DataFrame(open_bets), key=str("settle_editor") + "__card")   # Dec 2: its rows open their cards
    if st.button("💾 Save settlements", type="primary"):
        n = 0
        for _, r in edited.iterrows():
            co = None if pd.isna(r["close_odds"]) else int(r["close_odds"])
            res = r["result"] or None
            cashed_out = None if pd.isna(r["cashed_out_amount"]) else float(r["cashed_out_amount"])
            B.update_bet(int(r["id"]), close_odds=co, result=res, cashed_out_amount=cashed_out)
            n += 1
        st.success(f"Saved {n} bet(s).")
        st.rerun()
 
# --- Calibration ------------------------------------------------------------
C.section_header("📐", "Calibration — do your probabilities tell the truth?")
# 20 bins = 5-point-wide buckets. Prop probabilities cluster in roughly 55-75%, so the old 20-point
# buckets lumped nearly every bet into one or two points and couldn't tell whether the model's
# shading is right. Same category filter as the headline, so this reads the MODEL's calibration.
cal = B.calibration(view_bets, n_bins=20)
settled_n = s["settled"]
if settled_n < 20:
    st.caption(f"Only {settled_n} settled bets so far. Calibration needs volume to mean anything "
               "— aim for 50+ before reading much into the curve.")
if cal:
    fig, ax = plt.subplots(figsize=(3.6, 3.0), dpi=110)
    ax.plot([0, 1], [0, 1], "--", color="gray", label="perfect calibration", linewidth=1)
    xs = [c["predicted"] for c in cal]
    ys = [c["actual"] for c in cal]
    ns = [c["n"] for c in cal]
    ax.scatter(xs, ys, s=[max(25, n * 8) for n in ns], color="#2563eb", alpha=0.75, zorder=3)
    for c in cal:
        ax.annotate(f"n={c['n']}", (c["predicted"], c["actual"]),
                    textcoords="offset points", xytext=(6, -4), fontsize=7)
    ax.set_xlabel("Model predicted probability", fontsize=8)
    ax.set_ylabel("Actual win rate", fontsize=8)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_title("Reliability curve", fontsize=9)
    ax.tick_params(labelsize=7)
    ax.legend(loc="upper left", fontsize=7)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    _cc, _ = st.columns([2, 3])          # cap width to ~40% of the page
    with _cc:
        try:
            st.pyplot(fig, width="content")
        except TypeError:
            st.pyplot(fig)
    plt.close(fig)
    st.caption("Points on the dashed line = well-calibrated. Points BELOW = overconfident "
               "(your 70%s aren't hitting 70%). Points ABOVE = underconfident. This is the chart "
               "that catches a model lying to you — like a phantom 90% that never cashes.")
else:
    st.caption("No settled bets yet — settle some above to build the calibration curve.")
 
# --- Parlay vs straight bets -----------------------------------------------
st.divider()
C.section_header("🎫", "Parlay vs straight bets")
tickets = B.group_tickets(bets)
multi = {t: legs for t, legs in tickets.items() if len(legs) > 1}
# Nov 10: older tickets whose winning legs were never priced can't be compared -- hidden here (not deleted: they stay
# in the log and the P/L)
_unpriced = {t for t, legs in multi.items()
             if any(not B.is_parlay_header(L) and B._result(L) == "win" and B.leg_price(L) is None for L in legs)}
multi = {t: legs for t, legs in multi.items() if t not in _unpriced}
if not multi:
    st.caption("Tag the legs of a parlay with the same ticket name (in the log form above) and "
               "this compares the parlay to betting the same money as straight singles.")
else:
    st.caption("For each parlay, this shows what it paid (or lost) versus betting the **same total "
               "money** as straight singles, split evenly across the legs. The honest lesson, in dollars.")
    if _unpriced:
        st.caption(f"{len(_unpriced)} older ticket(s) hidden here — their legs' prices weren't saved, so they can't be "
                   "compared. They're still in your log and P/L.")
    pick = st.selectbox("Ticket", sorted(multi.keys()))
    legs = multi[pick]
    _hdr = next((L for L in legs if B.is_parlay_header(L)), None)
    default_stake = (float(_hdr.get("stake") or 0) if _hdr else round(sum(L.get("stake") or 0 for L in legs), 2)) \
        or 10.0
    pstake = st.number_input("What you risked on this parlay ($)", min_value=0.5,
                             value=float(default_stake), step=0.5)
    # Nov 10: legs logged without their own price can be priced here (and saved), so the comparison isn't "pending"
    _overrides = st.session_state.setdefault("pvs_prices", {})
    cmp = B.compare_parlay_vs_singles(legs, pstake, _overrides)
    if cmp:
        a, b = st.columns(2)
        a.metric(f"Parlay ({cmp['parlay_american']:+.0f})" if cmp["parlay_american"] else "Parlay",
                 f"${cmp['parlay_pnl']:+.2f}" if cmp["parlay_pnl"] is not None else "pending",
                 help=f"All {cmp['n']} legs must hit. Status: {cmp['status']}")
        b.metric(f"Same ${cmp['parlay_stake']:.0f} as singles",
                 f"${cmp['singles_pnl']:+.2f}" if cmp["singles_pnl"] is not None else "pending",
                 delta=f"{cmp['difference']:+.2f} vs parlay" if cmp["difference"] is not None else None,
                 help=f"${cmp['per_leg_stake']:.2f} on each leg as a straight bet")
        if cmp["difference"] is not None:
            if cmp["difference"] > 0:
                st.success(f"Straight singles would have returned **${cmp['difference']:+.2f} more** "
                           f"than the parlay on this ticket.")
            else:
                st.info(f"This time the parlay beat singles by **${-cmp['difference']:.2f}** — the "
                        f"upside case, when every leg hits. It's the rarer outcome.")
        legdf = pd.DataFrame(cmp["legs"])
        legdf["as single"] = legdf["pnl"].apply(lambda v: f"${v:+.2f}" if v is not None and v == v else "—")
        unpriced = [L for L in cmp["legs"] if L.get("entry_odds") is None and L.get("result") == "win"]
        if unpriced:
            st.caption(f"{len(unpriced)} winning leg(s) were logged without their own price, so they can't be valued "
                       "as singles. Type each one's price from your slip in **Price** and press Save.")
            ed = st.data_editor(
                legdf[["id", "player", "market", "side", "line", "entry_odds", "result", "as single"]]
                .rename(columns={"entry_odds": "Price"}),
                hide_index=True, width="stretch", key=f"pvs_ed_{pick}",
                disabled=["id", "player", "market", "side", "line", "result", "as single"],
                column_config={"id": None, "Price": st.column_config.NumberColumn(format="%+d")})
            _cl.picker_for(pd.DataFrame(cmp["legs"]), key=str(f"pvs_ed_{pick}") + "__card")   # Dec 2: its rows open their cards
            new = {int(r["id"]): float(r["Price"]) for r in ed.to_dict("records")
                   if r.get("Price") is not None and r["Price"] == r["Price"]}
            if st.button("💾 Save leg prices", key=f"pvs_save_{pick}"):
                saved = 0
                for L in legs:
                    if L.get("id") in new and B.leg_price(L) is None:
                        B.update_bet(L["id"], entry_odds=new[L["id"]])
                        saved += 1
                _overrides.update(new)
                st.success(f"Saved {saved} price(s).")
                st.rerun()
        else:
            _cl.auto_table(
                legdf[["player", "market", "side", "line", "entry_odds", "result", "as single"]]
                .rename(columns={"entry_odds": "Price"})
                .style.format({"line": "{:.1f}", "Price": "{:+.0f}"}, na_rep="—"),
                hide_index=True, width="stretch")

# --- Cash-out vs. held --------------------------------------------------------
st.divider()
C.section_header("💵", "Cash-out vs. held")
st.caption("An honest measure of something this community jokes about a lot — is cashing out "
          "early actually costing money, or actually saving it? For every bet with a cash-out "
          "amount logged (in the settle table above) whose real result has since come in, this "
          "compares what you actually walked away with against what holding to the end would "
          "have paid. Log the cash-out amount while the bet is still open — once it's graded and "
          "drops out of the settle table above, there's currently no way to add one retroactively.")
co_report = B.cash_out_vs_held(bets)
if co_report["n"] == 0:
    st.caption("No graded cash-outs yet. Enter a cash-out amount on an open bet above, then once "
              "its real result is in (auto-settle or manual), it shows up here.")
else:
    a, b = st.columns(2)
    a.metric("Actually realized (cash-outs)", f"${co_report['total_actual_pnl']:+.2f}",
             help=f"Across {co_report['n']} graded cash-out(s) — what was actually taken.")
    b.metric("Would've realized (held to the end)", f"${co_report['total_held_pnl']:+.2f}",
             delta=f"{-co_report['net_value_of_cashing_out']:+.2f} vs actual",
             help="What the same bets would have paid had every one been held to its real result.")
    net = co_report["net_value_of_cashing_out"]
    if net < 0:
        st.success(f"Cashing out has net **saved ${-net:.2f}** across these bets compared to "
                   f"holding every one to the end.")
    elif net > 0:
        st.info(f"Holding to the end would have net **paid ${net:.2f} more** across these bets — "
                f"the real cost of the cash-out habit, in dollars, not a feeling.")
    else:
        st.caption("A wash so far — cashing out and holding have netted the same across these bets.")
    codf = pd.DataFrame(co_report["rows"])
    _cl.auto_table(
        codf[["game", "player", "market", "stake", "cashed_out_amount", "actual_pnl",
             "held_pnl", "difference", "final_result"]]
        .rename(columns={"cashed_out_amount": "Cashed out ($)", "actual_pnl": "Actual P&L",
                         "held_pnl": "P&L if held", "difference": "Held − actual",
                         "final_result": "Real result"})
        .style.format({"stake": "${:.2f}", "Cashed out ($)": "${:.2f}", "Actual P&L": "${:+.2f}",
                       "P&L if held": "${:+.2f}", "Held − actual": "${:+.2f}"}),
        hide_index=True, width="stretch")

 
# --- Full ledger ------------------------------------------------------------
st.divider()
C.section_header("📖", "Ledger")
df = pd.DataFrame(bets)
df["CLV%"] = df.apply(lambda r: B.clv_pct(r.get("entry_odds"), r.get("close_odds")), axis=1)
df["P&L"] = df.apply(lambda r: B.bet_pnl(r), axis=1)
cols = ["slate_date", "game", "player", "market", "side", "line", "entry_odds", "model_prob",
        "stake", "book", "close_odds", "CLV%", "result", "P&L", "ticket"]
show = df[[c for c in cols if c in df.columns]]
_cl.auto_table(
    show.style.format({"model_prob": "{:.2f}", "CLV%": "{:+.1f}", "P&L": "${:+.2f}",
                       "line": "{:.1f}", "stake": "${:.2f}", "entry_odds": "{:.0f}",
                       "close_odds": "{:.0f}"}, na_rep="—")
    .theme_gradient(cmap="RdYlGn", subset=["CLV%"]),
    width="stretch", hide_index=True)
 
with st.expander("Why CLV is the metric that matters"):
    st.markdown(
        """
**Closing Line Value (CLV)** is how much better your price was than the line's *close*. If
you bet a prop at +120 and it closes at +100, you beat the close — positive CLV.
 
It matters because the **closing line is the market's most accurate estimate**, sharpened by
all the money bet right up to game time. Consistently beating it is the clearest evidence you
have a real edge — and unlike ROI, which is buried in variance and takes a full season to
trust, CLV shows up in **weeks**. A bettor with positive long-run CLV is almost always a
long-run winner, even through cold streaks.
 
So the order of proof is: **beat-close rate > 50% and positive avg CLV first** (you're getting
good numbers), then **calibration** (your probabilities are honest), then **ROI** (the money
follows). Track CLV from bet #1.
"""
    )
