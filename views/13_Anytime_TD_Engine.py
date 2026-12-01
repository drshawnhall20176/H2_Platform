"""
NFL Anytime TD Engine — who's most likely to find the end zone this week.

THE NFL ANALOG TO MLB'S DINGER ENGINE, NOT A PORT OF THE FOUR CORE MARKETS: those four (Pass
Yards, Rush Yards, Receptions, Receiving Yards) are continuous stats priced with an Over/Under
line. Scoring a touchdown is a single, high-variance, boom/bust BINARY outcome — the honest
football counterpart to "will this player hit a home run," not another yardage market. See
nfl_projections.build_anytime_td_board's own docstring for the full modeling reasoning (a direct
empirical-Bayes shrinkage of each player's own scoring rate, not a bootstrap-over-yards approach).

V1, MODEL-ONLY, NO LIVE ODDS — a deliberate scoping choice, not an oversight: the four Core
markets' live-odds integration was built and verified against a real, confirmed Over/Under offer
shape (see odds_api.py). Anytime TD is typically a single-sided Yes/No market at sportsbooks, a
different offer shape that hasn't been verified here yet. Rather than guess at that shape and risk
a silent parsing bug, this ships the same way every sport's FIRST board did — the model's own
ranked probabilities, clearly labeled as model-only, with live pricing a real follow-on once that
shape is confirmed the same rigorous way the Core markets' was.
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
C.page_header("🎯", "Anytime TD Engine",
             "Who's most likely to score — a ranked probability board for a single binary outcome, "
             "the honest NFL counterpart to Dinger Engine's home-run board. Model-only for now — "
             "see the note below for why live odds aren't wired in yet.")

if not sports.require_sport(["NFL"], "Anytime TD Engine"):
    st.stop()

st.info("**Model-only board, not yet priced against live odds.** Anytime TD is typically offered "
       "as a single-sided Yes/No market at sportsbooks — a different shape than the four Core "
       "markets' Over/Under, and one this platform hasn't verified against a real response yet. "
       "Rather than guess at that shape, this shows the model's own ranked probabilities only, "
       "the same way every sport's first board here started before live pricing was added. "
       "(Anytime TD, First TD Scorer and Last TD Scorer are also priced against live books on "
       "**Best Bets** and **Slip Lab** — see those for edges.)",
       icon="ℹ️")


@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def load_slate(date_str: str, stats_date_str: str):
    rows, meta = NSC.load_nfl_slate_cached(date_str, stats_date_str=stats_date_str)
    for r in rows:
        r["_slot"] = slot_of(game_dt(r.get("_game_date")))
    return rows, meta


c1, c2 = st.columns([2, 1])
with c1:
    target_date = st.date_input("Slate date", datetime.now(eastern))
with c2:
    if st.button("🔄 Refresh"):
        invalidate_page("nfl_td")
        st.cache_data.clear()
        st.rerun()
date_str = target_date.strftime("%Y-%m-%d")

show_2025_baseline = st.checkbox("📊 Use 2025 season baseline (limited 2026 data so far)", value=True,
    help="Uses last season's real player data. Uncheck once 2026 Week 1 games are in the books.")
stats_date_str = "2025-12-01" if show_2025_baseline else date_str
if show_2025_baseline:
    st.info("📊 **Using 2025 season data.** Today's real matchups are current — player stats use last season's game logs.", icon="📊")


with st.spinner("Loading..."):
    all_rows, meta = compute_once("nfl_td", load_slate, date_str, stats_date_str)

if not all_rows:
    st.info("No players on the slate for this date — try a different date.", icon="🕐")
    st.stop()
all_rows = C.scope_rows("NFL", "NFL", all_rows, date_str, key="td_scope")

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

with st.spinner("Building this week's Anytime TD board..."):
    board = P.build_anytime_td_board(final_rows, seed=None)

if not board:
    st.info("No projectable players for the current filters — try a different slot or game.", icon="🕐")
    st.stop()

st.caption(f"{len({r['GameLabel'] for r in all_rows})} game(s) shown · {len(board)} player(s) with a recent-game log to project from")

# --- position filter ---------------------------------------------------------
positions_present = sorted({b["Position"] for b in board})
pos_pick = st.multiselect("Position", positions_present, default=positions_present)
filtered = [b for b in board if b["Position"] in pos_pick] if pos_pick else board
# The model leads: its scoring chance (where a line is posted) ranks the board; this page's own recent
# scoring rate is kept as the explanation.
filtered = MV.attach_td(filtered, MV.cached_reads("NFL", date_str), own_key="ModelProb")
filtered.sort(key=lambda b: (b["Model TD %"] is None, -(b["Model TD %"] or 0), -(b["ModelProb"] or 0)))

if not filtered:
    st.info("No players match the current position filter.")
    st.stop()

# Nov 22 (owner: "TD engine does not have times"): each player's kickoff, New York time, earliest first
_kick = {(r.get("Player"), r.get("Team")): r.get("_game_date") for r in all_rows}
for b in filtered:
    _gd = _kick.get((b.get("Player"), b.get("Team")))
    b["Time"] = sports.et_clock(_gd)
    b["_tsort"] = str(sports.game_dt(_gd) or "~")

# --- leaderboard ---------------------------------------------------------
C.section_header("🏆", "Leaderboard")
top_n = st.slider("Show top N", 5, min(50, len(filtered)), min(25, len(filtered)))
top = filtered[:top_n]

ldf = pd.DataFrame(top)[["Time", "Player", "Position", "Team", "Opp", "Model TD %", "Book TD %", "Model call", "Use",
                         "ModelProb", "Agrees", "Fair", "TDGames", "GamesPlayed"]]
ldf = ldf.rename(columns={"ModelProb": "Recent scoring rate", "Fair": "Fair odds (rate)", "TDGames": "TD Games",
                          "GamesPlayed": "Games on File"})
_CL.auto_table(sport=_active.key, data=
    ldf.style.format({"Model TD %": "{:.0%}", "Book TD %": "{:.0%}", "Recent scoring rate": "{:.0%}"}, na_rep="—")
    .theme_gradient(cmap="RdYlGn", subset=["Model TD %"]),
    hide_index=True, width="stretch",
)
st.caption(MV.EXPLAIN)
_a, _n = MV.agreement(top)
if _n:
    st.caption(f"The recent scoring rate points the model's way on {_a} of {_n} posted TD lines.")
st.caption("**Model TD %** is the model's chance he scores; **Book TD %** is the books' no-vig chance. "
          "**Recent scoring rate** is an empirical-Bayes-shrunk rate (each player's own recent TD-scored-or-"
          "not rate, pulled toward a neutral baseline by how many real games back it — a 2-game "
          "sample gets pulled hard, a 5-game sample barely moves), not a bootstrap over a yardage "
          "line. **Fair Odds** is the break-even American price at that probability, before any "
          "sportsbook's own vig — a real number to compare a live line against once you have one, "
          "not a recommendation to bet at it.")

# --- by position breakdown ---------------------------------------------------
C.section_header("📋", "By position")
tabs = st.tabs([f"{p}" for p in positions_present])
for tab, pos in zip(tabs, positions_present):
    with tab:
        pos_rows = [b for b in filtered if b["Position"] == pos][:15]
        if not pos_rows:
            st.caption("No players at this position on the current slate.")
            continue
        pdf = pd.DataFrame(pos_rows)[["Time", "Player", "Team", "Opp", "Model TD %", "Model call", "Use", "ModelProb", "Why"]]
        pdf = pdf.rename(columns={"ModelProb": "Recent scoring rate"})
        _CL.auto_table(sport=_active.key, data=
            pdf.style.format({"Model TD %": "{:.0%}", "Recent scoring rate": "{:.0%}"}, na_rep="—")
            .theme_gradient(cmap="RdYlGn", subset=["Model TD %"]),
            hide_index=True, width="stretch",
        )

st.caption("v1 signal — no opponent adjustment (a defense that's allowed more TDs lately isn't "
          "yet folded into this board, the same 'raw signals, not one blended number' philosophy "
          "Matchup Lab follows), no goal-line-role or red-zone-target-share detail beyond what a "
          "recent TD-scored-or-not rate already captures implicitly. A player new to a role (a "
          "recent trade, an injury opening up touches) will look weaker here than their CURRENT "
          "role deserves until enough games accumulate to reflect it — same honest limitation "
          "every recency-window model on this platform carries.")
