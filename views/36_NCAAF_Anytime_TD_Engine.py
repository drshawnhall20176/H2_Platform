"""
NCAAF Anytime TD Engine — who's most likely to find the end zone this week.

Adapted directly from NFL's own Anytime TD Engine (page 13). Same Bernoulli shrinkage method,
same honest model-only posture (no live odds wired in for v1). Genuine NCAAF difference: TD
column names are rushing_TD / receiving_TD / passing_TD, confirmed from the real 2025 refresh
log (they appeared explicitly in the printed stat-column list), unlike NFL's own rushing_tds /
receiving_tds / passing_tds (nflreadpy convention). See ncaaf_projections.
build_ncaaf_anytime_td_board's own docstring for the full method reasoning.

EARLY-SEASON NOTE: this page requires per-game log data to compute historical TD rates. The
2025 baseline toggle below provides real data from last season. Without it, every player shows
zero games in their log and the board stays empty -- the honest result, not a workaround.
"""

import streamlit as st

import card_links as _CL   # Dec 1 (owner): tap a player or game row to open its card
import components as C
import styling   # installs theme-proof .theme_gradient
import pandas as pd
from datetime import datetime
import pytz
import model_view as MV

import sports
import ncaaf_engine as E
import ncaaf_shared_cache as NSC
import ncaaf_projections as P
from streamlit_page_cache import compute_once, invalidate_page

_active = sports.active()
eastern = pytz.timezone("US/Eastern")
game_dt, slot_of, SLOT_ORDER = sports.game_dt, sports.slot_of, sports.SLOT_ORDER

C.base_css()
C.page_header("🎯", "NCAAF Anytime TD Engine",
             "Who's most likely to score — a ranked probability board for this week's "
             "touchdown-eligible players, adapted from NFL's own Anytime TD Engine using "
             "confirmed NCAAF column names.")

if not sports.require_sport(["NCAAF"], "NCAAF Anytime TD Engine"):
    st.stop()


@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def load_slate(date_str: str, stats_date_str: str):
    rows, meta = NSC.load_ncaaf_slate_cached(date_str)
    for r in rows:
        r["_slot"] = slot_of(game_dt(r.get("_game_date")))
    season_logs = {r["_pid"]: E.get_player_season_games(r["_pid"], stats_date_str)
                  for r in rows if r.get("_pid")}
    proj_rows = [dict(r, _recent_games=season_logs.get(r["_pid"]) or [])
                if stats_date_str != date_str else r for r in rows]
    return proj_rows, len(meta)


c1, c2 = st.columns([2, 1])
with c1:
    target_date = st.date_input("Slate date", datetime.now(eastern))
with c2:
    if st.button("🔄 Refresh"):
        invalidate_page("ncaaf_td")
        st.cache_data.clear()
        st.rerun()
date_str = target_date.strftime("%Y-%m-%d")

show_2025_baseline = st.checkbox(
    "📊 Show 2025 season baseline instead (limited 2026 data so far)",
    value=True,
    help="Uses last season's real game logs to compute TD rates. Without this, the board will "
        "be empty before 2026 Week 1 games are completed.")
stats_date_str = "2026-02-01" if show_2025_baseline else date_str

if show_2025_baseline:
    st.info("📊 **Showing 2025 season data as a baseline.** Today's matchups are current — "
           "TD probability rates are built from last season's real game logs.", icon="📊")

with st.spinner("Loading..."):
    all_rows, n_games = compute_once("ncaaf_td", load_slate, date_str, stats_date_str)

if not all_rows:
    st.info("No players on the slate for this date — try a different date.", icon="🕐")
    st.stop()
all_rows = C.scope_rows("NCAAF", "NCAAF", all_rows, date_str, key="td_scope")

slots_present = sorted({r["_slot"] for r in all_rows}, key=lambda s: SLOT_ORDER.get(s, 9))
c_slot, c_game = st.columns(2)
with c_slot:
    slot_pick = st.selectbox("Time slot", ["All slate"] + slots_present, key="td_slot")
slot_rows = all_rows if slot_pick == "All slate" else [r for r in all_rows if r["_slot"] == slot_pick]

game_date_by_label = {r["GameLabel"]: r.get("_game_date") for r in slot_rows}
games_present = sorted(game_date_by_label, key=lambda g: game_date_by_label[g] or "~")
with c_game:
    game_pick = st.selectbox("Game", ["All games in this slot"] + games_present, key="td_game")
final_rows = slot_rows if game_pick == "All games in this slot" else [r for r in slot_rows if r["GameLabel"] == game_pick]

with st.spinner("Building TD probability board..."):
    board = P.build_ncaaf_anytime_td_board(final_rows)

if not board:
    st.info(
        "No players on the board yet — the TD Engine needs real per-game logs to compute "
        "scoring rates. Try checking the 2025 baseline toggle above.",
        icon="🕐")
    st.stop()

# --- position filter ---------------------------------------------------------
positions_present = sorted({r["Position"] for r in board if r.get("Position")})
pos_filter = st.multiselect("Position", positions_present, default=positions_present,
                            key="td_pos_filter")
filtered = [r for r in board if r.get("Position") in pos_filter]
if not filtered:
    st.info("No results match the current filters.")
    st.stop()

st.markdown(f"**{len(filtered)} players · {len({r['GameLabel'] for r in all_rows})} game(s) shown**")

filtered = MV.attach_td(filtered, MV.cached_reads("NCAAF", date_str), own_key="ModelProb")
filtered.sort(key=lambda b: (b["Model TD %"] is None, -(b["Model TD %"] or 0), -(b["ModelProb"] or 0)))
# Nov 22 (owner: "TD engine does not have times"): each player's kickoff, New York time
_kick = {(r.get("Player"), r.get("Team")): r.get("_game_date") for r in all_rows}
for b in filtered:
    b["Time"] = sports.et_clock(_kick.get((b.get("Player"), b.get("Team"))))
df = pd.DataFrame(filtered)[["Time", "Player", "Team", "Position", "Opp", "Game", "Model TD %", "Book TD %", "Model call",
                              "Use", "ModelProb", "Agrees", "TDGames", "GamesPlayed", "Why"]]
df = df.rename(columns={"ModelProb": "Recent scoring rate"})
st.caption(MV.EXPLAIN)

_CL.auto_table(sport=_active.key, data=
    df.style.format({"TDGames": "{:.0f}", "GamesPlayed": "{:.0f}", "Model TD %": "{:.0%}", "Book TD %": "{:.0%}",
                     "Recent scoring rate": "{:.1%}"}, na_rep="—"),
    hide_index=True, width="stretch", height=500)

st.caption(
    "**Model TD %** is the model's chance he scores where books post a line (NCAAF TD lines are often "
    "missing — then it shows —). **Recent scoring rate** = Bayesian-shrunk Bernoulli rate: player's own historical TD-game rate "
    "(TD games ÷ total games on file) shrunk toward a prior of ~15% — the same empirical-Bayes "
    "approach NFL's own Anytime TD Engine uses. Ranking is by raw model probability, not "
    "Conviction ratio — a workhorse RB at 35% and a WR at 15% can both be genuine value "
    "depending on their role; dividing both by a shared 0.5 baseline wouldn't be meaningful "
    "the same way. Model-only, no live odds — see NFL's own Anytime TD Engine's own docstring "
    "for why live pricing hasn't been wired in yet (unverified offer shape).")
