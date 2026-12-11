"""
Analyst Desk — the day's action, read like a commentator, a handicapper and a data analyst, with a
public scoreboard that keeps it honest.

What it does: scans the day's board for ANGLES (model vs market, a soft book, a form run, a role
surge, team momentum, regression due, line movement), calls out where several independent angles
agree on a play the headline ranking doesn't surface (a "hidden gem"), and writes the day up in
words. Every call is LOCKED the first time it is published and graded afterwards, so the Proof tab
shows which angles actually hold up — the claim is predictability and repeatability, not a promise
of profit. See analyst.py / analyst_ledger.py for the rules.
"""

import card_links as _cl  # Dec 2: every table opens its player / game card
import os
from datetime import datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import analyst as A
import analyst_context as AC
import analyst_calibration as CAL
import analyst_ledger as AL
import analyst_tools as AT
import best_bets_data as BBD
import components as C
import log_ui as LU
import line_history
import props_engine as PE
import sports
from streamlit_page_cache import compute_once

_active = sports.active()
E = _active.engine

C.base_css()
C.page_header("🎙️", "Analyst Desk",
              f"The day's action read like a commentator, a handicapper and a data analyst — and a "
              f"scoreboard that keeps it honest — {_active.icon} {_active.label}")

if not sports.require_live_engine("Analyst Desk"):
    st.stop()
if not _active.has_projections:
    st.info("🥊 The Analyst Desk reads counting-stat boards, so it doesn't apply to UFC — head to "
            "**UFC Fight Card** in the sidebar.")
    st.stop()

eastern = pytz.timezone("US/Eastern")
today_str = datetime.now(eastern).strftime("%Y-%m-%d")


def _secret(name: str):
    try:
        v = st.secrets.get(name)
    except Exception:                                  # noqa: BLE001
        v = None
    return (str(v).strip() if v else None) or os.environ.get(name)


def _is_owner() -> bool:
    """Only the owner deployment writes the record, posts to Discord or spends the AI key; the public build
    is read-only (see streamlit_app.py: AUDIENCE)."""
    try:
        return st.secrets.get("AUDIENCE", "owner") == "owner"
    except Exception:                                  # noqa: BLE001 — no secrets file = a local/owner run
        return True


is_owner = _is_owner()


# --- controls ----------------------------------------------------------------
target = st.date_input("Slate date", datetime.now(eastern))
date_str = target.strftime("%Y-%m-%d")
C.season_notice(_active.key, date_str)
_books_key = f"_analyst_books_{_active.key}_{date_str}"
preferred_book = BBD.render_book_selector(key_prefix=f"{_active.key.lower()}_analyst",
                                          available_books=st.session_state.get(_books_key))
st.session_state[f"_preferred_book_{_active.key.lower()}"] = preferred_book     # shared with the other pages
book_name = BBD.O.book_label(preferred_book)


# --- the board ---------------------------------------------------------------
def _load_board(sport_key: str, d: str, book: str):
    if sport_key == "MLB":
        plays, meta, books = BBD.load_mlb_best_bets_board(d, E.FIP_CONSTANT_DEFAULT, book, None, None)
    else:
        plays, meta, books = BBD.load_generic_best_bets_board(sport_key, d, book)
    return plays, meta, books


with st.spinner("Reading the slate..."):
    try:
        plays, meta, available_books = compute_once(f"analyst_{_active.key}", _load_board, _active.key, date_str, preferred_book)
    except Exception:                                  # noqa: BLE001
        st.warning(f"No slate data available for {_active.label} on {date_str}. "
                   "Normal during the off-season — try a date when games are scheduled.")
        st.stop()

if not plays:
    st.info(f"No {_active.label} plays found for {date_str}. Try a different date or switch sports.", icon="📅")
    st.stop()
if available_books and st.session_state.get(_books_key) != available_books:
    st.session_state[_books_key] = available_books          # the selector then lists the books that really posted lines
    st.rerun()

plays, meta = C.scope_plays(_active.key, _active.label, plays, meta, date_str, key="analyst_scope")

# --- Time slot + Game filters (same shape as the other pages), and the order the lists use ---
_with_day = C.scope_is_week(_active.key)
times = A.game_times(meta, with_day=_with_day)
for _p in plays:                                       # a game missing from meta still gets a time from its plays
    times.setdefault(_p.get("Game"), A.time_info(_p.get("GameDate"), _with_day))
_chrono = lambda g: A.chrono_key(times[g]["slot"], times[g]["start"])
slots_present = sorted({t["slot"] for t in times.values()}, key=lambda s: sports.SLOT_ORDER.get(s, 9))
f1, f2, f3 = st.columns([1, 2, 1])
with f1:
    slot_pick = st.selectbox("Time slot", ["All slate"] + slots_present)
games_in_slot = sorted((g for g, t in times.items() if slot_pick == "All slate" or t["slot"] == slot_pick), key=_chrono)
ALL_GAMES = "All games in this slot"
with f2:
    game_pick = st.selectbox("Game", [ALL_GAMES] + games_in_slot,
                             format_func=lambda g: g if g == ALL_GAMES else f"{times[g]['kickoff']} — {g}")
with f3:
    order = st.radio("Order by", ["Start time", "Strongest first"], horizontal=True)
view_games = games_in_slot if game_pick == ALL_GAMES else [game_pick]
view_set = set(view_games)
C.weather_note(_active.key, date_str, view_games)                # Nov 8: kickoff weather (football)

# Odds (soft-price angle). Fail-soft: no key or a failed fetch just means that angle stays quiet.
offers, offers_note = None, None
api_key = BBD.get_odds_api_key()
if not api_key:
    offers_note = "no Odds API key is configured, so the soft-price angle is off"
else:
    try:
        offers = (BBD.fetch_mlb_offers(date_str, api_key) if _active.key == "MLB"
                  else BBD.fetch_generic_offers(_active.key, date_str, api_key))
    except Exception as exc:                           # noqa: BLE001
        offers_note = f"the odds fetch failed ({str(exc)[:90]}), so the soft-price angle is off"
        offers = None
    else:
        if not offers:
            offers_note = "no player props are posted yet, so the soft-price angle is quiet"

# Independent evidence (analyst_context.py): the point spread and game total, and what each opponent has allowed.
# Both come from data the model's own percentage does not use. OFF BY DEFAULT: each reads fresh data (one odds request
# per game; every opponent's recent games), which can take a minute or more the first time, so the Desk opens fast and
# the owner opts in. Results are cached for 15 minutes. Fail-soft: a missing source only means fewer angles.
@st.cache_data(ttl=900, show_spinner=False, max_entries=16)
def _cached_game_env(sport_key: str, d: str, _meta, _api_key, odds_sport_key: str):
    return AC.load_game_env(sport_key, d, _meta, _api_key, odds_sport_key)


@st.cache_data(ttl=900, show_spinner=False)
def _cached_matchups(sport_key: str, d: str):
    return AC.shared_matchups(sport_key, d, E, _active.projections)   # Nov 29: saved by the lock run (26 s cold, NBA)


ev1, ev2 = st.columns(2)
with ev1:
    use_script = st.checkbox("Add game-script evidence (spread & total)", value=True, key="analyst_script",
                             help="Adds the point spread and game total as a separate kind of evidence. Reads one odds request per game "
                                  "(extra Odds API credits); cached for 15 minutes.")
with ev2:
    use_matchup = st.checkbox("Add opponent-matchup evidence", value=True, key="analyst_matchup",
                              help="Adds what each opponent has allowed at the stat, from the Hot Hand Engine's own numbers. Reads every "
                                   "opponent's recent games, so the first load can take a minute or more; cached for 15 minutes.")
game_env: dict = {}
matchups: dict = {}
context_notes: list = []
if use_script:
    with st.spinner("Reading the spreads and totals..."):
        game_env, _env_note = _cached_game_env(_active.key, date_str, meta, api_key, _active.odds_sport_key)
    context_notes.append(_env_note)
if use_matchup:
    with st.spinner("Reading opponent matchups (the first time can take a minute)..."):
        matchups, _mu_note = _cached_matchups(_active.key, date_str)
    context_notes.append(_mu_note)
context_notes = [n for n in context_notes if n]

# --- learn from the record, scan, lock ---------------------------------------
# ONE read of this sport's ledger per run (each read is a network round trip on the cloud database); the settled set, the
# market-move board, today's locked calls and the "most recent" list below are all cut from it.
sport_rows = AL.fetch_calls(sport=_active.key)
history = [r for r in sport_rows if r.get("hit") is not None]
weights = A.learned_weights(history)
# Nov 4: the record corrects the ranking -- calls are ranked and gem-gated on the record-corrected chance (when the
# sport's correction passed its held-out test), and market + sides that have clearly underdelivered are flagged cold.
_scan_curve = CAL.corrected_for_sport(history)
_cold = A.cold_markets(history)


def _line_index(sport_key: str, since: str):
    """Nov 30: line_history keeps one shared copy (5 min) that the background warm-up loads ahead of time."""
    return line_history.sport_index(sport_key, since)


# Nov 21 (page audit: 14 days of captures took 700 MB here): today's calls only need today's and yesterday's moves
_since = (datetime.now(eastern) - timedelta(days=2)).strftime("%Y-%m-%d")
try:
    _line_idx = _line_index(_active.key, _since)         # every snapshot in one query, not one query per play
except Exception:                                      # noqa: BLE001 — line movement is context, never a reason to break the page
    _line_idx = {}


_line_rows = A.history_lookup(_line_idx, _active.market_map)   # Nov 7: stored by odds market key + lowercase side


# Nov 17 audit: the desk publishes and locks calls to a public record, so it calls only plays the model's tested rules
# don't pass on -- one answer across the site (a ⚪ No edge play is never a desk call).
plays = [p for p in plays if p.get("Use") is None or not PE.is_pass(p.get("Use"))]
calls = A.scan(plays, _active.key, date_str, offers=offers, odds_map=_active.market_map,
               history_fn=_line_rows, weights=weights, expect_book_lines=bool(offers),
               times=times, with_day=_with_day, book=preferred_book, game_env=game_env, matchups=matchups,
               calibrator=_scan_curve, cold=_cold, history_limit=len(plays))   # the index is in memory: check every play
lines_posted = bool(offers)
# Only calls the selected book really posts, at the model's own line, are ever suggested or locked -- and never a
# market + side the record has shown to be cold.
loggable_calls = [c for c in calls if c["book_state"] == A.STATE_POSTED and not c.get("cold")]

locked_note = ""
_ledger_changed = False                                # set when this run wrote to the ledger, so it is re-read once, below
if is_owner and loggable_calls:
    sig = (_active.key, date_str, len(loggable_calls), hash(tuple(c["key"] for c in loggable_calls)))
    if st.session_state.get("_analyst_logged") != sig:
        try:
            new = AL.record_calls(loggable_calls, today_str)
            st.session_state["_analyst_logged"] = sig
            if new:
                locked_note = f"{new} new call(s) locked to the record."
                _ledger_changed = True
        except Exception as exc:                       # noqa: BLE001
            locked_note = f"⚠️ Couldn't write to the record ({str(exc)[:90]}) — calls below are not being tracked."

# Note the latest pre-game line/price for calls already locked, so the market's move since the lock can be
# measured (closing-line tracking). Best effort: it never changes a locked call.
# Skipped when nothing about the marks changed since this session's last run (a rerun from a filter click), so a click
# doesn't rewrite hundreds of rows.
if is_owner and loggable_calls:
    _mark_sig = (_active.key, date_str, tuple((c["key"], c.get("line"), c.get("price"), c.get("book_state")) for c in loggable_calls))
    if st.session_state.get("_analyst_marked") != _mark_sig:
        try:
            AL.mark_calls(loggable_calls, today_str)
            st.session_state["_analyst_marked"] = _mark_sig
            _ledger_changed = True
        except Exception:                              # noqa: BLE001
            pass

# Grade earlier days that are still open (a few per visit, so a cold page stays quick).
settle_note = ""


@st.cache_data(ttl=1800, show_spinner=False)
def _results_for(sport_key: str, d: str):
    """Actual results for one earlier day, cached: while a day's results aren't published yet this used to be re-read on
    every click (for the NFL, a whole week's player table)."""
    return E.get_player_results(d)


try:
    _open_days = sorted({r["date"] for r in sport_rows if not r.get("settled_at") and r["date"] < today_str}) if is_owner else []
    _res = AL.settle_open_days(_active.key, _open_days, lambda d: _results_for(_active.key, d))
    for d, res in sorted(_res["days"]):
        voids = f" ({res['voids']} void — player didn't play)" if res["voids"] else ""
        settle_note = (settle_note + f" Graded {res['settled']} call(s) from {d}{voids}.").strip()
    if _res["waiting"]:
        _w = sorted(_res["waiting"])
        settle_note = (settle_note + f" {len(_w)} earlier day(s) are still waiting for results to be published "
                                     f"(oldest {_w[0]}); those calls stay open until the stats arrive.").strip()
except Exception as exc:                               # noqa: BLE001
    settle_note = f"⚠️ Grading earlier calls hit a problem ({str(exc)[:90]})."

if settle_note or _ledger_changed:
    sport_rows = AL.fetch_calls(sport=_active.key)
    history = [r for r in sport_rows if r.get("hit") is not None]

# A corrected chance, shown beside the stated one — only for a sport whose correction beat the stated numbers on recent calls
# it was not fitted on (analyst_calibration.py). It never changes a lock, a rule or a published number.
_adj_model = CAL.corrected_for_sport(history)

captions = [t for t in (locked_note, settle_note) if t]
if _adj_model:
    captions.append("Adjusted = the stated chance corrected for how this sport's calls have actually hit so far (tested on recent "
                    "calls it was not fitted on). The locks and the Model number are unchanged")
if offers_note:
    captions.append(f"Heads up: {offers_note}.")
for _n in context_notes:
    captions.append(f"Heads up: {_n}.")
if _cold:
    captions.append("Cold markets (kept off the card until their record recovers): " + "; ".join(
        f"{m} {sd} — {v['hit']:.0%} hit vs {v['said']:.0%} stated over {v['n']}" for (m, sd), v in sorted(_cold.items())))
if captions:
    st.caption(" · ".join(captions))

board = A.scoreboard(history)
clv_rows = AT.clv_board(sport_rows)
# Everything below is the VIEW: the calls for the games picked above. (Logging and grading above always
# use the whole slate, so a filter never changes what is on the record.)
view_calls = [c for c in calls if c["game"] in view_set]
if order == "Start time":
    view_calls = sorted(view_calls, key=lambda c: A.chrono_key(c["slot"], c["start"], -c["score"]))
sug_calls = [c for c in view_calls if c["bettable"] and not c.get("cold")]   # what the desk will actually suggest
off_calls = [c for c in view_calls if not c["bettable"]]      # angles that exist, but not at this book
notes = {g: n for g, n in A.game_notes(meta).items() if g in view_set}

# WHY a book shows nothing: who has props up for the games in view, and what happened to the plays.
_plays_by_game: dict = {}
for _p in plays:
    _plays_by_game.setdefault(_p.get("Game"), []).append(_p.get("Player"))
_view_events: set = set()
_game_events: dict = {}
for _g in view_games:
    _game_events[_g] = A.event_ids_for_game(_g, _plays_by_game.get(_g, []), offers)
    _view_events |= _game_events[_g]
_scope_txt = (view_games[0] if len(view_games) == 1 else "these games")
coverage_note = A.coverage_text(A.book_coverage(offers, _view_events), preferred_book, _scope_txt) if offers else ""
for _g in view_games:                                  # per-game line in the game-by-game read, when the book is missing there
    _gc = A.book_coverage(offers, _game_events[_g]) if offers else {}
    _bk = BBD.O.canonical_book(preferred_book) if preferred_book else None
    if _gc and _bk and not _gc.get(_bk):
        notes.setdefault(_g, []).append(A.coverage_text(_gc, preferred_book, "this game"))
withheld_games: dict = {}
for _c in off_calls:
    withheld_games[_c["game"]] = withheld_games.get(_c["game"], 0) + 1
day = A.write_commentary(sug_calls, sport_label=_active.label, date_str=date_str, n_games=len(view_games),
                         notes=notes, board=board, times={g: times[g] for g in view_games},
                         book_label=book_name, not_offered=len(off_calls), lines_posted=lines_posted,
                         breakdown=A.book_breakdown(off_calls), coverage_note=coverage_note,
                         withheld_games=withheld_games)

tab_desk, tab_gems, tab_all, tab_live, tab_proof = st.tabs(
    ["🎙️ The Desk", "💎 Hidden gems", "🧭 Every angle", "📡 Locked calls & share", "🧾 Proof"])


def _call_rows(cs):
    out = []
    for c in cs:
        out.append({
            "Time": c["kickoff"], "Slot": c["slot"], "Game": c["game"],
            **({"Weather": C.weather_label(_active.key, date_str, c["game"])} if _active.key in C.WEATHER_SPORTS else {}),
            "Player": c["player"], "Play": f"{c['side']} {c['line']:g} {c['market']}"
            if c.get("line") is not None else f"{c['side']} {c['market']}",
            "Recent games": ", ".join(f"{v:g}" for v in c.get("recent") or []),
            "At book": A.status_text(c, book_name), "Model": c["model_prob"], "Book price": c["price"], "Angles": ", ".join(a["label"] for a in c["angles"]),
            "Gem": "💎" if c["gem"] else "", "Cautions": "; ".join(c["cautions"]), "Score": c["score"],
        })
        if _adj_model:
            out[-1]["Adjusted"] = CAL.apply(_adj_model, c["model_prob"])
    return pd.DataFrame(out)


def _call_items(cs):
    """Calls as Bet Log picks (Nov 8: tick rows to log them)."""
    return [{"sport": c["sport"], "player": c["player"], "pid": c.get("player_id"), "market": c["market"],
             "side": c["side"], "line": c.get("line"), "game": c.get("game"), "chance": c.get("model_prob"),
             "price": c.get("price"), "book": c.get("price_book"),
             "pick": f"{c['player']} {c['side']} " + (f"{c['line']:g} " if c.get("line") is not None else "") + c["market"]}
            for c in cs]


_COLS_CFG = {"Model": st.column_config.NumberColumn(format="percent"),
             "Adjusted": st.column_config.NumberColumn(format="percent"),
             "Book price": st.column_config.NumberColumn(format="%+d"),
             "Score": st.column_config.NumberColumn(format="%.2f")}

# --- The Desk ----------------------------------------------------------------
with tab_desk:
    # Nov 16: the day at a glance and the desk's graded record beside it, before the write-up
    _all_rec = next((r for r in board if r.get("angle") == "ALL"), None) or {}
    _tiles = [{"icon": "🎯", "value": str(len(sug_calls)), "label": "Calls on today's slate"},
              {"icon": "💎", "value": str(sum(1 for c in sug_calls if c.get("gem"))),
               "label": "Hidden gems (2+ angles agree)"}]
    if _all_rec.get("n"):
        _tiles.append({"icon": "🧾", "value": f"{_all_rec['hit_rate']:.0%}",
                       "label": f"{_active.key} record, every graded call: {_all_rec['n']:,}"
                                + ("" if _all_rec.get("mean_prob") is None else f" (model said {_all_rec['mean_prob']:.0%})")})
    else:
        _tiles.append({"icon": "🧾", "value": "—", "label": "Graded record: none graded yet"})
    C.kpi_row(_tiles)
    ai_key = _secret("ANTHROPIC_API_KEY")
    use_ai = False
    if sug_calls and is_owner:
        if ai_key:
            use_ai = st.toggle("Write it up in the analyst's voice (AI)", value=False, key="analyst_ai",
                               help="Sends only the structured findings below to the model, which is told not to add facts.")
        else:
            st.caption("AI-written commentary is available once ANTHROPIC_API_KEY is added to the app secrets; "
                       "the commentary below is written directly from the findings.")
    if use_ai:
        fh = A.facts_hash(day["facts"])
        cache = st.session_state.setdefault("_analyst_ai_text", {})
        if fh not in cache:
            with st.spinner("The analyst is writing..."):
                try:
                    cache[fh] = A.llm_commentary(day["facts"], ai_key, _secret("ANALYST_MODEL"))
                except RuntimeError as exc:
                    cache[fh] = None
                    st.session_state["_analyst_ai_err"] = str(exc)
        if cache.get(fh):
            st.markdown(cache[fh])
            st.caption("Written by AI from the findings below; every number comes from them.")
        else:
            st.warning(f"The AI write-up isn't available — {st.session_state.get('_analyst_ai_err', 'unknown reason')}. "
                       "Showing the standard commentary instead.")
            use_ai = False
    if not use_ai:
        st.subheader(day["headline"])
        st.write(day["overview"])
        if day["focus"]:
            st.markdown("#### Where to focus")
            for f in day["focus"]:
                st.markdown(f"- {f['text']}")
        if day["games"]:
            st.markdown("#### Game by game")
            last_slot = None
            for g in day["games"]:
                if g["slot"] != last_slot:
                    st.markdown(f"##### {A.SLOT_TITLES.get(g['slot'], g['slot'])}")
                    last_slot = g["slot"]
                with st.expander(f"{g['kickoff']} — {g['game']}", expanded=False):
                    st.write(g["text"])
    st.caption("Commentary describes what the data shows; it is analysis, not a guarantee of any outcome.")
    try:                                                        # Nov 25 (owner): what the write-up names opens its card
        import card_links as _CL
        _txt = " ".join([str(cache.get(fh) or "") if use_ai else ""] + [str(day.get("overview") or "")]
                        + [str(f.get("text") or "") for f in day.get("focus") or []]
                        + [str(g.get("text") or "") for g in day.get("games") or []])
        _CL.mentions(_active.key, date_str, _txt, [g.get("game") for g in day.get("games") or []])
    except Exception:                                           # noqa: BLE001
        pass
    with st.expander("Where do these numbers come from? How independent are they?"):
        st.markdown(
            "**The model's chance** is the platform's standard projection, the same number Best Bets and Slip Lab show: "
            "it replays the player's recent games for that stat against the line, then pulls small samples toward 50%. "
            "It is *not* a separate model built for this page.\n\n"
            "**The angles are different tests laid over it.** They fall into kinds of evidence: *his recent games* "
            "(model vs market, form run, role surge), *underlying quality*, *team context*, *the betting market* "
            "(soft price, line movement, other markets' line), *the game environment* (the spread and total) and *the "
            "opponent's defense* (what it has allowed at this stat). The last two come from data the model's percentage "
            "doesn't use. Two angles from the same kind aren't independent confirmation, so a 💎 hidden gem needs angles "
            "from at least two different kinds.\n\n"
            "**Small samples cap the number.** With 4 recent games, 4-for-4 is shown as 75% — the most a 4-game sample can "
            "support — so a column of 75%s means 'every recent game went that way', not 75 separate measurements. "
            "Each play's *Why this side* note shows the games it rests on.")

    # --- Ask the Analyst: free-text questions, answered from the findings above and nothing else ---
    if is_owner:
        st.markdown("#### 💬 Ask the Analyst")
    if not is_owner:
        pass
    elif not ai_key:
        st.caption("Ask questions about this slate in plain English once ANTHROPIC_API_KEY is added to the app "
                   "secrets (the same key that powers the AI write-up). Answers use only the findings on this page.")
    else:
        qa_ctx = (_active.key, date_str, str(preferred_book), tuple(view_games))
        chat = st.session_state.setdefault("_analyst_chat", [])
        mine = [h for h in chat if h["ctx"] == qa_ctx]
        with st.form("analyst_ask", clear_on_submit=True):
            question = st.text_input("Ask about this slate", placeholder="Which game has the most angles at this book? "
                                     "Why is the top gem a gem? What should I be wary of today?")
            asked = st.form_submit_button("Ask")
        if asked:
            facts = AT.qa_facts(view_calls, sport_label=_active.label, date_str=date_str, book_label=book_name,
                                coverage_note=coverage_note, board=board, clv=clv_rows)
            try:
                answer = AT.ask_analyst(question, facts, ai_key, _secret("ANALYST_MODEL"), history=mine)
                chat.append({"ctx": qa_ctx, "q": question.strip(), "a": answer})
                mine = [h for h in chat if h["ctx"] == qa_ctx]
            except RuntimeError as exc:
                st.warning(f"The analyst couldn't answer — {exc}.")
        for h in reversed(mine[-5:]):
            st.markdown(f"**You:** {h['q']}")
            st.markdown(h["a"])
        if mine:
            st.caption("Answers come from this page's findings only; they are analysis, not guarantees.")

# --- Hidden gems ---------------------------------------------------------------
with tab_gems:
    gems = [c for c in sug_calls if c["gem"]]
    st.caption("A hidden gem has two or more independent angles agreeing, isn't already at the top of the day's "
               "conviction list, carries a model chance of at least 55%, and has at most one caution.")
    if not gems:
        st.info("No play has cleared the hidden-gem bar for this slate. That is a real answer — it means the "
                "angles aren't lining up today, not that something is broken.")
    else:
        _gsel = LU.selectable(_call_rows(gems), "analyst_gems_sel", width="stretch", hide_index=True,
                              column_config=_COLS_CFG)
        LU.panel(LU.picked(_call_items(gems), _gsel), "analyst_gems_log", date_str, tag="analyst-desk",
                 past=target < datetime.now(eastern).date())
        for c in gems[:10]:
            with st.expander(f"{c['kickoff']} · {c['player']} — {c['side']} {c['line']:g} {c['market']} ({c['game']})"):
                for a in c["angles"]:
                    st.markdown(f"- **{a['label']}** — {a['evidence']}")
                st.markdown(f"**Why {c['side'].lower()}:** " + " ".join(c.get("reasoning") or []))
                for w in c["cautions"]:
                    st.markdown(f"- ⚠️ {w}")
                if c.get("why"):
                    st.caption(f"Model note: {c['why']}")

# --- Every angle -----------------------------------------------------------------
with tab_all:
    if not view_calls:
        st.info("No play has an angle behind it in the games picked above.")
    else:
        if not sug_calls and not lines_posted:
            st.info(f"{book_name} has no player props posted for these games yet, so nothing is suggested. "
                    f"Tick the box below to see the model's plays anyway — their lines are placeholders, not bettable.")
        # Nov 7: only the angles this sport can have, each with how many of these plays it backs
        _here = A.angles_for(_active.key)
        _n_by = {k: sum(1 for c in view_calls if k in A.angle_names(c)) for k in _here}
        _lab = {A.ANGLES[k][0]: k for k in _here}
        pick = st.multiselect("Angles", list(_lab), default=[], key="analyst_angle_pick",
                              format_func=lambda l: f"{l} ({_n_by[_lab[l]]})",
                              help="Leave empty to show every angle. The number is how many of these plays it backs.")
        _quiet = [k for k in _here if not _n_by[k]]
        if _quiet:
            _why = {"game_script": "tick 'Add game-script evidence' above" if not use_script else "no game's spread or total "
                                   "is extreme enough today",
                    "matchup": "tick 'Add opponent-matchup evidence' above" if not use_matchup else "no opponent is far "
                               "enough from the slate's typical defense on these plays",
                    "line_move": "no line has moved 3+ points toward a play's side since the capture job first saw it",
                    "soft_book": "no book is paying 3+ points more than the median of 3+ books",
                    "market_line": "other books and pick'em apps agree with this book's lines",
                    "team_surge": "no team on these plays is scoring 8%+ above or below its own norm",
                    "form_run": "no play has cleared its line in 80%+ of the last 5–8 games",
                    "role_surge": "no player's last 3 games run 25%+ off his earlier baseline in the play's direction",
                    "market_gap": "the model isn't 5+ points above the book's price on any play"}
            st.caption("Quiet today: " + "; ".join(f"**{A.ANGLES[k][0]}** — {_why.get(k, 'nothing qualifies')}"
                                                     for k in _quiet) + ".")
        show_chalk = st.checkbox("Include the day's chalk (top 10% of conviction)", value=True, key="analyst_chalk")
        show_off = st.checkbox(f"Also show plays {book_name} doesn't offer at the model's line ({len(off_calls)})",
                               value=False, key="analyst_show_off", disabled=not off_calls)
        pool = view_calls if show_off else sug_calls
        rows = [c for c in pool if (show_chalk or not c["chalk"])
                and (not pick or any(a["label"] in pick for a in c["angles"]))]
        st.write(f"{len(rows)} of {len(pool)} plays" + ("" if show_off else f" — only lines {book_name} posts"))
        _asel = LU.selectable(_call_rows(rows), "analyst_all_sel", width="stretch", hide_index=True,
                              column_config=_COLS_CFG)
        LU.panel(LU.picked(_call_items(rows), _asel), "analyst_all_log", date_str, tag="analyst-desk",
                 past=target < datetime.now(eastern).date())
        with st.expander("What each angle means"):
            for k in A.angles_for(_active.key):
                label, desc = A.ANGLES[k]
                st.markdown(f"- **{label}** — {desc}")

# --- Locked calls & share ----------------------------------------------------------
with tab_live:
    st.markdown("#### Today's locked calls — what the book shows now")
    day_rows = [r for r in sport_rows if r["date"] == date_str and not r.get("settled_at")]
    # Follows the Time slot / Game pickers above, like the rest of the page. With nothing narrowed it shows every locked call.
    _narrowed = slot_pick != "All slate" or game_pick != ALL_GAMES
    if _narrowed:
        day_rows = [r for r in day_rows if r.get("game") in view_set]
    status_rows = AT.locked_status(day_rows, A.index_offers(offers), _active.market_map, preferred_book)
    _where = (game_pick if game_pick != ALL_GAMES else f"the {slot_pick.lower()} games") if _narrowed else "the whole slate"
    if not status_rows:
        st.info(f"No calls are locked at {book_name} for {_where if _narrowed else date_str} yet. Calls lock the first time the desk "
                f"publishes them for a game that hasn't started.")
    else:
        moved = sum(1 for r in status_rows if r["state"] != A.STATE_POSTED
                    or (r["move_pts"] is not None and abs(r["move_pts"]) >= AT.FLAT_BAND * 100))
        st.write(f"{len(status_rows)} locked at {book_name} for {_where}; {moved} moved, changed line or were pulled since the lock.")
        _cl.auto_table(pd.DataFrame([{
            "Game": r["game"],
            **({"Weather": C.weather_label(_active.key, date_str, r["game"])} if _active.key in C.WEATHER_SPORTS else {}),
            "Player": r["player"], "Play": f"{r['side']} {r['line']:g} {r['market']}",
            "Locked price": r["locked_price"], "Now": r["text"], "💎": "💎" if r["gem"] else "",
        } for r in status_rows]), width="stretch", hide_index=True,
            column_config={"Locked price": st.column_config.NumberColumn(format="%+d")})
        st.caption("Prices are the selected book's. A call locked at another book isn't listed here — switch the "
                   "sidebar's 📖 My sportsbook to that book to see it.")

    if not is_owner:
        st.markdown("#### 🧾 The permanent record")
        st.markdown("Every call is locked before kickoff and graded afterwards by H2 Sports Media. The full, verifiable "
                    "record is on the **Analyst Record** page.")
    else:
        st.markdown("#### 📣 Share to Discord")
        webhook = _secret("DISCORD_WEBHOOK_URL")
        if not webhook:
            st.caption("To post from here, add DISCORD_WEBHOOK_URL (a webhook link from your Discord channel's "
                       "Integrations settings) to the app secrets. You can still copy the previews below.")
        short_label = _active.label.split(" — ")[0]              # "NBA — Basketball" -> "NBA" in a chat message
        all_rows = AL.fetch_calls()
        fp_line = AT.fingerprint_line(all_rows)                  # pins the whole record, so later edits would show
        picks_default = AT.discord_picks_text(sug_calls, sport_label=short_label, date_str=date_str, book_label=book_name,
                                              extra_line=fp_line)
        if not picks_default:
            st.info(f"Nothing to post: no call is available at {book_name} for the games picked above.")
        else:
            picks_text = st.text_area("Today's picks — edit freely before posting", picks_default, height=240,
                                      key=f"analyst_discord_picks_{A.facts_hash({'t': picks_default})}")
            if st.button("Post picks to Discord", key="analyst_post_picks", disabled=not webhook):
                try:
                    AT.post_to_discord(webhook, picks_text)
                    shown = AT.published_in_text(sug_calls, picks_text)
                    n_pub = 0
                    try:
                        n_pub = AL.mark_published(shown)
                    except Exception:                          # noqa: BLE001 — the post went out; the stamp is best effort
                        pass
                    st.success("Posted to Discord." + (f" {n_pub} call(s) recorded as published." if n_pub else ""))
                except RuntimeError as exc:
                    st.error(f"Not posted — {exc}.")
        settled_dates = sorted({r["date"] for r in all_rows if r["sport"] == _active.key and r.get("settled_at")})
        if settled_dates:
            recap_date = st.selectbox("Recap for", settled_dates[::-1], key="analyst_recap_date")
            recap_default = AT.discord_recap_text([r for r in all_rows if r["sport"] == _active.key and r["date"] == recap_date],
                                                  sport_label=short_label, date_str=recap_date, board=board, extra_line=fp_line)
            if recap_default:
                recap_text = st.text_area("Graded recap — edit freely before posting", recap_default, height=220,
                                          key=f"analyst_discord_recap_{A.facts_hash({'t': recap_default})}")
                if st.button("Post recap to Discord", key="analyst_post_recap", disabled=not webhook):
                    try:
                        AT.post_to_discord(webhook, recap_text)
                        st.success("Posted to Discord.")
                    except RuntimeError as exc:
                        st.error(f"Not posted — {exc}.")
        else:
            st.caption("A graded recap appears here once a locked day's games are final.")
        try:                                                    # Nov 24: the game-lines recap (owner)
            import game_line_recap as _GLR2
            if _active.key in _GLR2.LINE_SPORTS:
                _yd = (datetime.now(pytz.timezone("US/Eastern")) - timedelta(days=1)).date().isoformat()
                _lt = _GLR2.recap_text(_active.key, _yd, label=short_label)
                if _lt:
                    _lt = st.text_area("Game-lines recap (yesterday) — posts automatically each morning; edit and "
                                       "post here if needed", _lt, height=200, key=f"analyst_lines_recap_{_yd}")
                    if st.button("Post game-lines recap to Discord", key="analyst_post_lines", disabled=not webhook):
                        try:
                            AT.post_to_discord(webhook, _lt)
                            st.success("Posted to Discord.")
                        except RuntimeError as exc:
                            st.error(f"Not posted — {exc}.")
                else:
                    st.caption("The game-lines recap appears once every game on yesterday's board is final.")
        except Exception:                                       # noqa: BLE001
            pass

# --- Proof -------------------------------------------------------------------------
with tab_proof:
    st.markdown("Every call is **locked the first time it is published** (later line moves never rewrite it, and a "
                "game that has started can't be added) and graded afterwards against the real result. A call "
                "for a player who didn't play is a void, not a loss. Hit rate is compared with the chance the "
                "model itself stated — that gap is what 'predictable' means here.")
    try:                                                        # Nov 24: the game-line results (owner)
        import game_line_recap as _GLR
        if _active.key in _GLR.LINE_SPORTS:
            st.markdown("#### 📏 Game lines — how the model's board did")
            _gl = _GLR.window(_active.key, (datetime.now(pytz.timezone("US/Eastern")) - timedelta(days=1)).date().isoformat())
            if _gl:
                _cl.auto_table(pd.DataFrame(_gl), width="stretch", hide_index=True)
                st.caption("1 unit per pick at the price on the board. 💰 Money picks are the tested tag; ✅ Model & "
                           "market agree is the candidate rule being tracked; the Line pick and Winner pick (the Games "
                           "board's columns) are information, shown so the whole board is accountable.")
            else:
                st.caption("No graded game lines in the last 7 days.")
            st.markdown("#### 🎯 Player-prop calls")
    except Exception:                                           # noqa: BLE001
        pass
    rows_b = [r for r in board if r["n"]]
    if not rows_b:
        st.info("No calls have been graded yet — the record starts filling as soon as the first locked day's "
                "games are final. Nothing here is back-filled.")
    else:
        df = pd.DataFrame([{
            "Angle": r["label"], "Graded": r["n"], "Hit rate": r["hit_rate"], "Model said": r["mean_prob"],
            "Gap (pts)": None if r["gap"] is None else r["gap"] * 100,
            "95% range": "" if r["ci_low"] is None else f"{r['ci_low']:.0%}–{r['ci_high']:.0%}",
            "Brier": r["brier"], "Status": r["status"], "Rank weight": weights.get(r["angle"]),
        } for r in rows_b])
        _cl.auto_table(df, width="stretch", hide_index=True, column_config={
            "Hit rate": st.column_config.NumberColumn(format="percent"),
            "Model said": st.column_config.NumberColumn(format="percent"),
            "Gap (pts)": st.column_config.NumberColumn(format="%+.1f"),
            "Brier": st.column_config.NumberColumn(format="%.3f"),
            "Rank weight": st.column_config.NumberColumn(format="%.2f"),
        })
        st.caption(f"Status stays 'Collecting data' until an angle has {A.STATUS_MIN_N} graded calls. "
                   "Rank weight only changes the ORDER calls are shown in (1.00 = neutral); it never edits a probability.")
        rel = A.reliability(history)
        if rel:
            st.markdown("##### Stated chance vs what happened")
            _cl.auto_table(pd.DataFrame(rel).rename(columns={"bucket": "Model said", "n": "Calls", "stated": "Avg stated",
                                                            "actual": "Actual hit rate"}),
                         width="stretch", hide_index=True,
                         column_config={"Avg stated": st.column_config.NumberColumn(format="percent"),
                                        "Actual hit rate": st.column_config.NumberColumn(format="percent")})
    clv_b = [r for r in clv_rows if r["marked"]]
    st.markdown("#### Did the market agree? (closing-line check)")
    if not clv_b:
        st.caption("Once calls have been locked and the page has been reopened before kickoff, this shows how often "
                   "the market moved toward each angle's calls after they were locked — a read on the angle that "
                   "doesn't have to wait for results.")
    else:
        _cl.auto_table(pd.DataFrame([{
            "Angle": r["label"], "Tracked": r["marked"], "Moved toward": r["toward"], "Moved away": r["away"],
            "Flat": r["flat"], "Toward rate": r["toward_rate"],
            "95% range": "" if r["ci_low"] is None else f"{r['ci_low']:.0%}–{r['ci_high']:.0%}", "Status": r["status"],
        } for r in clv_b]), width="stretch", hide_index=True,
            column_config={"Toward rate": st.column_config.NumberColumn(format="percent")})
        st.caption(f"'Toward' = the line or price later moved to agree with the call. Judged only after "
                   f"{AT.CLV_MIN_N} moves. It is a second opinion on an angle, never a promise of a result.")
    recent = sport_rows[-15:][::-1]
    if recent:
        with st.expander("Most recent locked calls"):
            _cl.auto_table(pd.DataFrame([{
                "Date": r["date"], "Player": r["player"], "Play": f"{r['side']} {r['line']:g} {r['market']}"
                if r.get("line") is not None else r["side"], "Model": r["model_prob"],
                "Angles": ", ".join(r["angles"]), "Result": ("Hit" if r["hit"] == 1 else "Miss" if r["hit"] == 0
                                                             else "Void" if r.get("settled_at") else "Open"),
            } for r in recent]), width="stretch", hide_index=True,
                column_config={"Model": st.column_config.NumberColumn(format="percent")})
