"""
NCAAF Game Lab — game-level signals: moneyline win probability, projected spread and total,
quarter winners, and half winners. The first game-level modeling page on this platform for
NCAAF, specifically built for games where DK has no player props available.

TWO DISTINCT DATA TIERS, with real, honest provenance per tier:

  TIER 1 — SCHEDULE-BASED (shown by default, Week-1 ready, fully proven):
    Moneyline win probability, projected spread, projected total. Built entirely from the
    already-cached schedule's home_points/away_points -- the same data source every other NCAAF
    signal already uses. Zero new data dependencies. Available as soon as any completed games
    exist in the schedule cache.

  TIER 2 — DRIVES-BASED (opt-in checkbox, explicitly flagged as unverified):
    Quarter winner probabilities (Q1, Q2, Q3, Q4) and half winner probabilities (H1, H2).
    Requires the drives cache (ncaaf_data.DRIVES_PATH), which was built against CFBD field
    names cross-confirmed from third-party sources -- not CFBD's own official schema verified
    directly -- and whose start_period field this tier's per-period bucketing entirely depends on.
    Gated behind an opt-in checkbox for exactly this reason, same posture as Command Center's
    own de-vigged moneylines section (which costs real API quota) -- this costs real
    data-integrity trust until one real, live completed-week drive response verifies it.

METHOD: Normal distribution for full-game scores (football scoring as a sum of fixed-chunk
events: 3/6/7/8 pts, CLT applies -- much better fit than Poisson for final scores). Odds-ratio
blend for projected score (same math as QB matchup projections, applied at the game level).
Standard deviation floored at 7 pts for full game, 3 pts per period -- minimum meaningful
football score variance. See ncaaf_projections.simulate_ncaaf_game's own docstring for full
reasoning.
"""

import os

import streamlit as st

import card_links as _CL   # Dec 1 (owner): tap a player or game row to open its card
import components as C
import styling  # installs theme-proof .theme_gradient
import pandas as pd
from datetime import datetime
import pytz

import sports
import ncaaf_engine as E
import ncaaf_shared_cache as NSC
import ncaaf_projections as P
from streamlit_page_cache import compute_once, invalidate_page

_active = sports.active()
eastern = pytz.timezone("US/Eastern")
game_dt, slot_of, SLOT_ORDER = sports.game_dt, sports.slot_of, sports.SLOT_ORDER

C.base_css()
C.page_header("🏟️", "NCAAF Game Lab",
             "Moneyline win probability, projected spread/total, and (when drive data is "
             "available) quarter and half winner probabilities — the first game-level modeling "
             "on this platform, built specifically for NCAAF slates where player props aren't "
             "available.")
st.warning("**Nothing on this page is a proven game-line edge.** The win probability / spread / total below lost "
           "to the closing line in a backtest of 859 FBS games (47-48% against the spread; 52.4% breaks even). The "
           "📐 Ratings model v2 just below looked better on 2025 (55% at 7+ points) but went 8-20 live, with nearly every "
           "pick on the home team; fixed Nov 14 (home field had been inflated by FBS-vs-FCS blowouts), the retest is a "
           "coin flip (about 50% in 2026). Its picks are tracked, not recommended. For college football bets, the "
           "player props below have the track records.", icon="⚠️")

if not sports.require_sport(["NCAAF"], "NCAAF Game Lab"):
    st.stop()

# Nov 20 (owner: the Game Labs "based on how we are trending the site" -- and logging): the board first
import game_lines_table as _GLT
_GLT.lab_section("NCAAF", key="ncaaf_board")

# Nov 2: college spreads, ratings model v2 (game_picks.py) -- shown first, whatever the date picker says.
with st.expander("📐 Ratings model v2 — college spreads (tracking)", expanded=True):
    st.caption("Opponent-adjusted offense/defense ratings + home field, fitted on this season's FBS results.")
    @st.cache_data(ttl=120, show_spinner=False)
    def _load_gp():                                                     # Nov 14: not on every click
        import model_store as _MS
        return _MS.load_game_picks("NCAAF")

    try:
        import game_picks as GP
        _gp = _load_gp()
    except Exception:                                                   # noqa: BLE001
        GP, _gp = None, []
    if not _gp:
        st.caption("No projections saved yet — they're captured several times a day before kickoff "
                   "(capture-game-picks) and graded the morning after.")
    else:
        _now = datetime.now(pytz.utc)
        _up = [p for p in _gp if datetime.fromisoformat(p["kickoff"]) > _now]
        _s = GP.summary(_gp)
        m1, m2, m3 = st.columns(3)
        m1.metric("Record (total, this season)", str(_s["record"]).replace("-", "–"),   # Dec 8 (QC): same label & dash
                  None if _s["hit"] is None else f"{_s['hit']:.0%}",
                  delta_color="off", help="Graded against the LAST line captured before kickoff; 52.4% breaks even at -110.")
        m2.metric("Line moved toward picks", "—" if _s["avg_clv"] is None else f"{_s['avg_clv']:+.1f} pts",
                  help="Closing-line value: the market moving toward a pick after it was made is the best early sign "
                       "of a real edge.")
        m3.metric("Upcoming games", len(_up))
        if _up:                                                 # Nov 7: Date / Time slot / Game, earliest first
            _up = C.date_slot_select(_up, key="ncaaf_v2")
            _v2_teams = C.team_names(_up)
            _up = C.game_select(_up, key="ncaaf_v2_game")
            _up = C.team_select(_up, key="ncaaf_v2_team", options=_v2_teams)     # Nov 16: Find a team, every Game Lab
        if _up:
            # Nov 16: the site standard -- previews with each lean's recent form (game_previews.py), not a bare table
            import game_previews as GPV
            import pick_records as PR
            import todays_best as TB

            def _norm(p):
                line = p.get("close_line") if p.get("close_line") is not None else p.get("line")
                q = dict(p, home_spread=None if line is None else -line, edge=p.get("close_edge", p.get("edge")))
                if q.get("model_p") is None:
                    try:
                        q["model_p"] = TB._home_p(q, "NCAAF")
                    except Exception:                                   # noqa: BLE001
                        q["model_p"] = None
                return q

            try:
                _recs = PR.lean_records("NCAAF", recs=_gp)
            except Exception:                                           # noqa: BLE001
                _recs = {}
            _kick = lambda p: datetime.fromisoformat(p["kickoff"]).astimezone(pytz.timezone("US/Eastern")).strftime("%a %-I:%M %p")  # noqa: E731
            _ord = C.by_kickoff(_up)
            _prev = GPV.preview_rows(
                "NCAAF", [_norm(p) for p in _ord], _recs, _kick,
                use=lambda p: ("⚠️ held: " if p.get("held") else "") + (p.get("pick_label") or "—"),
                tag=lambda p: {"use": "🎯 Single"} if p.get("pick_label") and not p.get("held") else {},
                extras=lambda p: {"News check": " · ".join(p.get("flags") or []) or "—"})
            for r in _prev:
                r["Tracking pick"] = r.pop("Use")                       # this page's picks are tracked, not Use tags
                if _ord[r["_i"]].get("neutral"):
                    r["Game"] += " (neutral)"
            _top = GPV.spotlight(_prev)
            if _top:
                st.markdown("**Worth a look first**")
                for r in _top:
                    st.markdown(f"- **{r['_lean']}** ({r['Game']}, {r['Tip (ET)']}): a tracking pick; the model is "
                                f"{r['Gap (pts)']:.1f} points from the market. Leans of this size: {r['Form (30 days)']}.")
            if st.toggle("Biggest disagreements first", value=False, key="ncaaf_v2_bygap"):
                _prev = sorted(_prev, key=lambda r: -(r["Gap (pts)"] or 0))
            # Nov 23 (owner): the total beside the model's read, plainer headers, and a bulleted key
            _cols = ["Tip (ET)", "Game", GPV.BET, GPV.AGREE, GPV.blow_col("NCAAF"), "Gap (pts)", "Tracking pick",
                     "Model has", GPV.MARKET, GPV.SIDE, GPV.TOTAL, "Form (30 days)", GPV.LAST, "News check"]
            with st.expander("📖 How to read this table — every column and symbol", expanded=False):
                st.markdown(GPV.legend_md([
                    "**Tracking pick** — the model's side when it's far enough off the book to track; tracked, not a "
                    "tested bet (⚠️ held = news the model can't see).",
                    "**News check** — quarterback changes or a line moving against the pick since it opened.",
                    "**(neutral)** after a game = played at a neutral site, so no home field."]))
            _CL.auto_table(sport=_active.key, data=pd.DataFrame(_prev)[_cols].rename(columns={"Tip (ET)": "Kickoff (ET)"}), hide_index=True,
                         width="stretch")
        _h = GP.summary(_gp, held=True)
        if _h["graded"]:
            st.caption(f"Held picks (news flags, not in the record above): {_h['record']}.")
        if _s["by_edge"]:
            st.caption("By gap: " + " · ".join(f"{b['edge']} pts: {b['record']} ({b['hit']:.0%})" for b in _s["by_edge"]))
        st.caption(f"⚠️ held = the model doesn't know news: a quarterback change, or the line moving "
                   f"{GP.LINE_MOVE_HOLD:g}+ points against the pick since it opened. Check injuries before betting those; "
                   "they're tracked separately.")
        st.caption(f"A pick is the side the model favors when it's {GP.PICK_EDGE:g}+ points off the books' consensus "
                   "spread. Tracking only: no 🔒 until the live record holds above ~53% over a few weeks. Spreads only — "
                   "the same ratings lost on totals in the backtest.")

# Nov 12: player props for this week's games (the Best Bets board's saved, priced props)
with st.expander("🎯 Player props", expanded=True):
    import props_section as PS
    PS.render("NCAAF", datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d"), title="Today's priced props")


@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def load_slate_meta(date_str: str):
    """Load just the game-level meta, not full player rows -- Game Lab doesn't need player data. Nov 14: from the
    schedule alone (ncaaf_engine.slate_meta); the full slate is only a fallback."""
    try:
        import ncaaf_engine as _NE
        meta = _NE.slate_meta(date_str)
        if meta:
            return meta
    except Exception:                                           # noqa: BLE001
        pass
    _, meta = NSC.load_ncaaf_slate_cached(date_str)
    return meta


@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def load_game(date_str: str, stats_date_str: str, home_name: str, away_name: str, hfa: float = 0.0):
    """All signals for one specific game -- cached per game so switching games reuses data.

    TWO DIFFERENT DATES, same real pattern as QB Lab/Matchup Lab/Player Lines: date_str picks
    which GAME to analyze (tomorrow's real 2026 matchup); stats_date_str picks which season's
    own historical data POWERS the scoring rates. When the baseline toggle is active,
    stats_date_str resolves to 2025 via _infer_season("2026-02-01") -- the full, complete prior
    season -- so the simulation uses last season's real scoring context for both teams."""
    # Stats date drives schedule/week for scoring rate lookups
    stats_season = E._infer_season(stats_date_str)
    stats_schedule = E.get_schedule(stats_season) if stats_season else []
    stats_week = E._resolve_week(stats_schedule, stats_date_str) or 999

    league_avg = E.get_league_average_scoring(stats_date_str)

    home_scoring = E.get_team_recent_scoring(home_name, stats_schedule, stats_week)
    away_scoring = E.get_team_recent_scoring(away_name, stats_schedule, stats_week)
    home_allowed = E.get_team_points_allowed(home_name, stats_date_str)
    away_allowed = E.get_team_points_allowed(away_name, stats_date_str)

    game_result = P.simulate_ncaaf_game(home_scoring, away_scoring, home_allowed, away_allowed,
                                        league_avg, hfa=hfa)

    home_period = E.get_team_period_scoring(home_name, stats_date_str)
    away_period = E.get_team_period_scoring(away_name, stats_date_str)
    period_result = P.simulate_period_winners(home_period, away_period)

    return game_result, period_result, home_scoring, away_scoring, home_allowed, away_allowed, league_avg


# --- controls ----------------------------------------------------------------
c1, c2 = st.columns([2, 1])
with c1:
    target_date = st.date_input("Slate date", datetime.now(eastern))
with c2:
    if st.button("🔄 Refresh"):
        invalidate_page("ncaaf_gl")
        st.cache_data.clear()
        st.rerun()
date_str = target_date.strftime("%Y-%m-%d")

with st.spinner("Loading this week's slate..."):
    meta = load_slate_meta(date_str)

if not meta:
    st.info("No games scheduled for this date — try a different date.", icon="🕐")
    st.stop()

meta = C.scope_meta("NCAAF", "NCAAF", meta, date_str, key="gl_scope")
# Sort by real game time, not alphabetically -- same established pattern as Matchup Lab
meta_sorted = sorted(meta, key=lambda m: m.get("game_date") or "~")
# Nov 7: Time slot + start times in the Game list, like Best Bets
_slots = sorted({sports.slot_of(game_dt(m.get("game_date"))) for m in meta_sorted}, key=lambda x: sports.SLOT_ORDER.get(x, 9))
_gs1, _gs2 = st.columns([1, 2])
_slot = _gs1.selectbox("Time slot", ["All slate"] + _slots, key="gl_slot")
if _slot != "All slate":
    meta_sorted = [m for m in meta_sorted if sports.slot_of(game_dt(m.get("game_date"))) == _slot] or meta_sorted
game_options = {f"{m['away_name']} @ {m['home_name']}": m for m in meta_sorted}
_when = {k: game_dt(m.get("game_date")) for k, m in game_options.items()}
game_label = _gs2.selectbox("Game", list(game_options.keys()),
                            format_func=lambda g: g if _when.get(g) is None else f"{_when[g].strftime('%a %-I:%M %p')} — {g}")
selected = game_options[game_label]
home_name = selected["home_name"]
away_name = selected["away_name"]
C.weather_note("NCAAF", date_str, [game_label])                 # Nov 8: kickoff weather

# 2025-BASELINE TOGGLE — same real mechanism as QB Lab/Matchup Lab/Player Lines.
# This is the direct fix for "no completed games yet": the 2025 schedule and scoring data
# are already cached (refresh_ncaaf.py always pulls both years since the fix earlier this
# session), so _infer_season("2026-02-01") correctly resolves to 2025 and returns a full
# season of real scoring rates for both teams.
show_2025_baseline = st.checkbox(
    "📊 Use 2025 season baseline (limited 2026 data so far)",
    value=datetime.now(pytz.timezone("US/Eastern")).month in (7, 8, 9),   # Nov 18: only early-season default
    help="Uses last season's real scoring rates for both teams. Real transfers, scheme changes, "
        "and personnel differences since 2025 aren't reflected -- clearly a stand-in, not a "
        "claim about 2026 form. The model will update automatically as 2026 games are played.")
stats_date_str = "2026-02-01" if show_2025_baseline else date_str

if show_2025_baseline:
    st.info("📊 **Using 2025 season data.** Today's real matchup is current — scoring rates "
           "below are last season's. Roster and scheme changes since 2025 aren't reflected.",
           icon="📊")

show_period = st.checkbox(
    "📡 Show quarter and half winner probabilities (requires drive data — flagged as unverified)",
    help="Period-level probabilities are computed from the drives cache, which was built against "
        "CFBD field names cross-confirmed from third-party sources, not CFBD's own official schema "
        "directly. The moneyline section above uses schedule data only and is always reliable.")

# Nov 22 (owner): home field in the scoring-rate model too -- the ratings model's own backtested 2.5 points, none at a
# neutral site
import game_picks as _GPm
_NEUTRAL = str(selected.get("neutral_site")).lower() in ("true", "1")
_HFA = 0.0 if _NEUTRAL else float(_GPm.FIXED_HFA)
with st.spinner(f"Simulating {away_name} @ {home_name}..."):
    game_result, period_result, home_scoring, away_scoring, home_allowed, away_allowed, league_avg = load_game(
        date_str, stats_date_str, home_name, away_name, _HFA)

# Nov 18 -- one model, one answer: when the ratings model (v2, above) has this game, the moneyline / spread / total
# below is simulated around ITS projection (game_sim.py, the same as every other Game Lab) instead of the older
# scoring-rate numbers, which could disagree with it.
_v2_rec = None
try:
    _key = lambda x: " ".join(str(x or "").lower().split())                    # noqa: E731
    for _p in (_gp or []):
        if _key(_p.get("home")) == _key(home_name) and _key(_p.get("away")) == _key(away_name) \
                and _p.get("model_margin") is not None and _p.get("model_total") is not None:
            if _v2_rec is None or str(_p.get("kickoff")) >= str(_v2_rec.get("kickoff")):
                _v2_rec = _p
except NameError:
    _v2_rec = None
if _v2_rec is not None and not show_2025_baseline:          # Nov 22: the 2025 box now switches the projection too
    import game_sim as _GS
    import todays_best as _TB
    _sim = _GS.simulate("NCAAF", _v2_rec["model_margin"], _v2_rec["model_total"], key=_v2_rec.get("game_id") or game_label)
    if _sim:
        _hp = _TB._home_p(_v2_rec, "NCAAF")
        _hp = _sim["sim_home_win"] if _hp is None else _hp
        game_result = {"home_win_prob": _hp, "away_win_prob": 1 - _hp, "proj_home_score": _sim["proj_home_score"],
                       "proj_away_score": _sim["proj_away_score"], "proj_spread": _sim["proj_spread"],
                       "proj_total": _sim["proj_total"], "n_sims": _sim["n_sims"], "_v2": True,
                       "home_std": _TB.MARGIN_SD["NCAAF"], "away_std": _TB.MARGIN_SD["NCAAF"]}

st.markdown(f"## {away_name} @ {home_name}")
st.caption(f"20,000 simulations · Normal score distribution · Odds-ratio blend · "
          f"League avg scoring: {league_avg:.1f} pts/team-game" if league_avg else
          "20,000 simulations · No completed 2026 games yet — check the \"Use 2025 season baseline\" box above")

# --- Team strength indicators -----------------------------------------------
C.section_header("📊", "Team scoring context")
col1, col2 = st.columns(2)
with col1:
    st.markdown(f"**{away_name} (Away)**")
    if away_scoring:
        st.metric("Recent avg scored", f"{away_scoring['recent_avg']:.1f}",
                 delta=f"{away_scoring['recent_avg'] - away_scoring['season_avg']:+.1f} vs season",
                 delta_color="normal")
    else:
        st.caption("No completed games yet")
    if away_allowed:
        st.metric("Recent avg allowed", f"{away_allowed['recent_avg']:.1f}",
                 delta=f"{away_allowed['recent_avg'] - away_allowed['season_avg']:+.1f} vs season",
                 delta_color="inverse")
with col2:
    st.markdown(f"**{home_name} (Home)**")
    if home_scoring:
        st.metric("Recent avg scored", f"{home_scoring['recent_avg']:.1f}",
                 delta=f"{home_scoring['recent_avg'] - home_scoring['season_avg']:+.1f} vs season",
                 delta_color="normal")
    else:
        st.caption("No completed games yet")
    if home_allowed:
        st.metric("Recent avg allowed", f"{home_allowed['recent_avg']:.1f}",
                 delta=f"{home_allowed['recent_avg'] - home_allowed['season_avg']:+.1f} vs season",
                 delta_color="inverse")

st.caption("Recent = last 4 games (n=4). Delta vs season shown; positive delta on scoring is good "
          "(trending up), negative delta on allowed is good (trending tighter). Raw points, not adjusted for "
          "opponents or home field; the projection below does both.")

# --- Moneyline / spread / total (Tier 1, schedule-based) --------------------
st.divider()
C.section_header("🎯", "Moneyline / spread / total — schedule data")

if not game_result:
    st.info(
        "Not enough completed games on file for a reliable projection yet — this page's signals "
        "fill in as the season progresses. Come back after a few games have been played.",
        icon="🕐")
else:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(f"{away_name} ML", f"{game_result['away_win_prob']:.1%}")
    m2.metric(f"{home_name} ML", f"{game_result['home_win_prob']:.1%}")
    spread_label = (f"{home_name} -{abs(game_result['proj_spread']):.1f}"
                   if game_result["proj_spread"] > 0
                   else f"{away_name} -{abs(game_result['proj_spread']):.1f}")
    m3.metric("Projected spread", spread_label)
    m4.metric("Projected total", f"{game_result['proj_total']:.1f}")

    if game_result.get("_v2"):
        st.caption(f"Proj: {away_name} **{game_result['proj_away_score']:.1f}** — "
                   f"{home_name} **{game_result['proj_home_score']:.1f}** · the ratings model (v2) above, simulated "
                   f"{game_result['n_sims']:,} times with finishes spread like real FBS games (15 points around the "
                   "projection). The scoring-rate numbers this section used to show are retired where v2 has the game.")
    else:
        st.caption(f"Proj: {away_name} **{game_result['proj_away_score']:.1f}** — "
                  f"{home_name} **{game_result['proj_home_score']:.1f}** · "
                  f"Std: {game_result['away_std']:.1f} / {game_result['home_std']:.1f} · "
                  f"{game_result['n_sims']:,} sims · scoring-rate model"
                  + (" on 2025 scoring rates" if show_2025_baseline else " (the ratings model has no projection for this game)")
                  + (" · neutral site, no home field" if _NEUTRAL else f" · home field {_HFA:.1f} pts"))

    with st.expander("What the win probability means — and what it doesn't"):
        st.markdown(f"""
This is a **model probability**, not a market price. It answers: given each team's own recent
scoring rate and recent points allowed, adjusted for this specific matchup, how often does each
team win across {game_result['n_sims']:,} simulated games?

**What it genuinely reflects:** each team's own recent offensive output vs. this specific
opponent's recent defensive performance, via an odds-ratio blend (the same math as QB
matchup projections on this platform).

**What it does NOT reflect:**
- (Home field IS included: 2.5 points to the home team, none at a neutral site)
- Injuries, weather, travel, or scheme-specific adjustments
- Quarterback-specific passing game — this is team-level aggregate offense/defense, not
  QB-grade
- The market's own probability (de-vigged from DK's moneyline) — use the de-vigged moneylines
  section in Command Center to compare this model against what the market actually believes

**When this is most/least useful:** most useful for identifying games where the model and the
market meaningfully disagree — largest potential value signal. Least useful on its own for
marquee, heavily-traded games where the market has more information.
        """)

# --- Quarter / half winners (Tier 2, drives-based) ---------------------------
if show_period:
    st.divider()
    C.section_header("⏱️", "Quarter and half winner probabilities — drive data (unverified)")
    st.warning(
        "**This section uses the drives cache**, built against CFBD field names cross-confirmed "
        "from third-party sources but not CFBD's own official schema directly. "
        "start_period (the field this section's per-period bucketing depends on) is plausible "
        "but still unverified against a real completed-week drive response. "
        "The moneyline section above uses schedule data only and is always reliable.",
        icon="⚠️")

    if not period_result:
        st.info(
            "No drive data on file yet — either no completed games have been played, or the "
            "drives cache hasn't been populated. Run `refresh_ncaaf.py` after games complete.",
            icon="🕐")
    else:
        # Quarter table
        period_labels = {1: "Q1", 2: "Q2", 3: "Q3", 4: "Q4", "h1": "1st Half", "h2": "2nd Half"}
        rows = []
        for key, label in period_labels.items():
            data = period_result.get(key)
            if not data:
                continue
            rows.append({
                "Period": label,
                f"{away_name} win%": f"{data['away_win_prob']:.1%}",
                f"Proj {away_name}": f"{data['proj_away']:.1f}",
                f"Proj {home_name}": f"{data['proj_home']:.1f}",
                f"{home_name} win%": f"{data['home_win_prob']:.1%}",
            })
        if rows:
            _CL.auto_table(sport=_active.key, data=pd.DataFrame(rows), hide_index=True, width="stretch")
            st.caption("Win% from normal distribution simulation per period, clipped at 0 pts. "
                      "Ties counted separately, so home + away win% may not sum to exactly 100%.")

        # Full-game via drives (as a cross-check against the schedule-based result)
        full = period_result.get("full")
        if full and game_result:
            diff = abs(full["home_win_prob"] - game_result["home_win_prob"])
            if diff > 0.1:
                st.warning(
                    f"Drive-based full-game win probability ({full['home_win_prob']:.1%} home) "
                    f"diverges from the schedule-based result "
                    f"({game_result['home_win_prob']:.1%} home) by {diff:.1%}. "
                    "A large gap here is real, valuable signal about the drives data quality "
                    "for this specific team/matchup — worth flagging rather than choosing one.",
                    icon="🔍")

st.caption("Home field: 2.5 points (none at a neutral site), the same as the ratings model. No weather/travel/injury adjustment, "
          "schedule-based std is a simplification. Quarter/half section additionally depends on "
          "unverified drive cache field names. Compare against the market's own de-vigged "
          "moneyline (Command Center → Show de-vigged moneylines) before acting on this.")

