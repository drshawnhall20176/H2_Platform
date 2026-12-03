"""
Matchup Lab — WNBA/NBA player-vs-opponent deep-dive.

The honest basketball counterpart to MLB's Matchup Lab: MLB's version is pitch-type granular
(Statcast tracks every pitch), which has no free WNBA/NBA equivalent. This is built on three real,
computable signals instead — recent form (what the model already prices off), head-to-head
history vs this exact opponent this season, and the opponent's recent-vs-season defensive trend
(built on the same box-score infrastructure Hot Hand Engine uses, extended with a season-wide
scan for the head-to-head piece).
"""

import os

import streamlit as st

import card_links as _CL   # Dec 1 (owner): tap a player or game row to open its card
import components as C
import styling  # installs theme-proof .theme_gradient (readable in light + dark)
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
import pytz
import model_view as MV

import sports
import basketball_markets as BM
import odds_api as O
import form_policy as FPol
import props_engine as PE
from streamlit_page_cache import compute_once, invalidate_page

_active = sports.active()
game_dt, slot_of, SLOT_ORDER = sports.game_dt, sports.slot_of, sports.SLOT_ORDER   # shared with Best Bets

C.base_css()
C.page_header("🔬", "Matchup Lab",
             f"One player, one opponent, three real signals: recent form, head-to-head history "
             f"this season, and whether the opponent's defense has been trending looser or "
             f"tighter lately — the honest {_active.key} counterpart to Dinger Engine's pitch-type "
             f"Matchup Lab (no free {_active.key} equivalent to Statcast exists, so this leans on "
             f"box-score signals instead, the same foundation Hot Hand Engine is built on).")

if not sports.require_sport(["WNBA", "NBA", "NCAAMB"], "Matchup Lab"):
    st.stop()

E, P = _active.engine, _active.projections
eastern = pytz.timezone("US/Eastern")


def get_api_key():
    try:
        return st.secrets["ODDS_API_KEY"]
    except Exception:
        return os.environ.get("ODDS_API_KEY")


@st.cache_data(ttl=300, show_spinner=False, max_entries=16)
def load_slate(sport_key: str, date_str: str):
    # sport_key is unused inside the function body (E/P are already correctly re-resolved to the
    # active sport on every script rerun) — it exists SOLELY to make st.cache_data's cache key
    # differentiate by sport. Without it, switching the sidebar sport dropdown while keeping the
    # same date_str returned the PREVIOUS sport's cached rows (a real bug found live: selecting
    # NBA showed a WNBA player, "Aliyah Boston (Indiana Fever)," because load_slate("2026-07-15")
    # was treated as an identical call to the earlier WNBA one). Every other sport-dispatching
    # page (Edge Board's load_index/load_edges, Best Bets/Retrospective/Media Room/Podcast
    # Studio's *_generic loaders) already follows this same sport_key-as-first-arg convention —
    # this page and Hot Hand Engine were the two built when WNBA was the only basketball sport,
    # so the convention was never needed until NBA started sharing them.
    rows, meta = E.build_slate(date_str)
    team_abbrs = E.team_abbrs_from_meta(meta)   # zero extra cost — meta already has this
    return rows, len(meta), team_abbrs


@st.cache_data(ttl=300, show_spinner=False)
def load_injuries(sport_key: str, team_abbr, opp_abbr):
    # sport_key: same cache-differentiation reason as load_slate above.
    return E.get_team_injuries(team_abbr), E.get_team_injuries(opp_abbr)


@st.cache_data(ttl=300, show_spinner=False)
def load_matchup(sport_key: str, date_str: str, player_id: int, team_id: int, opp_id: int):
    # sport_key: same cache-differentiation reason as load_slate above.
    h2h_log = E.get_player_history_vs_opponent(player_id, team_id, opp_id, date_str)
    season_log = E.get_player_season_games(player_id, team_id, date_str)              # full season, any opponent
    # THE real redesign, added directly on request: all three real windows fetched here, not
    # just "recent" (n=10) -- get_team_recent_allowed_stats' own docstring confirms this is
    # built entirely from box scores already fetched for build_slate, zero new network cost per
    # window, so fetching all three up front (rather than gating behind a real-cost checkbox,
    # the pattern Dinger Engine's own L5 Hit Rate needed for a genuinely NEW per-player fetch)
    # lets a person freely switch between them with no real cost tradeoff to explain.
    opp_l5 = E.get_team_recent_allowed_stats(opp_id, date_str, n=5)
    opp_l6 = E.get_team_recent_allowed_stats(opp_id, date_str, n=6)
    opp_l10 = E.get_team_recent_allowed_stats(opp_id, date_str)                        # n=10, the real default
    opp_season = E.get_team_recent_allowed_stats(opp_id, date_str, n=82, days_back=200)  # season-wide
    team_rest = E.get_team_rest_info(team_id, date_str)
    opp_rest = E.get_team_rest_info(opp_id, date_str)
    return h2h_log, season_log, opp_l5, opp_l6, opp_l10, opp_season, team_rest, opp_rest


@st.cache_data(ttl=900, show_spinner=False)
def load_position_factor(sport_key: str, date_str: str, player_id: int, opp_id: int, team_id=None):
    """NBA: this player's position-level matchup by stat -- the SAME number Position Matchups' Player props and
    Hot Hand Engine use (shrunk for small samples, blended with last season). {stat: factor}; {} elsewhere."""
    if sport_key != "NBA":
        return {}
    try:
        import player_props as PPR
        import position_data as PD
        sample = PD.nba_league_props_sample(date_str)
        charts = PD.depth_chart_players("NBA", [team_id, opp_id] if team_id is not None else [opp_id])
        f = PPR.position_factors({(player_id, opp_id)}, sample["cur"], sample["prior"], "NBA", charts=charts)
        return {stat: v for (pid, stat), v in f.items() if pid == player_id}
    except Exception:                                              # noqa: BLE001
        return {}


@st.cache_data(ttl=300, show_spinner=False)
def load_offers(sport_key: str, date_str: str, markets_tuple: tuple, _api_key: str):
    # One fetch covers the WHOLE slate (every game, every player) — cached by (date, markets, key)
    # so switching between players on this page never re-fetches; only a genuinely new date/key
    # combination costs quota. Same button-gated, cached pattern as Edge Board's live-odds fetch.
    sport = sports.get(sport_key)
    offers, info = O.fetch_slate_props(date_str, _api_key, list(markets_tuple),
                                       sport=sport.odds_sport_key)
    return offers, info


# --- controls ----------------------------------------------------------------
c1, c2 = st.columns([2, 1])
with c1:
    target_date = st.date_input("Slate date", datetime.now(eastern))
with c2:
    if st.button("🔄 Refresh"):
        invalidate_page("bball_ml")
        st.cache_data.clear()
        st.rerun()
date_str = target_date.strftime("%Y-%m-%d")

with st.spinner("Loading tonight's slate..."):
    rows, n_games, team_abbrs = load_slate(_active.key, date_str)

if not rows:
    st.info(f"No projectable players for this date. Pick a date with scheduled {_active.label} games.")
    st.stop()

rows_sorted = sorted(rows, key=lambda r: (r["GameLabel"], r["Player"]))

# Time slot + Game filters — narrow the player picker before it, not after. WNBA's small nightly
# slate never needed this (a handful of games, easy to scroll), but a full NBA slate — and
# especially NCAAMB's much bigger one, still to come — can have several games packed into the
# SAME time slot, so slot alone isn't always enough to get to a specific game quickly. Slot uses
# the game_dt/slot_of convention Best Bets already established (shared via sports.py). Game
# reuses Edge Board's own convention exactly: sorted by real tip-off time, labeled with the ET
# clock via format_et (already available on P — every basketball projections module imports it
# from the same sport-agnostic projections.py MLB's pages use), not just the raw game label.
for r in rows_sorted:
    r["_slot"] = slot_of(game_dt(r.get("_game_date")))
slots_present = sorted({r["_slot"] for r in rows_sorted}, key=lambda s: SLOT_ORDER.get(s, 9))

c_slot, c_game = st.columns(2)
with c_slot:
    slot_pick = st.selectbox("Time slot", ["All slate"] + slots_present)
slot_rows = rows_sorted if slot_pick == "All slate" else [r for r in rows_sorted if r["_slot"] == slot_pick]

if not slot_rows:
    st.info(f"No players in the {slot_pick} slot — try a different time slot or \"All slate\".")
    st.stop()

game_date_by_label = {}
for r in slot_rows:
    game_date_by_label.setdefault(r["GameLabel"], r.get("_game_date"))
games_present = sorted(game_date_by_label, key=lambda g: game_date_by_label[g] or "~")
game_labels = {g: (f"{P.format_et(game_date_by_label[g])} — {g}" if P.format_et(game_date_by_label[g]) else g)
              for g in games_present}

with c_game:
    game_pick = st.selectbox("Game", ["All games in this slot"] + games_present,
                             format_func=lambda g: game_labels.get(g, g))
final_rows = slot_rows if game_pick == "All games in this slot" else [r for r in slot_rows if r["GameLabel"] == game_pick]

if not final_rows:
    st.info("No players match the current filters — try a different time slot or game.")
    st.stop()

options = {f"{r['Player']} ({r['Team']}) — {r['GameLabel']}": r for r in final_rows}
choice = st.selectbox("Player", list(options.keys()))
row = options[choice]

pid, team_id, opp_id = row["_pid"], row["_team_id"], row["_opp_id"]
if team_id is None or opp_id is None:
    st.error("This player's team/opponent couldn't be resolved — try refreshing the slate.")
    st.stop()

with st.spinner(f"Pulling {row['Opp']}'s matchup history and defensive trend..."):
    h2h_log, season_log, opp_l5, opp_l6, opp_l10, opp_season, team_rest, opp_rest = load_matchup(
        _active.key, date_str, pid, team_id, opp_id)
    pos_factor = load_position_factor(_active.key, date_str, pid, opp_id, team_id)

# THE real redesign, added directly on request: ONE real window selector drives BOTH sides of
# the matchup read together (the player's own rate AND the opponent's own allowed rate,
# recomputed for the SAME window) -- not the earlier, less complete version, which only ever
# added the player's own L5/L10 as extra columns next to a fixed "last 10" opponent number.
# Default "Season" preserves the exact prior baseline behavior for anyone who never touches this.
_WINDOW_OPTIONS = {"Season": (None, opp_season), "Last 10 Games": (10, opp_l10), "Last 6 Games": (6, opp_l6),
                   "Last 5 Games": (5, opp_l5)}
window_label = st.radio("Window", list(_WINDOW_OPTIONS.keys()), horizontal=True,
                        key="matchup_lab_window")
window_n, opp_allowed_for_window = _WINDOW_OPTIONS[window_label]

profile = P.build_matchup_profile(row, h2h_log, opp_allowed_for_window or {}, opp_season,
                                  season_log=season_log, window_n=window_n)
# Minutes Played -- playing-time context alongside the four real markets, added directly on
# request. Appended here (not folded into build_matchup_profile itself) since it isn't one of
# the four real markets that function's own suppression/defense-trend logic is built around --
# see build_minutes_row's own docstring for why those fields don't apply to it.
profile.append(P.build_minutes_row(row, h2h_log, season_log=season_log))

st.markdown(f"### {row['Player']} vs {row['Opp']}")
st.caption(f"{row['GameLabel']}  ·  averaging {row['AvgMin']:.0f} min/game over their last "
           f"{len(row.get('_game_log') or [])} games")
_mv_reads = MV.cached_reads(_active.key, date_str)
MV.show_player_calls(st, _mv_reads, row["Player"])


def _rest_line(label: str, rest: dict) -> str:
    txt = FPol.rest_text(rest.get("rest_days"))         # the one wording every page uses
    if txt == "back-to-back":
        return f"⚠️ {label}: back-to-back (played yesterday)"
    return f"{label}: {txt}"


rc1, rc2 = st.columns(2)
with rc1:
    st.caption(_rest_line(row["Team"], team_rest))
with rc2:
    st.caption(_rest_line(row["Opp"], opp_rest))

team_abbr, opp_abbr = team_abbrs.get(team_id), team_abbrs.get(opp_id)
team_injuries, opp_injuries = load_injuries(_active.key, team_abbr, opp_abbr)
if team_injuries or opp_injuries:
    with st.expander("🏥 Injury report — both teams"):
        for label, injuries in ((row["Team"], team_injuries), (row["Opp"], opp_injuries)):
            if not injuries:
                continue
            st.markdown(f"**{label}**")
            idf = pd.DataFrame(injuries)[["player", "position", "status", "return_date", "comment"]]
            idf = idf.rename(columns={"player": "Player", "position": "Pos", "status": "Status",
                                      "return_date": "Est. Return", "comment": "Comment"})
            _CL.auto_table(sport=_active.key, data=idf, hide_index=True, width="stretch")
        st.caption("Sourced from ESPN/Rotowire — informational only, not folded into any signal "
                   "on this page. \"Day-To-Day\"/\"Questionable\" isn't a hard out.")

st.info(
    f"**How {row['Player']} does against {row['Opp']} specifically, vs. how the player has played "
    "overall:** the table below compares the head-to-head average against this exact opponent "
    "to the SEASON average (not just recent form) — that isolates what THIS TEAM does to the player "
    "from simply running hot or cold lately. A wide swing between the H2H games (⚠️ flagged) is a real but "
    "less trustworthy signal than a small, consistent one. 🎯 A flagged market is one where performance in "
    "THAT stat is distinctly lower against this team than the player's other stats are — the closest honest "
    "read on \"how do they defend this player\" that box-score data supports.", icon="🎯")

# --- trend charts: is the player trending toward or away from the number? ----------
st.markdown(f"**{row['Player']} — recent-form trend vs. the line**")

api_key = get_api_key()
if not api_key:
    st.caption("🔑 No `ODDS_API_KEY` found — charts below show the model's own default line "
               "instead of tonight's actual sportsbook number. Add the key to `.streamlit/"
               "secrets.toml` or the `ODDS_API_KEY` environment variable, then reload, to see "
               "the real line.")
elif st.button("📡 Fetch live lines", help="One fetch covers every player/market on tonight's "
               "slate — switching players afterward reuses it at no extra API cost."):
    st.session_state["matchup_lab_fetch_odds"] = True

offers, offers_info = [], {}
if api_key and st.session_state.get("matchup_lab_fetch_odds"):
    try:
        with st.spinner("Fetching live lines..."):
            offers, offers_info = load_offers(_active.key, date_str, tuple(_active.markets), api_key)
    except O.OddsAPIError as e:
        st.error(f"Odds API error: {e}")

if offers_info:
    st.caption(f"Quota remaining: {offers_info.get('remaining', '—')} · "
               f"games priced: {offers_info.get('events_fetched', '—')}/{offers_info.get('events_total', '—')}")

live_lines = O.market_lines_for_player(offers, row["Player"], projections_module=P) if offers else {}

log = row.get("_game_log") or []
trend_log = P.build_trend_series(log)   # oldest -> newest, for left-to-right reading
# Two charts per row, for as many markets as the sport has (the four core stats, then — build 246 — combos, steals, blocks,
# blocks+steals, turnovers and threes attempted). A stat the player's game lines don't carry is skipped, not drawn as zeros.
_chart_slots = []
for _i in range(0, len(P.market_list()), 2):
    _chart_slots.extend(st.columns(2))
for (mkey, col, disp), slot in zip(P.market_list(), _chart_slots):
    stat_key = P.stat_key_for(col)
    with slot:
        if not trend_log:
            st.caption(f"{disp}: no recent games on file yet.")
            continue
        if not BM.values_for(trend_log, stat_key):
            st.caption(f"{disp}: not in this player's recent game lines yet.")
            continue
        _mvr = MV.call(_mv_reads.get((MV.norm_name(row["Player"]), MV.market_of(disp))))
        line_val = live_lines.get(mkey)
        if line_val is None and _mvr["Line"] is not None:
            line_val = _mvr["Line"]          # the board's line (the one the model read)
        is_live = line_val is not None
        if line_val is None:
            # No book line loaded: the player's own form, rounded to a half point -- not one generic number
            # (22.5 points for everybody) that has nothing to do with this player.
            _f = FPol.form_avg(log, lambda g, k=stat_key: BM.game_value(g, k) or 0.0)
            line_val = (int(_f) + 0.5) if _f is not None else P.default_line(mkey)
        else:
            _g = PE.market_gap(FPol.form_avg(log, lambda g, k=stat_key: BM.game_value(g, k) or 0.0) or 0.0,
                               BM.values_for(FPol.select(log), stat_key), line_val,
                               "count" if stat_key in ("reb", "ast", "fg3m") else "normal")
            if _g["level"] == "big":
                st.warning(f"⚠️ {disp}: the books' line ({line_val:g}) is {abs(_g['pct']):.0%} "
                           f"{'below' if _g['pct'] > 0 else 'above'} the player's form — the market may know something "
                           "(minutes, role, injury). Check the news before betting it.", icon="📰")
        _pts = [(g, BM.game_value(g, stat_key)) for g in trend_log if BM.game_value(g, stat_key) is not None]
        xs = [g.get("date", "—")[5:10] for g, _v in _pts]   # MM-DD, short enough for a small chart
        ys = [v for _g, v in _pts]
        hover = [f"{disp}: {y:g}<br>vs {g.get('opp', '—')}" for g, y in _pts]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines+markers", name=disp,
                                 line=dict(color="#3b82f6"), marker=dict(size=8),
                                 text=hover, hoverinfo="text"))
        if _mvr["Model proj"] is not None:
            fig.add_hline(y=_mvr["Model proj"], line_dash="dot", line_color="#16a34a",
                          annotation_text=f"Model: {_mvr['Model proj']:.1f} → {_mvr['Model call']}",
                          annotation_position="bottom left")
        if line_val is not None:
            fig.add_hline(y=line_val, line_dash="dash", line_color="#f97316",
                         annotation_text=f"{'Line' if is_live else 'Form line'}: {line_val:g}",
                         annotation_position="top left")
        fig.update_xaxes(type="category")   # MM-DD strings are LABELS, not dates — stops Plotly
                                            # from auto-parsing them as full dates (which produced
                                            # nonsense years like "Sep 1, 2007" on a single point)
        fig.update_layout(template="plotly_white", height=220,
                          margin=dict(l=10, r=10, t=30, b=10), title=disp,
                          showlegend=False)
        st.plotly_chart(fig, width="stretch")
st.caption("Dashed line is tonight's actual sportsbook number once fetched above; otherwise it's "
           "the player's own form rounded to a half point (\"Form line\"), never presented as a live quote.")

# --- Minutes Played -- playing-time context, NOT a market this platform trades -----------------
# Full-width and visually separate from the 2x2 grid above on purpose -- reinforces that this
# is a different KIND of signal (no Line, no book price, nothing to bet on) rather than a fifth
# market blended in among the four real ones. A minutes swing is often the actual reason a real
# counting stat swung with it (foul trouble, blowout garbage time, a shortened rotation).
if trend_log:
    min_xs = [g.get("date", "—")[5:10] for g in trend_log]
    min_ys = [g.get("min", 0.0) for g in trend_log]
    min_hover = [f"Minutes: {y:g}<br>vs {g.get('opp', '—')}" for y, g in zip(min_ys, trend_log)]
    fig_min = go.Figure()
    fig_min.add_trace(go.Scatter(x=min_xs, y=min_ys, mode="lines+markers", name="Minutes",
                                 line=dict(color="#3b82f6"), marker=dict(size=8),
                                 text=min_hover, hoverinfo="text"))
    season_min_vals = [g.get("min", 0.0) for g in (season_log or [])]
    if season_min_vals:
        season_avg_min = sum(season_min_vals) / len(season_min_vals)
        # "Season avg" here on purpose, not "Line"/"Model default" -- there is no betting line
        # for minutes played, and reusing that language would misleadingly imply there is one.
        fig_min.add_hline(y=season_avg_min, line_dash="dash", line_color="#f97316",
                          annotation_text=f"Season avg: {season_avg_min:.1f}",
                          annotation_position="top left")
    fig_min.update_xaxes(type="category")
    fig_min.update_layout(template="plotly_white", height=220,
                          margin=dict(l=10, r=10, t=30, b=10), title="Minutes",
                          showlegend=False)
    st.plotly_chart(fig_min, width="stretch")
    st.caption("No betting line for minutes played -- dashed line (when shown) is the player's own season "
              "average, for scale, not a sportsbook number.")

# --- table 1: player signals (recent form / season form / this matchup) -----
# THE real redesign, added directly on request: "Window Avg" is ALREADY the right number for
# whichever window is selected above (build_matchup_profile did the real recomputation) -- this
# table just needs to LABEL that column by the real selected window, not maintain three separate
# fixed columns the way the earlier, less complete version did.
_window_col_label = f"{window_label} Avg"
_pf = pd.DataFrame(profile)
for _c in ("Window Prior", "Window Games"):
    if _c not in _pf.columns:
        _pf[_c] = None
_stat_of = {"Points": "pts", "Rebounds": "reb", "Assists": "ast", "Threes Made": "fg3m"}
_pf["Position Matchup"] = [("—" if pos_factor.get(_stat_of.get(m)) is None else f"{pos_factor[_stat_of[m]] - 1:+.0%}")
                           for m in _pf["Market"]]   # text: st.dataframe ignores Styler callables
pdf = _pf[["Market", "Recent Avg", "Window Avg", "Position Matchup", "H2H Avg", "H2H Games",
           "H2H Spread", "High Variance", "Suppressed"]]


def _notes(r):
    bits = []
    if r["Suppressed"]:
        bits.append("🎯 Suppressed vs the player's other markets")
    if r["High Variance"]:
        bits.append(f"⚠️ Wide swing ({r['H2H Spread']})")
    return " · ".join(bits) if bits else "—"


pdf["Notes"] = pdf.apply(_notes, axis=1)
pdf = pdf[["Market", "Recent Avg", "Window Avg", "Position Matchup", "H2H Avg", "H2H Games", "Notes"]]
# NaN-safe: Season has no window counts and the Minutes row never has them (pandas turns those Nones into NaN,
# and `NaN or 0` is NaN -- int(NaN) crashed the page on its default window).
_prior_used = int(pd.to_numeric(_pf["Window Prior"], errors="coerce").fillna(0).max() or 0)
_games_used = int(pd.to_numeric(_pf["Window Games"], errors="coerce").fillna(0).max() or 0)
if window_n is not None and _prior_used:
    _window_col_label = f"{window_label} Avg (incl. {_prior_used} from last season)"
elif window_n is not None and _games_used and _games_used < window_n:
    _window_col_label = f"{window_label} Avg (only {_games_used} played)"
pdf = pdf.rename(columns={"Window Avg": _window_col_label, "Recent Avg": "Form"})
st.markdown(f"**{row['Player']} — recent form, {window_label.lower()}, and this matchup**")
_CL.auto_table(sport=_active.key, data=
    pdf.style.format({"Form": "{:.1f}", _window_col_label: "{:.1f}", "H2H Avg": "{:.1f}"}, na_rep="—"),
    hide_index=True, width="stretch",
)
_window_phrase = {None: "the full season so far", 10: "the last 10 games", 6: "the last 6 games",
                  5: "the last 5 games"}[window_n]
st.caption(f"**Form** is the same number on every page (Position Matchups, Hot Hand Engine): this season's games, "
           "topped up to five from last season at half weight, newer games counting more. "
           f"**{window_label} Avg** is a plain average over {_window_phrase} — this season first, topped up from the "
           "end of last season when there aren't enough games yet (the header says how many). **Position Matchup** "
           "(NBA) is what this opponent allows to the player's position, adjusted for small samples — the same "
           "number Position Matchups and Hot Hand Engine show.")

if not h2h_log:
    st.caption(f"ℹ️ {row['Team']} and {row['Opp']} haven't played each other yet this season — "
               "H2H columns are honestly blank rather than a guess. Recent form and defense "
               "trend are still real signals on their own.")
if not season_log:
    st.caption(f"ℹ️ No season-long log available yet — early in the season {_window_col_label} "
               "may just equal the player's recent form.")

# --- table 2: opponent's whole-team defensive trend --------------------------
st.markdown(f"**{row['Opp']} — whole-team defensive trend (not player- or position-specific)**")
if window_n is None:
    # Season-vs-itself is not a real trend reading (build_matchup_profile's own Defense Trend is
    # honestly None here) -- shows the one real number that DOES exist on this window (their
    # real season-long allowed total) without a fabricated comparison next to it.
    odf = pd.DataFrame(profile)[["Market", "Opp Window Allowed"]]
    odf = odf.rename(columns={"Opp Window Allowed": "Opp Team Total (season)"})
    _CL.auto_table(sport=_active.key, data=odf.style.format({"Opp Team Total (season)": "{:.1f}"}, na_rep="—"),
                hide_index=True, width="stretch")
    st.caption(f"\"Opp Team Total\" = {row['Opp']}'s **entire team combined**, their real "
              "full-season baseline. Pick a Last N window above to see whether "
              "their defense has been trending looser or tighter than this real baseline.")
else:
    odf = pd.DataFrame(profile)[["Market", "Opp Window Allowed", "Defense Trend", "Trend Tag"]]
    odf = odf.rename(columns={"Opp Window Allowed": f"Opp Team Total ({window_label.lower()})"})
    _CL.auto_table(sport=_active.key, data=
        odf.style.format({f"Opp Team Total ({window_label.lower()})": "{:.1f}",
                          "Defense Trend": "{:.2f}×"}, na_rep="—")
        .theme_gradient(cmap="RdYlGn", subset=["Defense Trend"]),
        hide_index=True, width="stretch",
    )
    st.caption(
        f"\"Opp Team Total\" = {row['Opp']}'s **entire team combined**, not a per-player or "
        "per-position figure — there's no per-position or per-defender data here, just whether "
        f"this team's overall defense at each stat has run looser or tighter over their real "
        f"{window_label.lower()} than their own real season norm. 🟢 Green / looser = they've "
        f"been allowing MORE than usual — good news for {row['Player']}'s counting stats. 🔴 Red "
        "/ tighter = allowing less. Each market has its own independent trend.")

with st.expander("Full column reference"):
    st.markdown(f"""
**Player signals**
- **Form** — the platform-wide recent-form number (form_policy): this season first, topped up to five games
  from last season at half weight, newer games counting more. Identical on Position Matchups and Hot Hand
  Engine. Doesn't change with the Window selector.
- **{_window_col_label}** — the player's own real average over {_window_phrase}, any opponent — recomputes
  when you change the Window selector above. H2H Avg is compared against the player's real SEASON average
  specifically (never this selector) — that separates "this team's specific effect on the player" from
  "the player has just been hot or cold lately."
- **H2H Avg / H2H Games** — the player's actual average in every game the team has played against this
  specific opponent *this season*. Teams typically meet 2-4 times a season, so a small sample
  here is expected, not a bug — read it as a data point, not a verdict.
- **Notes** — 🎯 flags the one market (if any) where the player's H2H performance is distinctly lower than
  the player's other markets against this same opponent. ⚠️ flags a wide swing between the H2H meetings
  (shown as the min–max spread) — a real signal, but a less trustworthy one than a consistent
  small sample.

- **Position Matchup** (NBA) — what tonight's opponent allows to this player's position (G/F/C) vs the league,
  shrunk while the sample is small and blended with last season. Same number as Position Matchups / Hot Hand.

**Opponent signals**
- **Opp Team Total** — tonight's opponent's WHOLE TEAM combined total at each stat, recomputed
  for the SAME Window selector above (their real last 10/last 5/season, not a fixed number).
- **Defense Trend** — Opp Team Total (selected window) ÷ their own real season total. Only shown
  on Last 10/Last 5 — season-vs-itself isn't a real trend, so it's honestly omitted on Season.
    """)

# --- supporting detail: recent game log + H2H game log ----------------------
def _extra_stats(g):
    """Points+rebounds+assists, steals, blocks, turnovers and threes attempted for one game line (blank when the line lacks it)."""
    return {"PRA": BM.game_value(g, "pra"), "STL": BM.game_value(g, "stl"), "BLK": BM.game_value(g, "blk"),
            "TO": BM.game_value(g, "tov"), "3PA": BM.game_value(g, "fg3a")}


gc1, gc2 = st.columns(2)
with gc1:
    st.markdown("**Recent games (any opponent)**")
    log = row.get("_game_log") or []
    if log:
        rec_df = pd.DataFrame([{"Date": g.get("date", "—")[:10], "Opp": g.get("opp", "—"),
                                "PTS": g.get("pts", 0), "REB": g.get("reb", 0),
                                "AST": g.get("ast", 0), "3PM": g.get("fg3m", 0), **_extra_stats(g),
                                "MIN": g.get("min", 0)} for g in log])
        _CL.auto_table(sport=_active.key, data=rec_df, hide_index=True, width="stretch", height=250)
    else:
        st.caption("No recent games on file.")

with gc2:
    st.markdown(f"**Games vs {row['Opp']} this season**")
    if h2h_log:
        h2h_df = pd.DataFrame([{"Date": g.get("date", "—")[:10], "PTS": g.get("pts", 0),
                                "REB": g.get("reb", 0), "AST": g.get("ast", 0),
                                "3PM": g.get("fg3m", 0), **_extra_stats(g), "MIN": g.get("min", 0)} for g in h2h_log])
        _CL.auto_table(sport=_active.key, data=h2h_df, hide_index=True, width="stretch", height=250)
    else:
        st.caption("No meetings yet this season.")

st.caption("Signals side by side, not blended: Form, the last-N window, the position matchup (NBA) and the "
           "opponent's whole-team trend. Hot Hand Engine multiplies Form by the matchup and fatigue; Position "
           "Matchups' Player props turns all of it into a projection and a probability.")
