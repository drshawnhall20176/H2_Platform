"""
QB Lab — matchup-aware Pass Yards projections PLUS a TD:INT regression table.

The honest NFL counterpart to MLB's Pitching Lab. Two real signals, not a forced port of
Pitching Lab's exact mechanics: matchup-aware Pass Yards projections (each QB's own recent-form
average, scaled by how much this week's opponent's pass defense allows relative to league
average — the same odds-ratio-style adjustment Pitching Lab's own Proj K applies), and a TD:INT
efficiency table comparing each QB's recent rates against their own season-long rates, flagging a
meaningful divergence — built from real confirmed data (TD/INT counts), not a fabricated "NFL
FIP" this platform doesn't have the tracking data to support honestly. See
nfl_projections.build_qb_matchup_projections and build_qb_efficiency_table for the full reasoning
behind each.
"""

import streamlit as st

import card_links as _CL   # Dec 1 (owner): tap a player or game row to open its card
import components as C
import styling  # installs theme-proof .theme_gradient (readable in light + dark)
import pandas as pd
from datetime import datetime
import pytz
import model_view as MV

import sports
import nfl_engine as E
game_dt, slot_of, SLOT_ORDER = sports.game_dt, sports.slot_of, sports.SLOT_ORDER
import nfl_shared_cache as NSC
import nfl_projections as P
from streamlit_page_cache import compute_once, invalidate_page

_active = sports.active()
eastern = pytz.timezone("US/Eastern")

C.base_css()
C.page_header("🏈", "QB Lab",
             "Matchup-aware Pass Yards projections and a TD:INT regression table — the honest NFL "
             "counterpart to Pitching Lab's ERA-vs-FIP framing and matchup-adjusted K projections, "
             "built on real confirmed play data rather than a forced port of baseball's formulas.")

if not sports.require_sport(["NFL"], "QB Lab"):
    st.stop()


@st.cache_data(ttl=600, show_spinner=False)
def load(date_str: str, stats_date_str: str):
    rows, meta = NSC.load_nfl_slate_cached(date_str, stats_date_str=stats_date_str)
    qb_rows = [r for r in rows if r["Position"] == "QB"]

    opps = sorted({r["Opp"] for r in qb_rows if r.get("Opp")})
    opp_stats = {opp: E.get_team_allowed_stats(opp, stats_date_str, n=None) for opp in opps}
    opp_pass_allowed = {opp: s.get("passing_yards", 0.0) for opp, s in opp_stats.items()}
    opp_rush_allowed = {opp: s.get("rushing_yards", 0.0) for opp, s in opp_stats.items()}
    league_avg_pass = E.get_league_average_pass_yards_allowed(stats_date_str)
    league_avg_rush = E.get_league_average_rush_yards_allowed(stats_date_str)
    matchup_proj = P.build_qb_matchup_projections(rows, opp_pass_allowed, league_avg_pass,
                                                  opp_rush_allowed, league_avg_rush)

    season_logs = {r["_pid"]: E.get_player_season_games(r["_pid"], stats_date_str) for r in qb_rows}
    efficiency = P.build_qb_efficiency_table(rows, season_logs)

    return matchup_proj, efficiency, meta, len(qb_rows)


target_date = st.date_input("Slate date", datetime.now(eastern))
date_str = target_date.strftime("%Y-%m-%d")

show_2025_baseline = st.checkbox("📊 Use 2025 season baseline (limited 2026 data so far)", value=True,
    help="Uses last season's real player data. Uncheck once 2026 Week 1 games are in the books.")
stats_date_str = "2025-12-01" if show_2025_baseline else date_str
if show_2025_baseline:
    st.info("📊 **Using 2025 season data.** Today's real matchups are current — projections use last season's game logs.", icon="📊")

with st.spinner("Loading..."):
    matchup_proj, efficiency, meta, n_qbs = compute_once("nfl_qb", load, date_str, stats_date_str)

if not matchup_proj and not efficiency:
    st.info(
        "No QB has a completed game yet **this season**, so there's no real recent-form data to "
        "project from — this is expected for the first week of a new season, not a data problem "
        "with this specific date. This page's own signals stay empty until real Week 1 games are "
        "actually in the books (deliberately: blending last season's game log with this one's "
        "risks mixing the wrong 'week 6' together). **For player prop decisions right now, use "
        "Best Bets or Graded Picks instead** — those already fall back to last season's full "
        "stats as a real, tested baseline, so they keep working even before this season's first "
        "snap. This page will start filling in once real games are actually completed.",
        icon="🕐")
    st.stop()

# Slot and game filters -------------------------------------------------------
meta = C.scope_meta("NFL", "NFL", meta, date_str, key="qb_scope")
_shown = {m["label"] for m in meta}
matchup_proj = [r for r in matchup_proj if r.get("Game") in _shown]
efficiency = [r for r in efficiency if r.get("Game") in _shown]
for _m in meta:
    _m["_slot"] = slot_of(game_dt(_m.get("game_date")))
slots_present = sorted({m["_slot"] for m in meta}, key=lambda s: SLOT_ORDER.get(s, 9))
cf1, cf2 = st.columns(2)
with cf1:
    slot_pick = st.selectbox("Time slot", ["All slate"] + slots_present, key="qb_slot")
slot_meta = meta if slot_pick == "All slate" else [m for m in meta if m["_slot"] == slot_pick]
game_date_by_label = {m["label"]: m.get("game_date") for m in slot_meta}
games_present = sorted(game_date_by_label, key=lambda g: game_date_by_label[g] or "~")
with cf2:
    game_pick = st.selectbox("Game", ["All games in this slot"] + games_present, key="qb_game")
# Filter projection tables by the selected game label
_game_filter = None if game_pick == "All games in this slot" else game_pick
if _game_filter:
    matchup_proj = [r for r in matchup_proj if r.get("Game") == _game_filter]
    efficiency  = [r for r in efficiency  if r.get("Game") == _game_filter]

st.caption(f"{len(meta)} game(s) shown · {n_qbs} QB(s) total · showing {len(matchup_proj)} QB(s) for the current filter")

# === Matchup-aware projections =============================================
C.section_header("⚡", "The model's Pass Yards call, with the matchup behind it")
st.caption("Both Proj columns already account for how much yardage that specific opponent's "
          "defense has allowed this season relative to league average — the same odds-ratio "
          "matchup adjustment Pitching Lab's own Proj K uses, applied here to two yardage stats. "
          "Rush Yards is shown here even though QBs don't get a shared Rush Yards market on Edge "
          "Board/Best Bets — that exclusion was about not mixing a scrambling QB's carries with "
          "a workhorse RB's volume under one shared betting line; there's no such conflict here.")
if matchup_proj:
    pdf = pd.DataFrame(MV.attach(matchup_proj, MV.cached_reads("NFL", date_str), market="Pass Yards",
                                 own_key="Proj Pass Yds"))
    st.caption(MV.EXPLAIN + "  \n**Form × matchup** columns are this page's own numbers (recent average × how much the opponent allows) — the explanation, not the call.")
    _a, _n = MV.agreement(pdf.to_dict("records"))
    if _n:
        st.caption(f"Form × matchup points the model's way on {_a} of {_n} posted Pass Yards lines.")
    sort_mode = st.radio("Sort", ["Model chance", "Projected Pass Yds", "Projected Rush Yds", "Matchup Factor"],
                         horizontal=True, key="qb_proj_sort")
    if sort_mode == "Model chance":
        pdf = pdf.sort_values("Chance", ascending=False, kind="stable", na_position="last")
    elif sort_mode == "Projected Pass Yds":
        pdf = pdf.sort_values("Proj Pass Yds", ascending=False, kind="stable")
    elif sort_mode == "Projected Rush Yds":
        pdf = pdf.sort_values("Proj Rush Yds", ascending=False, kind="stable")
    elif sort_mode == "Matchup Factor":
        pdf = pdf.sort_values("Matchup Factor", ascending=False, kind="stable")
    proj_cols = ["Player", "Team", "Opp", "Game", "Line", "Model proj", "Model call", "Chance", "Use",
                "Proj Pass Yds", "Agrees", "Recent Avg", "Opp Pass Yds Allowed (season)",
                "Matchup Factor", "Recent Rush Yds",
                "Opp Rush Yds Allowed (season)", "Rush Matchup Factor", "Proj Rush Yds"]
    _CL.auto_table(sport=_active.key, data=
        pdf[proj_cols].rename(columns={"Recent Avg": "Recent Pass Yds", "Proj Pass Yds": "Form × matchup pass yds",
                                       "Proj Rush Yds": "Form × matchup rush yds"})
        .style.format({"Line": "{:g}", "Model proj": "{:.1f}", "Chance": "{:.0%}",
                       "Form × matchup pass yds": "{:.1f}", "Form × matchup rush yds": "{:.1f}", "Recent Pass Yds": "{:.1f}", "Opp Pass Yds Allowed (season)": "{:.1f}",
                       "Matchup Factor": "{:.2f}×",
                       "Recent Rush Yds": "{:.1f}", "Opp Rush Yds Allowed (season)": "{:.1f}",
                       "Rush Matchup Factor": "{:.2f}×"}, na_rep="—")
        .theme_gradient(cmap="RdYlGn", subset=["Chance", "Matchup Factor", "Rush Matchup Factor"]),
        width="stretch", hide_index=True, height=420)
    st.caption("**Matchup Factor** / **Rush Matchup Factor** > 1.0× means this opponent has "
              "allowed MORE of that stat than league average this season (a softer defense, "
              "good for the QB); < 1.0× means tougher than average. 1.00× (neutral) shows when "
              "there isn't enough opponent/league data yet to adjust, not a claim the matchup "
              "is genuinely average.")
else:
    st.write("No projectable QBs (need at least one recent game on file).")

# === TD:INT regression + rushing TDs ========================================
st.divider()
C.section_header("📉", "Touchdowns: passing vs. rushing, and TD:INT regression")
st.caption("Passing TD:INT regression compares each QB's recent differential against their OWN "
          "season-long rate, not league average — a QB trending well above or below their own "
          "established norm is flagged, since the season sample is the more reliable baseline to "
          "expect a reversion toward. Rushing TD Rate is shown alongside as its own raw signal, "
          "not blended into the passing-specific delta — there's no rushing equivalent of an "
          "interception to regress it against the same way.")
if efficiency:
    edf = pd.DataFrame(efficiency)
    trending_up = edf[edf["TD-INT Delta (recent vs season)"] >= 0.5]
    trending_down = edf[edf["TD-INT Delta (recent vs season)"] <= -0.5]
    m1, m2, m3 = st.columns(3)
    m1.metric("QBs with a season sample", len(edf[edf["Season Passing TD Rate"].notna()]))
    m2.metric("Trending above season norm", len(trending_up))
    m3.metric("Trending below season norm", len(trending_down))

    eff_cols = ["Player", "Team", "Opp", "Recent Passing TD Rate", "Recent INT Rate",
               "Season Passing TD Rate", "Season INT Rate", "TD-INT Delta (recent vs season)",
               "Recent Rushing TD Rate", "Season Rushing TD Rate", "Tag"]
    styled = (
        edf[eff_cols]
        .style.format({"Recent Passing TD Rate": "{:.2f}", "Recent INT Rate": "{:.2f}",
                       "Season Passing TD Rate": "{:.2f}", "Season INT Rate": "{:.2f}",
                       "TD-INT Delta (recent vs season)": "{:+.2f}",
                       "Recent Rushing TD Rate": "{:.2f}", "Season Rushing TD Rate": "{:.2f}"}, na_rep="—")
        .theme_gradient(cmap="RdYlGn", subset=["TD-INT Delta (recent vs season)"])
    )
    _CL.auto_table(sport=_active.key, data=styled, width="stretch", hide_index=True, height=420)
else:
    st.write("No QBs with enough data for a regression comparison yet.")

# === Discussion hooks ========================================================
st.divider()
C.section_header("🤳", "Discussion hooks (auto-generated)")
st.caption("Talking points where recent form has meaningfully diverged from a QB's own season norm.")
if efficiency:
    edf_sorted = pd.DataFrame(efficiency)
    movers = edf_sorted[edf_sorted["TD-INT Delta (recent vs season)"].abs() >= 0.5].copy()
    movers["_abs_delta"] = movers["TD-INT Delta (recent vs season)"].abs()
    movers = movers.sort_values("_abs_delta", ascending=False)
    if movers.empty:
        st.write("No QBs trending meaningfully away from their season norm on this slate.")
    for _, r in movers.head(5).iterrows():
        direction = "above" if r["TD-INT Delta (recent vs season)"] > 0 else "below"
        st.code(
            f"{r['Player']} ({r['Team']}) is running a {r['Recent Passing TD Rate']:.1f} TD / "
            f"{r['Recent INT Rate']:.1f} INT per-game rate recently, {direction} his "
            f"{r['Season Passing TD Rate']:.1f} TD / {r['Season INT Rate']:.1f} INT season norm — "
            f"worth watching whether that holds up or reverts. #NFL",
            language=None,
        )
else:
    st.write("No data available for discussion hooks yet.")

st.caption("Trends, not guarantees. Both Matchup Factors use SEASON-long opponent data, "
          "deliberately not a recent-games version (a league-wide 'recent' baseline is genuinely "
          "ambiguous — see get_league_average_pass_yards_allowed's own docstring for why). TD:INT "
          "regression compares recency, not luck-vs-skill the way ERA-vs-FIP does — a real but "
          "different axis of the same underlying idea. Rushing TD Rate is a raw signal, not "
          "folded into the passing-specific delta above.")
