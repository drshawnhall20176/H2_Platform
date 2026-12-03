"""
Retrospective — how did the model's board hold up against what actually happened?
 
A MODEL REVIEW, not an outlier hunt. It grades the pre-game probabilities against real
results and shows where the model ranked the players who actually produced. It never mines
for new variables to explain a specific surprise after the fact.
"""
 
import card_links as _cl  # Dec 2: every table opens its player / game card
import streamlit as st
import components as C
import pandas as pd
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
 
import retro as R
import sports
import best_bets_data as BBD
import odds_api as O
import grading_history as GH

_active = sports.active()
E, P = _active.engine, _active.projections

C.base_css()
C.page_header("🔍", "Retrospective",
             f"The trade journal that doesn't lie. How the model's pre-game board lined up with what actually happened — "
             f"{_active.icon} {_active.label}")

if not sports.require_live_engine("Retrospective"):
    st.stop()

_MARKET_ICONS = {
    "Batter HR": "🏠", "Pitcher Strikeouts": "⚡", "Batter Total Bases": "📊",
    "Batter Total Hits": "✅", "Batter Strikeouts": "🌀", "Pitcher Outs": "🎯", "Pitcher Walks": "🚶",
    "Batter Runs": "🏃", "Batter RBIs": "💪", "Batter Stolen Bases": "💨", "Pitcher Earned Runs": "🛡️",
    "Points": "🏀", "Rebounds": "🔁", "Assists": "🤝", "Threes Made": "3️⃣",
    "Pts+Reb+Ast": "🔢", "Pts+Reb": "➕", "Pts+Ast": "➕", "Reb+Ast": "➕",   # basketball combos (build 246)
    "Steals": "🖐️", "Blocks": "🧱", "Blocks+Steals": "🛡️", "Turnovers": "🔄", "Threes Attempted": "🎯",
    "Goals": "🚨", "Shots on Goal": "🎯", "Blocked Shots": "🧱", "Saves": "🥅",   # NHL
}
_active_markets = list(_active.market_map.keys())


@st.cache_data(ttl=600, show_spinner=False)
def load_retro_mlb(date_str: str, fip_constant: float):
    # build_mlb_board (best_bets_data.py) is the SAME shared pipeline Best Bets and Graded Picks
    # use — a real consolidation, not just deduplication for its own sake: Retrospective used to
    # have its OWN separate, third copy of this pipeline, which meant it graded the model against
    # UNBLENDED probabilities while the actual board shown to a person used the bullpen-blended
    # ones. That's a real accuracy gap now closed, not just fewer lines of code — this now grades
    # the SAME numbers a person actually sees.
    rows, meta, plays, _books = BBD.build_mlb_board(date_str, fip_constant)
    results = E.get_player_results(date_str)
    graded, summary = R.grade_slate(plays, results)
    reports = {m: R.market_report(plays, results, m) for m in _active_markets}
    rows_by_pid = {r.get("_pid"): r for r in rows}
    # pitcher_rows themselves aren't returned by build_mlb_board (only used internally to build
    # plays) — rebuilding them here is cheap, pure computation (no network calls; every pitcher's
    # own stats are already sitting in rows' own "_opp_stat" fields), not a real duplication of
    # the expensive part of the pipeline (build_slate, statcast, weather, the bullpen blend).
    # real_lines IS fetched again here -- a real, confirmed second instance of the same
    # disconnected-pipeline gap, found during a later audit: this call was missing real_lines
    # even though the main `plays` above already correctly used them, meaning the "why did this
    # K prediction miss" explanation built from pitcher_rows could reference a genuinely
    # different (wrong) line than what was actually graded. Calls the SAME cached
    # fetch_mlb_real_lines function build_mlb_board's own internal call already used -- cached at
    # the same 300s window, so this is a real cache hit, not a second real API cost.
    api_key = BBD.get_odds_api_key()
    real_lines, _offers, _books2 = BBD.fetch_mlb_real_lines(date_str, api_key)
    pitcher_rows = P.build_pitcher_projection_rows(rows, meta, seed=11, real_lines=real_lines)
    for pr in pitcher_rows:                     # so pitcher-K misses can be explained too
        rows_by_pid.setdefault(pr.get("_pid"), pr)
    return graded, summary, reports, rows_by_pid, len(meta), len(results)


@st.cache_data(ttl=600, show_spinner=False)
def load_retro_generic(sport_key: str, date_str: str):
    sport = sports.get(sport_key)
    if not sport.has_projections:
        st.info("🥊 Retrospective doesn't apply to UFC — head to **UFC Fight Card**.")
        st.stop()
    rows, meta = sport.engine.build_slate(date_str)

    # Real sportsbook lines, same fetch best_bets_data.load_generic_best_bets_board already does
    # for Best Bets/Command Center/etc. -- a real, confirmed gap this closes: MLB's own
    # load_retro_mlb (just above) already grades against real lines via build_mlb_board, but this
    # generic path (every other sport) was calling build_best_bets with no real_lines at all,
    # always falling back to this platform's own placeholder DEFAULT_LINES regardless of whether
    # a real book price existed. Retrospective's whole purpose is judging the model's own board
    # honestly -- grading it against a line nobody could actually get undermines that.
    real_lines = None
    api_key = BBD.get_odds_api_key()
    if api_key and sport.markets:
        try:
            preferred_book = st.session_state.get(
                f"_preferred_book_{sport_key.lower()}", O.DEFAULT_BOOK)
            offers, _ = O.fetch_slate_props(date_str, api_key, list(sport.markets),
                                            sport=sport.odds_sport_key)
            real_lines = O.market_lines_for_slate(offers, preferred_book=preferred_book)
        except Exception:
            real_lines = None   # fall back to DEFAULT_LINES, not a page crash

    plays = sport.projections.build_best_bets(rows, real_lines=real_lines)
    # Only games actually played on THIS date (weekly sports resolve any date to the whole
    # week's slate -- see retro.filter_plays_to_date); also keeps grading_history one-copy-per-game.
    plays = R.filter_plays_to_date(plays, meta, date_str)
    results = sport.engine.get_player_results(date_str)
    graded, summary = R.grade_slate(plays, results)

    # GameMargin, ADDED DIRECTLY ON REQUEST, part of a real, two-part fix for a real, repeated
    # community pain point: "blowouts causing failed parlays" / "players forget how to play
    # after halftime." Gated by hasattr, matching the same established pattern as blowout_risk_
    # tag elsewhere -- every current/future basketball sport gets this automatically the moment
    # its own engine module defines get_game_margin; a sport that doesn't (MLB, or a basketball
    # sport not yet wired) is genuinely unaffected. Computed here, once per real game on the
    # slate (not once per play), then merged onto every real play for that game -- a real game
    # can have many real plays, all sharing the exact same real margin.
    if hasattr(sport.engine, "get_game_margin"):
        # REAL, CONFIRMED PERFORMANCE FIX, not the original design: the first version fetched
        # each real game's own margin SEQUENTIALLY, one blocking network call at a time -- the
        # exact same real bottleneck wnba_engine.build_slate's own roster fetch already had
        # (and already fixed, see that function's own ThreadPoolExecutor). A real slate has only
        # a handful of real games, so fetching every real margin concurrently removes the
        # bottleneck directly, the same fix applied the same way for the same real reason.
        _games_with_id = [(m["label"], m["game_id"]) for m in meta if m.get("game_id") is not None]
        if _games_with_id:
            _labels, _gids = zip(*_games_with_id)
            with ThreadPoolExecutor(max_workers=8) as ex:
                _margins = list(ex.map(sport.engine.get_game_margin, _gids))
            _margin_by_label = dict(zip(_labels, _margins))
            graded = [dict(p, GameMargin=_margin_by_label.get(p.get("Game")))
                     if p.get("Game") in _margin_by_label else p for p in graded]

            # TeamMargin -- EXTENDED DIRECTLY ON REQUEST, splitting the real blowout-validation
            # work by which side of a real blowout a player was actually on (a real, live
            # example named directly: LV Aces 66 @ NY Liberty 99, with real, legitimate stars
            # like Jewell Loyd and Breanna Stewart stuck under their own real lines). Reuses the
            # SAME real, already-fetched _gids/_labels above -- zero new network calls, since
            # get_team_margins shares the exact same real, cached boxscore fetch get_game_margin
            # already triggered for the same game_id. Merged by the real player's own TEAM
            # (not the game), since a game's two real teams get two different real signed values.
            if hasattr(sport.engine, "get_team_margins"):
                with ThreadPoolExecutor(max_workers=8) as ex:
                    _team_margins_per_game = list(ex.map(sport.engine.get_team_margins, _gids))
                _meta_by_label = {m["label"]: m for m in meta}
                _team_margin_by_name = {}
                for label, margins in zip(_labels, _team_margins_per_game):
                    m = _meta_by_label.get(label)
                    if not m or not margins:
                        continue
                    if m.get("home_id") in margins:
                        _team_margin_by_name[m["home_name"]] = margins[m["home_id"]]
                    if m.get("away_id") in margins:
                        _team_margin_by_name[m["away_name"]] = margins[m["away_id"]]
                graded = [dict(p, TeamMargin=_team_margin_by_name.get(p.get("Team")))
                         if p.get("Team") in _team_margin_by_name else p for p in graded]

    reports = {m: R.market_report(plays, results, m) for m in _active_markets}
    rows_by_pid = {r.get("_pid"): r for r in rows}
    _on_date = R.games_on_date(meta, date_str)
    return graded, summary, reports, rows_by_pid, (len(_on_date) if _on_date is not None else len(meta)), len(results)
 
 
if _active.key == "MLB":
    c1, c2 = st.columns([2, 1])
    with c1:
        target = st.date_input("Slate to review", datetime.now() - timedelta(days=1))
    with c2:
        fip_constant = st.number_input("FIP constant", value=E.FIP_CONSTANT_DEFAULT, step=0.01)
    date_str = target.strftime("%Y-%m-%d")

    st.warning("**Approximate, for exploration.** Rebuilding a past slate uses *current*-season "
               "rates, so recent dates have little look-ahead but older dates have more. For "
               "rigorous, point-in-time proof, the **Bet Log** (which saved the model's probability "
               "at bet time) is the real scorecard. Read this as a model review, not a P&L.", icon="⚠️")

    with st.spinner("Rebuilding the board and pulling results..."):
        graded, summary, reports, rows_by_pid, n_games, n_results = load_retro_mlb(date_str, fip_constant)

    # Persisted here, in genuinely uncached top-level page code — NEVER inside load_retro_mlb
    # itself, which is @st.cache_data-wrapped. A write inside a cached function only fires on the
    # actual cache MISS; a second visit (or a second person) within the 600s TTL would silently
    # skip writing at all. Same real, confirmed reason best_bets_data.ensure_mlb_offers_session_
    # state's own docstring already documents for the identical class of bug. record_graded_slate
    # itself is idempotent per (slate_date, sport) — revisiting this same date repeatedly (which
    # this page's own st.date_input makes easy) replaces, not multiplies, the stored rows.
    #
    # REAL CAVEAT, STATED PLAINLY, NOT SWEPT UNDER THE RUG: this page's own warning above already
    # says it — rebuilding a past MLB slate uses CURRENT-season rates, not the rates that existed
    # on that real date, so a row persisted here reflects "what today's model would say about that
    # game," not a genuine point-in-time prediction. Real, useful signal for calibration on
    # recently-played dates (little look-ahead yet); a real bias for old ones. Not filtered out
    # here on purpose — this module's own docstring already puts the sample-size-and-soundness
    # judgment call on every caller, not on the storage layer; a future retuning decision needs to
    # weigh this the same way it weighs sample size, using since_date to prefer recent history.
    #
    # Rank/OfTotal, ADDED DIRECTLY ON REQUEST for retro.catch_rate_by_rank -- computed from
    # `graded` itself (grade_slate's own output already carries Market/ModelProb/PlayerId, no
    # separate pre-graded plays list needed). NEW dicts built here, not a mutation of `graded` in
    # place -- `graded` came back from an @st.cache_data-wrapped loader, and mutating a cached
    # function's own returned objects is a real, avoidable footgun even if this Streamlit version
    # happens to isolate cache reads safely; not worth relying on that.
    _ranks = R.rank_within_market(graded)
    graded_with_rank = [dict(p, Rank=_ranks[p["PlayerId"]][0], OfTotal=_ranks[p["PlayerId"]][1])
                        if p.get("PlayerId") in _ranks else p for p in graded]
    if GH.should_record(date_str, "MLB", graded_with_rank):    # Nov 30: not the same rows again
        GH.record_graded_slate(date_str, "MLB", graded_with_rank)
else:
    # Nov 29 (site audit: the NFL view opened on Saturday, a day with no NFL games): open on the sport's latest slate
    # before today that has a saved board
    _default = datetime.now() - timedelta(days=1)
    try:
        import model_store as _MS
        _today_s = datetime.now().strftime("%Y-%m-%d")
        _past = [d for d in _MS.snapshot_dates(_active.key) if d < _today_s]
        if _past:
            _default = datetime.strptime(max(_past), "%Y-%m-%d")
    except Exception:                                           # noqa: BLE001
        pass
    target = st.date_input("Slate to review", _default)
    date_str = target.strftime("%Y-%m-%d")

    st.caption("Rebuilt only from games finished before this date — what the model would have said that morning.")

    with st.spinner("Rebuilding the board and pulling results..."):
        graded, summary, reports, rows_by_pid, n_games, n_results = load_retro_generic(_active.key, date_str)

    # Persisted here, in genuinely uncached top-level page code -- same reasoning as the MLB
    # branch above. WNBA's own recency-window model naturally avoids the look-ahead caveat MLB's
    # version carries (this page's own info banner above already says so) -- so a row persisted
    # here is a genuinely point-in-time prediction, the cleanest signal this module can store.
    #
    # Rank/OfTotal, same real reasoning and same non-mutating construction as the MLB branch above.
    _ranks = R.rank_within_market(graded)
    graded_with_rank = [dict(p, Rank=_ranks[p["PlayerId"]][0], OfTotal=_ranks[p["PlayerId"]][1])
                        if p.get("PlayerId") in _ranks else p for p in graded]
    if GH.should_record(date_str, _active.key, graded_with_rank):    # Nov 30: not the same rows again
        GH.record_graded_slate(date_str, _active.key, graded_with_rank)
 
if not summary["graded"]:
    st.info("No completed games with results for this date yet. Pick a date whose games are final.")
    st.stop()
 
st.caption(f"{n_games} games · {summary['graded']} plays graded · {n_results} players with results")
 
# --- headline: could we have caught it? (all cast markets) -----------------
C.section_header("🎯", "Could we have caught it?")
st.caption("For each market we cast, of the players whose result *cleared the line*, where did "
           "the model rank them **before** the game — and for the ones it ranked low, an honest "
           "reason. High rank = the model surfaced it; deep in the list = the data says it was "
           "largely random.")


_explain_miss = R.explain_miss if _active.key == "MLB" else P.explain_miss


def _render_market_review(rep, market, rows_by_pid):
    m1, m2, m3 = st.columns(3)
    m1.metric("Caught", len(rep["caught"]),
              help=f"Cleared the line AND ranked in the model's top {rep['cutoff']} "
                   f"of {rep['total_ranked']}")
    m2.metric("Ranked low", len(rep["missed"]), help="Cleared the line but the model ranked it deep")
    m3.metric("Off the board", rep["unprojected"], help="Cleared a typical line but not in a projected lineup")
 
    if rep["caught"]:
        cdf = pd.DataFrame(rep["caught"])
        cdf["Rank"] = cdf.apply(lambda r: f"#{r['Rank']} of {r['OfTotal']}", axis=1)
        cols = [c for c in ["Player", "Value", "Line", "ModelProb", "Conviction", "Rank"]
                if c in cdf.columns]
        st.markdown("**Caught — ranked high and delivered**")
        _cl.auto_table(
            cdf[cols].rename(columns={"ModelProb": "Model %", "Value": market}).style.format(
                {"Model %": "{:.0%}", "Conviction": "{:.2f}×", "Line": "{:g}", market: "{:.1f}"}, na_rep="—"),
            hide_index=True, width="stretch")
 
    if rep["missed"]:
        st.markdown("**Ranked low — could we have caught it?**")
        mrows = []
        for m in rep["missed"]:
            row = rows_by_pid.get(m.get("PlayerId"))
            mrows.append({
                "Player": m["Player"], market: m.get("Value"), "Model %": m["ModelProb"],
                "Conviction": m.get("Conviction") if m.get("Conviction") is not None else float("nan"),
                "Rank": f"#{m['Rank']} of {m['OfTotal']}",
                "Reason": _explain_miss(row, market),
            })
        mdf = pd.DataFrame(mrows)
        _cl.auto_table(
            mdf.style.format({"Model %": "{:.0%}", "Conviction": "{:.2f}×", market: "{:.1f}"}, na_rep="—"),
            hide_index=True, width="stretch")
 
    if rep["unprojected"]:
        st.caption(f"➕ {rep['unprojected']} more from players not in a projected lineup "
                   "(late changes, call-ups, subs) — the model never saw them.")
    if not (rep["caught"] or rep["missed"]):
        st.caption("Nothing cleared the line to review for this market on this date.")
 
 
_RETRO_ITEMS = [(f"{_MARKET_ICONS.get(m, '🔹')} {m}", m) for m in _active_markets]
market = C.wrapped_tab_picker(_RETRO_ITEMS, key="retro_market")
_render_market_review(reports[market], market, rows_by_pid)
if market == "Batter Total Hits":
    st.caption("⚠️ Reminder: 1+ hits lands well over half the time, so a 'miss' here is closer "
               "to a coin flip than a called shot — most are simply variance, not something the "
               "model should have caught.")

if _active.key == "MLB":
    st.caption("**\"Catchable\" does not mean the model was wrong** — it means a real, market-specific "
               "signal (barrels or a homer-prone matchup for power; a hittable/whiff-prone opposing "
               "pitcher for hits and strikeouts; platoon edge; park/weather) was present that the ranking "
               "under-weighted, worth reviewing. **\"Genuine long shot / over\"** means no such edge: the "
               "model was right to rank it low, and chasing these is the overfitting we avoid. Most misses "
               "are simply variance — that's baseball, not a flaw.")
else:
    st.caption("**\"Catchable\" does not mean the model was wrong** — it means the player was already "
               "trending up over their last few games before this one, a real signal the recency "
               "weighting hadn't fully caught up to yet. **\"Genuine outlier\"** means no such trend: "
               "the result sits above their established form with no warning sign, and chasing these "
               "after the fact is the overfitting the model avoids. Most misses are simply variance.")
 
# --- model accuracy --------------------------------------------------------
st.divider()
C.section_header("📊", "How the model's leans did")
m1, m2, m3 = st.columns(3)
m1.metric("Plays graded", summary["graded"])
m2.metric("Hit rate", f"{summary['hit_rate']:.0%}" if summary["hit_rate"] is not None else "—")
m3.metric("Hits", summary["hits"])
 
if summary["tiers"]:
    st.markdown("**Hit rate by conviction tier** — if the model ranks well, stronger leans hit more often")
    _cl.auto_table(pd.DataFrame(summary["tiers"]).rename(
        columns={"tier": "Conviction", "n": "Plays", "hit_rate": "Hit rate"})
        .style.format({"Hit rate": "{:.0%}"}), hide_index=True, width="stretch")
    st.caption("No equivalent of this specific conviction-tier breakdown exists anywhere else on "
              "this platform — Model Dashboard's own letter-grade tables are organized by grade "
              "and market instead, not conviction tier.")

# Letter-grade accuracy moved to a pointer directly on request, after a platform audit found real
# overlap: Model Dashboard's own "hit rate by letter grade, within each market/side" section
# already includes this exact same A-through-D range (confirmed directly against its own code --
# it deliberately does NOT re-filter to C-or-better the way its neighboring pie chart does), just
# broken out PER MARKET/SIDE rather than pooled across the whole slate the way this page's own
# version used to be -- a strict superset of what this page showed, not a different cut of the
# data. Removed here rather than kept as a second, coarser copy of the same real numbers.
#
# A REAL, CONFIRMED FIX, not the original design: Model Dashboard moved to owner_only_titles
# directly on request, but this link itself was never updated to match -- a real, live
# StreamlitPageNotFoundError for anyone on the public build (Retrospective itself stayed public;
# its own link target didn't). Gated here the same way Command Center already gates its own
# owner-only links, not a new pattern invented for this one case.
if st.secrets.get("AUDIENCE", "owner") == "owner":
    st.page_link("views/17_Model_Dashboard.py",
                 label="🎯 Want hit rate by letter grade? See Model Dashboard — broken out per market/side, "
                      "not just pooled across the whole slate →", icon="🏆")

cal = summary["calibration"]
if cal:
    fig, ax = plt.subplots(figsize=(3.6, 3.0), dpi=110)
    ax.plot([0, 1], [0, 1], "--", color="gray", label="perfect", linewidth=1)
    ax.scatter([c["predicted"] for c in cal], [c["actual"] for c in cal],
               s=[max(20, c["n"] * 3) for c in cal], color="#7c3aed", alpha=0.75, zorder=3)
    ax.set_xlabel("Model predicted", fontsize=8)
    ax.set_ylabel("Actual hit rate", fontsize=8)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_title("Calibration (this slate)", fontsize=9)
    ax.tick_params(labelsize=7)
    ax.legend(loc="upper left", fontsize=7); ax.grid(alpha=0.2)
    fig.tight_layout()
    chart_col, _ = st.columns([2, 3])          # cap width to ~40% of the page
    with chart_col:
        try:
            st.pyplot(fig, width="content")   # fixed small size, don't stretch
        except TypeError:
            st.pyplot(fig)                              # older Streamlit: column still caps it
    plt.close(fig)
    st.caption("One slate is a tiny sample — points won't sit perfectly on the line. The Bet Log's "
               "calibration, accumulated over many bets, is the trustworthy version.")
 
# --- full graded board -----------------------------------------------------
st.divider()
C.section_header("📋", "Full graded board")
only = st.radio("Show", ["All graded", "Hits only", "Misses only"], horizontal=True)

# ADDED DIRECTLY ON REQUEST, same real opt-in-for-real-cost pattern Dinger Engine's own L5 Hit
# Rate checkbox already established -- one real fetch per unique player shown, only when this is
# actually turned on. MLB only: retro.l5_l10_hit_rate is built on mlb_engine.get_hitter_recent_
# games, which has no real WNBA/NBA/NCAAMB equivalent on this platform yet -- an honest scope
# limit, not hidden from a person on another sport (the checkbox itself just doesn't render there).
_show_l5_l10 = False
if _active.key == "MLB":
    _show_l5_l10 = st.checkbox("📅 Show Last 5 / Last 10 hit-rate context (real per-player cost)",
                               key="retro_l5_l10")


@st.cache_data(ttl=900, show_spinner=False)
def _load_l5_l10_games(pid: int, season_inner: int, before_date: str):
    return E.get_hitter_recent_games(pid, season_inner, before_date=before_date, n=10)


_graded_all = [g for g in graded if g["Hit"] is not None]


def _render_graded(subset):
    g = pd.DataFrame(subset)
    if not g.empty:
        if only == "Hits only":
            g = g[g["Hit"]]
        elif only == "Misses only":
            g = g[~g["Hit"]]
    if g.empty:
        st.caption("No graded plays match this filter.")
        return
    g = g.sort_values("Conviction", ascending=False)
    g["Result"] = g["Hit"].map({True: "✓", False: "✗"})
    g["Why it missed"] = g.apply(
        lambda r: "" if r["Hit"] else R.explain_pick_miss(r["ModelProb"], r["Market"], r.get("Side", "")),
        axis=1)

    cols = ["Conviction", "Player", "Market", "Side", "Line", "ModelProb", "Actual",
           "Result", "Why it missed", "Why"]
    fmt = {"Model %": "{:.0%}", "Conviction": "{:.2f}×", "Line": "{:g}", "Actual": "{:.1f}"}

    # Team environment -- a real, distinct diagnostic from "Why it missed" above (that one's
    # about probability/variance; this one's about whether the TEAM's own real collective output
    # for this market still matched the model's real expectation, just landed on a different
    # real player). EXTENDED DIRECTLY ON REQUEST beyond MLB-only: confirmed directly that
    # explain_team_environment was already genuinely sport-agnostic under the hood -- it only
    # ever needs Team/Game/Market/Line/Hit/Actual, fields every sport's own graded plays already
    # carry, and retro.MARKET_STAT already has real entries for WNBA/NBA/NCAAMB's own Core-4
    # markets (Points/Rebounds/Assists/Threes Made). The old MLB-only gate here was a real
    # display decision made when this was first built, never a genuine limitation of the
    # function itself -- unlike the L5/L10 checkbox below (which genuinely does depend on an
    # MLB-only engine function) or the blowout-risk/GameMargin features (genuinely gated by real
    # per-sport engine capability). Uses _graded_all (the full real slate), not subset -- a
    # missed player's own real teammates could be filtered out of subset entirely (e.g. "Misses
    # only"), which would silently starve this real comparison of the very plays it needs.
    def _env_summary(r):
        if r["Hit"]:
            return ""
        result = R.explain_team_environment(r.to_dict(), _graded_all)
        if result is None:
            return ""
        verdict = "✅ matched" if result["environment_matched"] else "❌ also cold"
        return (f"{verdict} — team {result['actual_team_total']:g} vs "
               f"{result['expected_team_total']:g} expected ({result['n_teammates']} real players)")
    g["Team environment"] = g.apply(_env_summary, axis=1)
    cols.insert(cols.index("Why it missed") + 1, "Team environment")

    if _show_l5_l10:
        # Real, market-and-line-aware L5/L10 -- see retro.l5_l10_hit_rate's own docstring for
        # why this is NOT the same fixed ">=1 hit" shortcut Dinger Engine's own L5 column uses.
        # before_date=date_str keeps this a genuine point-in-time read for whichever slate is
        # being reviewed, never "as of today" for a historical date.
        season = int(date_str[:4])
        l5_vals, l10_vals = [], []
        for _, r in g.iterrows():
            pid = r.get("PlayerId")
            if pid is None:
                l5_vals.append(None); l10_vals.append(None)
                continue
            games = _load_l5_l10_games(int(pid), season, date_str)
            l5, l10 = R.l5_l10_hit_rate(games or [], r["Market"], r.get("Line"))
            l5_vals.append(l5); l10_vals.append(l10)
        g["L5 Hit%"] = l5_vals
        g["L10 Hit%"] = l10_vals
        cols = cols[:6] + ["L5 Hit%", "L10 Hit%"] + cols[6:]
        fmt["L5 Hit%"] = "{:.0%}"
        fmt["L10 Hit%"] = "{:.0%}"

    show = g[cols]
    styler = (show.rename(columns={"ModelProb": "Model %", "Why": "Why the model liked it"})
              .style.format(fmt, na_rep="—"))
    # Natural width + wide text columns -> horizontal scroll for the two long reason columns.
    try:
        _cl.auto_table(
            styler, width="content", hide_index=True, height=480,
            column_config={
                "Why it missed": st.column_config.TextColumn("Why it missed", width="large"),
                "Why the model liked it": st.column_config.TextColumn("Why the model liked it", width="large"),
                "Player": st.column_config.TextColumn("Player", width="medium"),
            })
    except (TypeError, AttributeError):
        _cl.auto_table(styler, width="content", hide_index=True, height=480)
    if _show_l5_l10:
        st.caption("L5/L10 Hit%: real hit rate over this player's own last 5/10 real games, "
                  "checked against the SAME market and line this specific play was graded "
                  "against — not a fixed \"got a hit\" shortcut. \"—\" means fewer than that "
                  "many real games exist yet, or this market isn't a batter market this read "
                  "covers (pitcher markets aren't included — no real trend source for those yet).")
 
 
_GRADED_TABS = [("All markets", None)] + [(f"{_MARKET_ICONS.get(m, '🔹')} {m}", m) for m in _active_markets]
mkt = C.wrapped_tab_picker(_GRADED_TABS, key="retro_graded_market")
subset = _graded_all if mkt is None else [g for g in _graded_all if g["Market"] == mkt]
_render_graded(subset)
 
if only == "Misses only":
    st.caption("**Why so many high-conviction plays 'missed':** conviction is a *ratio* (model prob ÷ "
               "the typical rate for that market), so a high multiple is **not** a high probability — "
               "always read the Model % column. For HR especially, a 2.5–3.4× lean is still only a "
               "~28–37% chance, so the model itself expects **roughly 2 in 3 to miss**; a night where "
               "most do is normal variance for a high-variance market, not a broken model. The Bet Log's "
               "calibration over many slates — not one cold night — is the real test of whether the "
               "probabilities are honest.")


# ------------------------------------------------------------------ "model caught it" by rank
# ADDED DIRECTLY ON REQUEST: is there a real correlation between how confident the model's own
# pre-game rank was in a market and whether it actually caught? Pulls from grading_history's own
# REAL ACCUMULATED history (every date this page has ever graded and persisted, not just today's
# slate) -- the exact reason rank got added to that module's own schema. Same PALETTE Track
# Record's own calibration chart already uses, for visual consistency across the two pages that
# both answer "is the model's own confidence actually meaningful."
st.divider()
C.section_header("🎯", "Model caught it — by pre-game rank")
st.caption("Across every real graded play this platform has persisted (not just today's slate): "
          "did the model's own #1 pick in a market actually hit more often than its #5? A real, "
          "growing answer, not a guess — each bar needs its own real sample before it appears.")

_PALETTE = {"pos": "#16a34a", "neg": "#dc2626", "model": "#2563eb", "muted": "#94a3b8",
           "grid": "#e5e7eb"}

_rank_sport_keys = [s.key for s in sports.enabled_sports() if s.has_projections]
# A REAL, CONFIRMED FIX, not the original design: st.selectbox's own OPTIONS must be safely
# deepcopy-able -- Streamlit's own widget-state machinery deepcopies them internally. sports.
# Sport objects carry lazily-populated _engine/_projections fields that, once any page anywhere
# has touched .engine/.projections (which happens on essentially every page load), hold a LIVE
# MODULE reference on the shared, global Sport singleton in sports.REGISTRY -- and a raw module
# is not deepcopy-able, a real TypeError, confirmed directly from a real production traceback
# (Retrospective crashing on load). Selecting on plain string keys here instead, exactly the
# same real fix Home.py's own sport tabs already use (a plain st.session_state["sport"] string,
# never the Sport object itself) -- the FULL Sport object is only ever resolved via sports.get(),
# safely, after the widget call, never handed to a widget as its own options/value.
_rank_sport_key = st.selectbox("Sport", _rank_sport_keys,
                               format_func=lambda k: f"{sports.get(k).icon} {sports.get(k).label}",
                               key="retro_rank_sport")
_rank_sport = sports.get(_rank_sport_key)
_rank_market = st.selectbox("Market", ["All markets"] + list(_rank_sport.market_map.keys()),
                            key="retro_rank_market")
# ADDED DIRECTLY ON REQUEST: a real recency scope, reusing fetch_graded_plays' own since_date
# support that already existed (not new plumbing) -- "All time" pools every real date this
# platform has ever graded and persisted; "Last 10 real days" narrows to a real, recent window,
# the same kind of recency lens Dinger Engine/Matchup Lab/this page's own L5-L10 section already
# use elsewhere. A genuinely different real question than "All time" -- has the model's own
# rank-based reliability looked different lately, not just across its whole real history.
_rank_scope = st.radio("Scope", ["All time", "Last 10 real days"], horizontal=True,
                       key="retro_rank_scope")
_rank_since = None
# A REAL, CONFIRMED FIX, not the original design: min_n=20 stayed fixed regardless of scope, but
# Rank 1/2/3 are structurally a ONE-PER-DAY-PER-MARKET event -- a real 10-day window can NEVER
# produce more than 10 real Rank-1 plays, permanently below 20 no matter how much real backfill
# happens within that window. Confirmed directly from a real report: the scoped chart showed one
# giant "Ranks 11+" bar (which naturally pools dozens of real plays per day) and nothing else. A
# real, lower floor for the shorter window -- still a real sample-size discipline, just sized to
# what 10 real days can actually produce, the same reasoning retro.player_calibration's own
# smaller min_plays=8 default already uses one level up for a different real constraint.
_rank_min_n = 20
if _rank_scope == "Last 10 real days":
    _rank_since = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")
    _rank_min_n = 5

@st.cache_data(ttl=300, show_spinner=False)
def _load_rank_history(sport_key: str, since_date, market):
    """REAL, CONFIRMED PERFORMANCE FIX, not the original design: this real database query used
    to run as bare, uncached top-level script code -- meaning it re-ran on EVERY real rerun of
    this page (every widget interaction, every checkbox), regardless of whether either real
    chart further down was even shown. Confirmed directly via a real, reported slowdown: other
    pages got measurably faster after an earlier real cache fix, but this page stayed slow,
    since this real query was never touched by that fix at all -- a genuinely separate real gap
    on this specific page. Read-only, never mutated anywhere downstream (confirmed directly --
    every real use is a read: catch_rate_by_rank/catch_rate_by_conviction_tier/catch_rate_by_
    blowout_margin, a real set comprehension, len()), so caching this is safe. A real, short
    300s TTL, matching this platform's own established convention for read-only, moderately-
    fresh accumulated-history queries -- new real graded slates still show up within minutes,
    not re-queried from scratch on every single real interaction."""
    return GH.fetch_graded_plays(sport_key, since_date=since_date, market=market)


_rank_history = _load_rank_history(_rank_sport.key, _rank_since,
                                   None if _rank_market == "All markets" else _rank_market)
_rank_result = R.catch_rate_by_rank(_rank_history, min_n=_rank_min_n,
                                    market=None if _rank_market == "All markets" else _rank_market)

# ADDED DIRECTLY ON REQUEST: a real, direct answer to "is this thin because real history is
# genuinely still thin, or because something's actually broken" -- computed from _rank_history
# itself (already fetched above, zero new queries), not a guess. Every graded_plays row already
# carries its own real _slate_date (grading_history's own real field, confirmed), so this is
# exact, not estimated.
_rank_distinct_dates = len({r.get("_slate_date") for r in _rank_history if r.get("_slate_date")})
st.caption(f"📅 {_rank_distinct_dates} distinct real date(s) persisted for this sport/market/scope "
          f"— {len(_rank_history)} real graded play(s) total. If this number looks lower than "
          "expected, that's the real, direct answer to why a bucket is still thin (Rank 1 needs "
          "roughly one real date per real observation) — check Retrospective's own real grading "
          "history or the backfill script's own log for how many real dates actually persisted.")

if any(b["n"] > 0 for b in _rank_result):
    # A REAL, CONFIRMED FIX, not the original design: catch_rate_by_rank now always returns all
    # 6 real buckets (see its own docstring) -- every real category renders here always, not just
    # whichever ones happen to clear the floor. Qualifying bars (hit_rate is a real number) get
    # the platform's own real "model" blue; a bucket with real plays that hasn't cleared its own
    # floor yet renders as a muted, honestly-labeled placeholder instead of vanishing entirely --
    # the exact visual difference between "a real, trustworthy read" and "real data exists here,
    # just not enough of it yet" that a silently-missing category couldn't show.
    _bar_colors = [_PALETTE["model"] if b["hit_rate"] is not None else _PALETTE["muted"]
                  for b in _rank_result]
    _bar_heights = [b["hit_rate"] if b["hit_rate"] is not None else 0 for b in _rank_result]
    _bar_text = [f"n={b['n']}" if b["hit_rate"] is not None else f"n={b['n']} (needs {_rank_min_n}+)"
                for b in _rank_result]
    figr = go.Figure(go.Bar(
        x=[b["bucket"] for b in _rank_result], y=_bar_heights,
        marker_color=_bar_colors,
        text=_bar_text, textposition="outside",
        hovertemplate="%{x}<br>hit rate %{y:.0%}<br>%{text}<extra></extra>",
    ))
    figr.update_layout(template="plotly_white", height=360, margin=dict(l=10, r=10, t=30, b=10),
                       yaxis=dict(title="Real hit rate", range=[0, 1], tickformat=".0%"),
                       xaxis=dict(title="Pre-game rank within its own market"))
    st.plotly_chart(figr, width="stretch")
    st.caption(f"Blue bars clear their own real floor ({_rank_min_n}+ real graded plays for this "
              f"scope) — a genuine, trustworthy read. Grey bars have real plays too, just not "
              f"enough of them yet (shown at n={_rank_min_n}+ once they clear it, never before) — "
              "this fills in on its own as more real slates get graded here; it's not something "
              "to force by grading more dates at once.")
else:
    st.info("Not enough real accumulated history yet for this sport/market/scope to show a real "
           "rank-vs-hit-rate read. Keep grading real dates on this page — this fills in on its "
           "own, the same way Track Record's own calibration chart does.")

# ADDED DIRECTLY ON REQUEST, a real, confirmed fix for a real, repeated community frustration:
# "research is shit i was gunna pick bobby witt Jr and josh bell both hit but research said
# helllll no." Reuses _rank_history (already fetched above, zero new queries) -- the same real
# sport/market/scope controls, just a genuinely different real question: not "does pre-game rank
# track outcomes" but "does conviction itself track outcomes, all the way down to the plays that
# never got shown anywhere at all." A fixed min_n=20 regardless of scope, deliberately NOT
# reusing _rank_min_n's own lowered value -- conviction tiers aren't structurally a one-per-day
# event the way Rank 1 is (many real plays can share a tier on the same real day), so they don't
# need the same real, lowered floor Rank 1 needed for a short window.
# ADDED DIRECTLY ON REQUEST, a real, confirmed performance fix: these two real charts
# render every real load regardless of whether anyone looks at them -- real, additive
# Plotly rendering weight (this page already has one real chart above; this was two more,
# unconditionally, every time). A real checkbox gate, matching the SAME established pattern
# this page's own L5/L10 section already uses above -- the real work only happens when
# genuinely requested, not hidden behind a visually-collapsed but still-executing expander.
_show_validation_charts = st.checkbox(
    "📊 Show conviction/blowout-margin validation charts (adds real chart-render cost)",
    key="retro_show_validation_charts")
if _show_validation_charts:
    C.section_header("🔍", "Does conviction itself track real outcomes — including the model's own passes?")
    st.caption("The lowest real tier below is Conviction under 1.2× — plays that never cleared the "
              "real grading floor, so they never showed up as a graded pick anywhere on this "
              "platform. If that tier's own real hit rate runs close to (or above) the higher real "
              "tiers, that's honest evidence the model may be leaving real value on the table by "
              "passing on them. If it runs meaningfully lower, that's real, honest confirmation "
              "those passes are correctly earning their pass.")
    _tier_result = R.catch_rate_by_conviction_tier(_rank_history, min_n=20,
                                                   market=None if _rank_market == "All markets" else _rank_market)
    if any(b["n"] > 0 for b in _tier_result):
        _tier_colors = [_PALETTE["model"] if b["hit_rate"] is not None else _PALETTE["muted"]
                        for b in _tier_result]
        _tier_heights = [b["hit_rate"] if b["hit_rate"] is not None else 0 for b in _tier_result]
        _tier_text = [f"n={b['n']}" if b["hit_rate"] is not None else f"n={b['n']} (needs 20+)"
                     for b in _tier_result]
        figt = go.Figure(go.Bar(
            x=[b["tier"] for b in _tier_result], y=_tier_heights,
            marker_color=_tier_colors,
            text=_tier_text, textposition="outside",
            hovertemplate="%{x}<br>hit rate %{y:.0%}<br>%{text}<extra></extra>",
        ))
        figt.update_layout(template="plotly_white", height=360, margin=dict(l=10, r=10, t=30, b=10),
                           yaxis=dict(title="Real hit rate", range=[0, 1], tickformat=".0%"),
                           xaxis=dict(title="Conviction tier at pick time"))
        st.plotly_chart(figt, width="stretch")
        st.caption(f"Blue bars clear their own real floor (20+ real graded plays for this scope) — a "
                  f"genuine, trustworthy read. Grey bars have real plays too, just not enough of "
                  f"them yet — this fills in on its own as more real slates get graded here.")
    else:
        st.info("Not enough real accumulated history yet for this sport/market/scope to show a real "
               "conviction-vs-hit-rate read. Keep grading real dates on this page — this fills in on "
               "its own, the same way Track Record's own calibration chart does.")

    # ADDED DIRECTLY ON REQUEST, the real validation half of a real, two-part fix for a real,
    # repeated community pain point: "blowouts causing failed parlays" / "players forget how to play
    # after halftime." Gated by hasattr on the real sport's own engine module (only a sport with
    # get_game_margin -- currently WNBA -- ever accumulates real GameMargin data at all; showing this
    # chart for MLB/NFL would just be a permanently-empty, confusing section). Reuses _rank_history
    # (already fetched above, zero new queries) -- the same real sport/market/scope controls, one
    # more genuinely different real question: does the FINAL outcome of a game (not pre-game
    # conviction) correlate with real hit rate.
    if hasattr(_rank_sport.engine, "get_game_margin"):
        C.section_header("⚠️", "Does a lopsided final game actually predict a lower real hit rate?")
        st.caption("basketball_projections.blowout_risk_tag already flags a game as elevated risk "
                  "live, pre-game, off a real spread — but its own 10-point threshold was honestly "
                  "marked as \"not a backtested cutoff.\" This is the real check: using each real "
                  "game's own FINAL margin (the one real, retroactively-computable substitute for a "
                  "pre-game spread, which can never be recovered once a game is over), does a "
                  "genuinely lopsided game actually correlate with a lower real hit rate for props "
                  "in that same game — and is 10 points actually the right real number.")
        _margin_threshold = st.slider("Blowout threshold (final margin, points)", 5.0, 25.0, 10.0, 1.0,
                                      key="retro_blowout_threshold",
                                      help="The real cutoff between 'Competitive' and 'Blowout' below "
                                          "-- move this to see whether a different real number "
                                          "separates hit rates more clearly than 10.")
        _margin_result = R.catch_rate_by_blowout_margin(
            _rank_history, threshold=_margin_threshold, min_n=20,
            market=None if _rank_market == "All markets" else _rank_market)
        if any(b["n"] > 0 for b in _margin_result):
            _margin_colors = [_PALETTE["model"] if b["hit_rate"] is not None else _PALETTE["muted"]
                              for b in _margin_result]
            _margin_heights = [b["hit_rate"] if b["hit_rate"] is not None else 0 for b in _margin_result]
            _margin_text = [f"n={b['n']}" if b["hit_rate"] is not None else f"n={b['n']} (needs 20+)"
                            for b in _margin_result]
            figm = go.Figure(go.Bar(
                x=[b["bucket"] for b in _margin_result], y=_margin_heights,
                marker_color=_margin_colors,
                text=_margin_text, textposition="outside",
                hovertemplate="%{x}<br>hit rate %{y:.0%}<br>%{text}<extra></extra>",
            ))
            figm.update_layout(template="plotly_white", height=360, margin=dict(l=10, r=10, t=30, b=10),
                               yaxis=dict(title="Real hit rate", range=[0, 1], tickformat=".0%"),
                               xaxis=dict(title="Game's own final margin"))
            st.plotly_chart(figm, width="stretch")
            st.caption(f"Blue bars clear their own real floor (20+ real graded plays for this "
                      f"scope) — a genuine, trustworthy read. Grey bars have real plays too, just "
                      f"not enough of them yet — this fills in on its own as more real WNBA slates "
                      f"get graded here, going forward from when this was added.")
        else:
            st.info("Not enough real accumulated history yet for this sport/market/scope to show a "
                   "real blowout-vs-hit-rate read. GameMargin only starts accumulating from real "
                   "slates graded through this page after this feature was added — keep grading "
                   "real dates here, and this fills in on its own.")

        # EXTENDED DIRECTLY ON REQUEST, the real, deeper follow-up: splits the same real blowout
        # question above by WHICH SIDE a player was actually on -- a real, live example named
        # directly: LV Aces 66 @ NY Liberty 99, with real, legitimate stars stuck under their own
        # real lines. Gated by its own real engine capability (get_team_margins), same real
        # pattern as GameMargin's own gate. Reuses _margin_threshold (the same real slider right
        # above) rather than a second, separate slider -- both real charts are answering
        # variations on the same real question, at the same real cutoff, deliberately.
        if hasattr(_rank_sport.engine, "get_team_margins"):
            C.section_header("\u2696\ufe0f", "Does it matter which side of the blowout a player was on?")
            st.caption("The chart above pools BOTH sides of a real blowout into one bucket -- but "
                      "a losing team's own real stars fading (less real reason to keep pushing, "
                      "down big) and a winning team's own real stars getting real, deliberate "
                      "rest (an intentional coaching call, once the outcome is safe) are "
                      "genuinely different real phenomena. This splits them, using the same real "
                      "threshold above.")
            _role_result = R.catch_rate_by_team_role_in_blowout(
                _rank_history, threshold=_margin_threshold, min_n=20,
                market=None if _rank_market == "All markets" else _rank_market)
            if any(b["n"] > 0 for b in _role_result):
                _role_colors = [_PALETTE["model"] if b["hit_rate"] is not None else _PALETTE["muted"]
                                for b in _role_result]
                _role_heights = [b["hit_rate"] if b["hit_rate"] is not None else 0 for b in _role_result]
                _role_text = [f"n={b['n']}" if b["hit_rate"] is not None else f"n={b['n']} (needs 20+)"
                             for b in _role_result]
                figr2 = go.Figure(go.Bar(
                    x=[b["bucket"] for b in _role_result], y=_role_heights,
                    marker_color=_role_colors,
                    text=_role_text, textposition="outside",
                    hovertemplate="%{x}<br>hit rate %{y:.0%}<br>%{text}<extra></extra>",
                ))
                figr2.update_layout(template="plotly_white", height=360, margin=dict(l=10, r=10, t=30, b=10),
                                    yaxis=dict(title="Real hit rate", range=[0, 1], tickformat=".0%"),
                                    xaxis=dict(title="That player's own team's real result"))
                st.plotly_chart(figr2, width="stretch")
                st.caption("Blue bars clear their own real floor (20+ real graded plays for this "
                          "scope). Grey bars have real plays too, just not enough of them yet \u2014 "
                          "this fills in on its own as more real WNBA slates get graded here.")
            else:
                st.info("Not enough real accumulated history yet for this sport/market/scope to "
                       "show a real winning-vs-losing-side read. TeamMargin only starts "
                       "accumulating from real slates graded through this page after this "
                       "feature was added \u2014 keep grading real dates here, and this fills in on "
                       "its own.")
