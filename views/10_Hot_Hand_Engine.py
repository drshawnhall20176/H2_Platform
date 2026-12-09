"""
Hot Hand Engine — WNBA/NBA matchup-adjusted leaderboard.

The honest basketball counterpart to Dinger Engine: Dinger Engine leans on Statcast (pitch-level
tracking data with no free WNBA/NBA equivalent), so this isn't a literal port. Instead it uses a
real signal that IS available for free — every slate build already pulls both teams' box
scores, which means opponent defensive strength (how much a team has been allowing at each
stat recently) is sitting right there, unused, in data already fetched. This page puts it to
work: each rotation player's recent-form average, scaled by how generous or stingy their
TONIGHT'S opponent has been relative to the other opponents on tonight's slate.

Deliberately NOT folded into Edge Board/Best Bets' priced probabilities — see
wnba_projections.build_hot_hand_board's docstring for why keeping this a separate, clearly
labeled signal is the more conservative, honest choice for a live betting board.
"""

import os

import streamlit as st

import card_links as _CL   # Dec 1 (owner): tap a player or game row to open its card
import components as C
import styling  # installs theme-proof .theme_gradient (readable in light + dark)
import pandas as pd
from datetime import datetime
import pytz

import sports
import best_bets_data as BBD
import odds_api as O
import form_policy as FPol
from streamlit_page_cache import compute_once, invalidate_page

_active = sports.active()

C.base_css()
C.page_header("🔥", "Hot Hand Engine",
             f"Recent-form leaders, adjusted for how generous tonight's opponent has actually "
             f"been — the honest {_active.key} counterpart to Dinger Engine (no Statcast-"
             f"equivalent data exists for basketball, so this leans on a real signal that does: "
             f"opponent defense from box scores already being pulled for every slate).")

if not sports.require_sport(["WNBA", "NBA", "NCAAMB"], "Hot Hand Engine"):
    st.stop()

E, P = _active.engine, _active.projections
eastern = pytz.timezone("US/Eastern")


def get_api_key():
    try:
        return st.secrets["ODDS_API_KEY"]
    except Exception:
        return os.environ.get("ODDS_API_KEY")


def _position_factors(sport_key: str, date_str: str, rows) -> dict:
    """NBA: the same position-level matchup factor Position Matchups' Player props uses (shrunk for small samples,
    blended with last season), so a player's matchup reads the same on both pages. Other sports: none (the
    team-wide factor is used)."""
    if sport_key != "NBA":
        return {}
    try:
        import player_props as PPR
        import position_data as PD
        sample = PD.nba_league_props_sample(date_str)
        players = {(r.get("_pid"), r.get("_opp_id")) for r in rows if r.get("_pid") is not None}
        charts = PD.depth_chart_players("NBA", {opp for _pid, opp in players})   # every team tonight is someone's opponent
        return PPR.position_factors(players, sample["cur"], sample["prior"], "NBA", charts=charts)
    except Exception:                                              # noqa: BLE001 — fall back to team-wide
        return {}


@st.cache_data(ttl=300, show_spinner=False)
def load_board(sport_key: str, date_str: str):
    # sport_key is unused inside the function body (E/P are already correctly re-resolved to the
    # active sport on every script rerun) — it exists SOLELY to make st.cache_data's cache key
    # differentiate by sport. Without it, switching the sidebar sport dropdown while keeping the
    # same date_str returned the PREVIOUS sport's cached board — the same real bug found live on
    # Matchup Lab (see that file's load_slate for the full story), fixed here the same way,
    # matching the sport_key-as-first-arg convention every other sport-dispatching page already
    # uses (Edge Board, Best Bets, Retrospective, Media Room, Podcast Studio).
    rows, meta = E.build_slate(date_str)
    if not rows:
        return [], 0, {}, {}
    # Nov 21 (page audit: college basketball's 2,200 players and 300 teams took 1.5 GB and broke the table): only the
    # games the books posted player props for -- the warm job's saved board lists them
    if sport_key in BBD.BIG_SLATE_SPORTS:
        _ids = BBD.props_team_ids(sport_key, date_str) or set()
        rows = [r for r in rows if str(r.get("_team_id")) in _ids]
        meta = [m for m in meta if str(m.get("home_id")) in _ids]
        if not rows:
            return [], 0, {}, {}

    opp_ids = sorted({r["_opp_id"] for r in rows if r.get("_opp_id") is not None})
    opp_allowed = {oid: E.get_team_recent_allowed_stats(oid, date_str) for oid in opp_ids}
    team_ids = sorted({r["_team_id"] for r in rows if r.get("_team_id") is not None})
    team_rest = {tid: E.get_team_rest_info(tid, date_str) for tid in team_ids}
    pos_factors = _position_factors(sport_key, date_str, rows)
    board = P.build_hot_hand_board(rows, opp_allowed, team_rest,   # no team_spreads yet — Spread/
                                   position_factors=pos_factors)
                                                                   # Blowout Risk are merged in below,
                                                                   # only after a live, button-gated fetch
    team_abbrs = E.team_abbrs_from_meta(meta)   # zero extra cost — meta already has this
    # Nov 10: per-player minutes and recent PRA games, for King of the Court
    info = {}
    for r in rows:
        log = r.get("_game_log") or []
        mins = [g.get("min") for g in log[:5] if g.get("min") is not None]
        info[(r.get("Player"), r.get("Team"))] = {
            "min": sum(mins) / len(mins) if mins else None, "pid": r.get("_pid"),
            "pra": [(g.get("pts") or 0) + (g.get("reb") or 0) + (g.get("ast") or 0) for g in log[:10]]}
    return board, len(meta), team_abbrs, info


@st.cache_data(ttl=300, show_spinner=False)
def load_injuries(sport_key: str, team_abbrs_tuple: tuple):
    # sport_key: same cache-differentiation reason as load_board above. One small fetch per team
    # on the slate (not the league) — cached, so switching filters/markets afterward never
    # re-fetches. Injuries are free (no API key needed, unlike spreads).
    return {abbr: E.get_team_injuries(abbr) for abbr in team_abbrs_tuple}


@st.cache_data(ttl=300, show_spinner=False)
def load_spreads(sport_key: str, date_str: str, _api_key: str):
    # "spreads" only (not player props) — cheap: 1 market unit/event vs. the 4-market player-prop
    # fetch. Cached by (date, key) so re-rendering after the button click never re-fetches.
    sport = sports.get(sport_key)
    return O.fetch_slate_spreads(date_str, _api_key, sport=sport.odds_sport_key)


# --- controls ----------------------------------------------------------------
c1, c2 = st.columns([2, 1])
with c1:
    target_date = st.date_input("Slate date", datetime.now(eastern))
with c2:
    if st.button("🔄 Refresh"):
        invalidate_page("bball_hh")
        st.cache_data.clear()
        st.rerun()
date_str = target_date.strftime("%Y-%m-%d")

with st.spinner("Building the matchup-adjusted board..."):
    board, n_games, team_abbrs, player_info = load_board(_active.key, date_str)

if not board:
    st.info(f"No projectable players for this date. Pick a date with scheduled {_active.label} games.")
    st.stop()

with st.expander("🏥 Team injury report (tonight's slate)"):
    injuries_by_abbr = load_injuries(_active.key, tuple(sorted(set(team_abbrs.values()))))
    any_reported = False
    for abbr in sorted(set(team_abbrs.values())):
        team_injuries = injuries_by_abbr.get(abbr) or []
        if not team_injuries:
            continue
        any_reported = True
        st.markdown(f"**{abbr}**")
        idf = pd.DataFrame(team_injuries)[["player", "position", "status", "return_date", "comment"]]
        idf = idf.rename(columns={"player": "Player", "position": "Pos", "status": "Status",
                                  "return_date": "Est. Return", "comment": "Comment"})
        _CL.auto_table(sport=_active.key, data=idf, hide_index=True, width="stretch")
    if not any_reported:
        st.caption("No injuries currently reported for any team on tonight's slate.")
    st.caption("Sourced from ESPN/Rotowire — informational only, not folded into any score on "
               "this page. \"Day-To-Day\"/\"Questionable\" isn't a hard out; treat this as context "
               "to weigh yourself, not a playing/not-playing call. Silence for a team means no "
               "news reported, not a confirmed-healthy guarantee.")

api_key = get_api_key()
sc1, sc2 = st.columns([1, 3])
with sc1:
    if api_key and st.button("📡 Fetch game spreads",
                             help="Adds blowout-risk context (game spread) to every row. One "
                                  "cheap fetch covers the whole slate."):
        st.session_state["hot_hand_fetch_spreads"] = True
with sc2:
    if not api_key:
        st.caption("🔑 No `ODDS_API_KEY` found — Blowout Risk will show as unknown (`—`).")

if api_key and st.session_state.get("hot_hand_fetch_spreads"):
    try:
        with st.spinner("Fetching game spreads..."):
            team_spreads, spreads_info = load_spreads(_active.key, date_str, api_key)
        for b in board:
            spread = team_spreads.get(b["Team"])
            b["Spread"] = round(spread, 1) if spread is not None else None
            b["Blowout Risk"] = P.blowout_risk_tag(spread)
        if spreads_info:
            st.caption(f"Quota remaining: {spreads_info.get('remaining', '—')} · "
                      f"games priced: {spreads_info.get('events_fetched', '—')}/{spreads_info.get('events_total', '—')}")
    except O.OddsAPIError as e:
        st.error(f"Odds API error: {e}")

# Nov 10: Blowout Risk without the button -- the platform's own game-script model already calls every NBA game's
# chance of a 20+ point blowout (free, no odds credits). The spreads button still adds the live book spread.
@st.cache_data(ttl=900, show_spinner=False)
def load_blowouts(sport_key: str, date_str: str):
    try:
        import todays_best as TB
        return TB.blowout_rows(date_str, sports_=(sport_key,))
    except Exception:                                          # noqa: BLE001
        return []


import kotc as KOTC
import model_view as MV
_blow = KOTC.blowout_by_team(load_blowouts(_active.key, date_str))
for b in board:
    g = _blow.get(b.get("Team")) or {}
    if g:
        b["Blowout chance"] = g["chance"]
        if not b.get("Blowout Risk") or b.get("Blowout Risk") == "—":
            b["Blowout Risk"] = "⚠️ Blowout risk" if g["chance"] >= 0.35 else "low"
        if b.get("Spread") in (None, "—") and g.get("line"):
            b["Game line"] = g["line"]

# ---- 👑 King of the Court (NBA): who posts the night's top Pts+Reb+Ast? ----
if _active.key == "NBA":
    _out_names = set()
    try:
        for _abbr, _inj in (load_injuries(_active.key, tuple(sorted(set(team_abbrs.values())))) or {}).items():
            for _p in _inj or []:
                if str(_p.get("status") or "").lower() in ("out", "doubtful"):
                    _out_names.add(_p.get("player"))
    except Exception:                                          # noqa: BLE001
        pass
    _kreads = MV.cached_reads(_active.key, date_str)
    _k = KOTC.build(board, player_info, _blow, _out_names,
                    model_proj=KOTC.model_pra(_kreads), lines=KOTC.market_pra(_kreads))   # Dec 8: anchored to the line
    try:                                                        # Dec 1 (owner): kept for the Discord post + grading
        KOTC.save_snapshot(date_str, _k, player_info)
    except Exception:                                           # noqa: BLE001
        pass
    with st.expander("👑 King of the Court — tonight's top Pts+Reb+Ast chances", expanded=True):
        if not _k:
            st.caption("Not enough player data for tonight yet.")
        else:
            _field = KOTC.field_chance(_k)
            if _field is not None:
                _top = _k[0]
                st.markdown(f"**Favorite:** {_top['Player']} {_top['King chance']:.0%} · **The field** (anyone outside "
                            f"the top {KOTC.FIELD_TOP}): **{_field:.0%}**")
                st.caption("The crown went to someone outside the model's top 5 on 9 of the 18 NBA nights we checked "
                           "(Oct 30 – Nov 17). A favorite's price only has value if it beats his chance here.")
            _kdf = pd.DataFrame(_k[:25])
            if "Game" in _kdf:                                 # Dec 9: "Spurs @ Grizzlies" -- the full names pushed
                _kdf["Game"] = _kdf["Game"].map(               # Player and King chance off a phone screen
                    lambda g: " @ ".join(t.split()[-1] for t in str(g).split(" @ ")) if g else g)
            _kdf["Blowout chance"] = _kdf["Blowout chance"].apply(lambda v: "—" if v is None or v != v else f"{v:.0%}")
            # Nov 24 (owner): click a player's row to open his player card
            st.caption("👆 Click a player's row to open his player card.")
            _pulled = [r["Player"] for r in _k[:25] if str(r.get("Source", "")).startswith("line")]
            if _pulled:                                         # Dec 8 (owner): say plainly who was pulled and why
                st.caption(f"📏 Pulled to the sportsbook's PRA line (the model was more than "
                           f"{KOTC.ANCHOR_GAP:g} points away): {', '.join(_pulled)}. The model's own number is in "
                           "Source. Our combined-stat projections are being re-checked against results.")
            _ksel = st.dataframe(_kdf[["Player", "Team", "Opp", "King chance", "Adj PRA", "Proj PRA", "PRA line", "Source",
                                       "Ceiling (90th)", "Best recent", "Minutes", "Blowout chance", "Min at risk",
                                       "Spread", "Game"]],
                                 hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                                 key="kotc_table",
                                 column_config={"King chance": st.column_config.ProgressColumn(
                                     "King chance", format="percent", min_value=0.0,
                                     max_value=max(0.25, float(_kdf["King chance"].max()))),
                                     "Min at risk": st.column_config.NumberColumn(format="%.1f")})
            try:
                _krows = list(getattr(getattr(_ksel, "selection", None), "rows", None) or [])
            except Exception:                                   # noqa: BLE001
                _krows = []
            if _krows:
                import player_card as _PCK
                _kr = _k[:25][_krows[0]]
                _info = player_info.get((_kr["Player"], _kr.get("Team"))) or {}
                # Nov 24 (owner: fill the KOTC card): his PRA line, price and the model's chance from the day's saved
                # props reads (the Hot Hand board has no PRA market), and the King of the Court numbers as the KPIs
                _rd = (MV.cached_reads(_active.key, date_str) or {}).get((MV.norm_name(_kr["Player"]), "PRA")) or {}
                _over = None
                try:
                    _ch = float(_rd.get("chance")) if _rd.get("chance") is not None else None
                    _over = None if _ch is None else (_ch if _rd.get("side") == "Over" else 1 - _ch)
                except (TypeError, ValueError):
                    _over = None
                _pra = {"Line": _rd.get("line"), "RealPrice": _rd.get("over_price"), "ModelProb": _over,
                        "Time": None}
                _vals = list(_info.get("pra") or [])
                _ln = _pra["Line"]

                def _fmt(v, f="{:g}"):
                    try:
                        return f.format(float(v))
                    except (TypeError, ValueError):
                        return "—"
                _kk = [{"icon": "👑", "value": f"{_kr['King chance']:.0%}", "label": "King chance"},
                       {"icon": "📐", "value": _fmt(_kr.get("Adj PRA"), "{:.1f}"), "label": "Adj PRA (projection)"},
                       {"icon": "🚀", "value": _fmt(_kr.get("Ceiling (90th)"), "{:.1f}"), "label": "Ceiling (90th)"},
                       {"icon": "🏆", "value": _fmt(_kr.get("Best recent")), "label": "Best recent PRA"},
                       {"icon": "⏱️", "value": _fmt(_kr.get("Minutes"), "{:.1f}"), "label": "Minutes (last 5)"}]
                if _ln is not None:
                    _kk.append({"icon": "📏", "value": _PCK.hit_text(_vals, float(_ln), "Over", 10),
                                "label": f"Last 10 over PRA {float(_ln):g}"})
                with st.container(border=True):
                    _PCK.render({"Player": _kr["Player"], "Team": _kr.get("Team"), "Opp": _kr.get("Opp"),
                                 "Time": (_pra or {}).get("Time"), "Game": _kr.get("Game"),
                                 "Market": "Pts+Reb+Ast", "Side": "Over",
                                 "Line": (_pra or {}).get("Line"), "RealPrice": (_pra or {}).get("RealPrice"),
                                 "Projection": _kr.get("Adj PRA") or _kr.get("Proj PRA"),
                                 "ModelProb": (_pra or {}).get("ModelProb"),
                                 "_values": list(_info.get("pra") or []),
                                 "Why": f"👑 King chance {_kr['King chance']:.0%} · ceiling (90th) "
                                        f"{_kr.get('Ceiling (90th)')} · best recent {_kr.get('Best recent')}",
                                 "Warnings": []}, "NBA", bet="Info only", kpis=_kk)
            st.caption(
                "**King chance** = how often he posts the slate's top PRA across 20,000 simulated nights. Every "
                "rotation player is in the simulation, and each player's night is drawn from how players at his "
                "projection level have actually finished against the model (a 15-PRA scorer reaches 2-3x his projection "
                "about 1 night in 20; a 45-PRA star rarely beats 1.5x). "
                "**Proj PRA** = the platform's model (its PRA read, or its Points + Rebounds + Assists reads); "
                "**Source** says \"form × matchup\" only for a player the model has no read on yet. **Adj PRA** takes off "
                "the minutes a starter loses when his game blows out — about 3 minutes, measured over ~10,000 games — "
                "weighted by how much likelier a blowout is in his game than in tonight's average game. **Ceiling** "
                "is his 90th-percentile PRA over his last 10 games. Players listed Out or Doubtful are left off. "
                "**Blowout chance** comes from the platform's game-script model (no odds credits).")

markets = sorted({b["Market"] for b in board})
mc1, mc2, mc3, mc4 = st.columns([2, 1, 1, 1])
with mc1:
    chosen_markets = st.multiselect("Markets", markets, default=markets)
with mc2:
    tag_filter = st.selectbox("Matchup", ["All", "🟢 Plus matchup only", "🔴 Tough matchup only"])
with mc3:
    rest_filter = st.selectbox("Rest", ["All", "⚠️ Back-to-back only"])
with mc4:
    blowout_filter = st.selectbox("Blowout", ["All", "⚠️ Risk only"])

view = [b for b in board if b["Market"] in chosen_markets]
if tag_filter == "🟢 Plus matchup only":
    view = [b for b in view if b["Tag"] == "🟢 Plus matchup"]
elif tag_filter == "🔴 Tough matchup only":
    view = [b for b in view if b["Tag"] == "🔴 Tough matchup"]
if rest_filter == "⚠️ Back-to-back only":
    view = [b for b in view if b["B2B"]]
if blowout_filter == "⚠️ Risk only":
    view = [b for b in view if b.get("Blowout Risk") == "⚠️ Blowout risk"]
for b in view:                                                  # Nov 10: show the model's blowout chance
    bc = b.get("Blowout chance")
    b["Blowout chance"] = "—" if bc is None else f"{bc:.0%}"

st.caption(f"{n_games} game(s) · {len(view)} of {len(board)} player-market rows shown")

st.info(
    "**What 'Opp Allows' and the color actually measure — read this before the table:** each "
    "opponent's WHOLE TEAM combined total at that stat, allowed to whoever they've faced "
    "recently. It is NOT specific to any one player and NOT position-adjusted — there's no "
    "per-position or per-defender data here. The color/tag is now PACE-ADJUSTED: it's driven by "
    "an estimated per-100-possession rate, not the raw per-game number shown in 'Opp Allows' — "
    "so a team that just plays fast no longer reads as a bad defense on its own. 🟢 **Green / "
    "Plus matchup** = that opponent has been allowing MORE at this stat per possession than the "
    "other opponents on tonight's slate — good news for whoever's playing them. 🔴 **Red / Tough "
    "matchup** = they've been allowing less, pace-adjusted. Each market (Points/Rebounds/"
    "Assists/Threes) is scored independently — a team can be a plus matchup on points and a "
    "tough one on rebounds at the same time. **Rest** and **Blowout Risk** are separate, "
    "unrelated signals, not folded into the matchup color: Rest is whether the PLAYER'S OWN team "
    "is on a back-to-back (real fatigue risk); Blowout Risk is whether tonight's game spread is "
    "wide enough that garbage time becomes a real possibility — a heavy favorite's stars can see "
    "reduced 4th-quarter minutes, a heavy underdog's bench can see extended run. Neither says "
    "which specific player is affected — that's still a judgment call based on the player's role.",
    icon="ℹ️")

# --- the board -----------------------------------------------------------------
def _rest_display(r, key="Rest Days"):
    days = r.get(key)
    if days is None:
        return "—"
    txt = FPol.rest_text(days)                    # the one wording every page uses
    return "⚠️ " + txt if txt == "back-to-back" else txt


def _spread_display(r):
    s = r.get("Spread")
    return "—" if s is None else f"{s:+.1f}"


for b in view:
    b["Rest"] = _rest_display(b)
    b["Opp Rest"] = _rest_display(b, "Opp Rest Days")
    b["Spread"] = _spread_display(b)

# Nov 15: ONE model -- the model's read (line, projection, call, chance, Use) leads; Matchup Score stays as the
# explanation of the number.
view = MV.attach(view, MV.cached_reads(_active.key, date_str), own_key="Matchup Score")
view.sort(key=lambda r: (r.get("Chance") is None, -(r.get("Chance") or 0)))
_ag, _cmp = MV.agreement(view)
_cols = ["Player", "Team", "Opp", "Market", "Line", "Model proj", "Model call", "Chance", "Use", "Agrees",
         "Recent Avg", "Matchup Factor", "Matchup Score", "Tag", "Rest",
         "Opp Rest", "Fatigue", "Position Matchup", "Team D Factor", "Opp Allows", "Opp Pace",
         "Opp Allows /100 Poss", "Slate Avg /100 Poss", "Spread", "Blowout chance", "Blowout Risk", "Game"]
_vdf = pd.DataFrame(view)
for _c in _cols:
    if _c not in _vdf.columns:
        _vdf[_c] = None
df = _vdf[_cols].rename(columns={"Opp Allows": "Opp Team Total", "Recent Avg": "Form"})
df["Fatigue"] = df["Fatigue"].fillna("").replace("", "—")
df = df[["Game"] + [c for c in df.columns if c != "Game"]]     # Dec 8 (QC 2): League, game, then the player --
df.insert(0, "League", _active.key)                            # a styled table, so the page sets the lead itself
if len(df) > 600:                                               # Nov 21: the styled table's cell limit
    st.caption(f"Showing the 600 strongest of {len(df):,} props (sorted by chance).")
    df = df.head(600)
_CL.auto_table(sport=_active.key, data=
    df.style.format({"Form": "{:.1f}", "Opp Team Total": "{:.1f}", "Opp Pace": "{:.1f}",
                     "Opp Allows /100 Poss": "{:.1f}", "Slate Avg /100 Poss": "{:.1f}",
                     "Matchup Factor": "{:.2f}×", "Team D Factor": "{:.2f}×", "Position Matchup": "{:.2f}×",
                     "Matchup Score": "{:.1f}", "Line": "{:g}", "Model proj": "{:.1f}", "Chance": "{:.0%}"},
                    na_rep="—")
    .theme_gradient(cmap="RdYlGn", subset=["Matchup Factor"]),
    hide_index=True, width="stretch", height=520,
)
st.caption(MV.EXPLAIN + (f" Here: the matchup score sits on the model's side of the line for {_ag} of {_cmp} props "
                         f"with a line." if _cmp else ""))
st.caption("**Form** is the same number everywhere on the platform: this season's games, topped up to five from "
           "last season at half weight, newer games counting more. **Matchup Factor** is the position-level matchup "
           + C.for_audience("(the same number as Position Matchups' Player props)",
                            "(the same number the H2 props model behind Best Bets uses)")
           + " when one is available, else the team-wide "
           "pace-adjusted factor (**Team D Factor**). **Matchup Score** = Form × Matchup Factor × fatigue (own and "
           "opponent's back-to-backs).")
st.caption("\"Opp Team Total\" = that opponent's entire team combined for that stat, raw per-game "
           "(not a per-player or per-position figure). \"Opp Pace\" = their estimated possessions "
           "per game recently. \"Matchup Factor\" = Opp Allows /100 Poss ÷ Slate Avg /100 Poss — "
           "the pace-adjusted rate driving color and sort — above 1.08 is 🟢, below 0.92 is 🔴, "
           "in between is 🟡 neutral. \"Rest\" = the player's OWN team's rest, separate from the matchup "
           "read entirely — \"—\" means no recent game was found to compute it from (start of "
           "season, not a claim the player is fresh). \"Spread\"/\"Blowout Risk\" need the button above "
           "clicked once — until then they show \"—\", not a fabricated \"competitive\" guess.")

with st.expander("Full column reference"):
    st.markdown("""
- **Form** — the player's recent form under the platform-wide rule (form_policy): this season first, topped up
  to five games from last season at half weight, newer games weighted more. No opponent adjustment.
- **Opp Team Total** — how much tonight's opponent has been giving up at this stat over *their*
  last 10 games, as a WHOLE TEAM (all 5 players combined, not per-position), raw per-game. Built
  from box score data already fetched for the slate — no extra API cost.
- **Opp Pace** — that opponent's own estimated possessions per game recently (FGA − OREB + TOV +
  0.44×FTA, the standard estimate used when official play-by-play possession counts aren't
  available). This is what turns "Opp Team Total" into a rate instead of a raw count.
- **Opp Allows /100 Poss** — Opp Team Total, pace-adjusted: what that opponent allows per 100
  possessions rather than per game. This is the number a fast-paced-but-actually-solid defense
  and a slow-paced-but-actually-leaky one would no longer be confused on.
- **Slate Avg /100 Poss** — the average pace-adjusted allowed rate across every opponent actually
  playing tonight (not a full-league average) — a single constant every "Opp Allows /100 Poss"
  gets compared against. This is what "generous" or "stingy" gets measured against, and it's why
  this is honest rather than a fabricated claim: it's a relative read on *tonight's* matchups, not
  a season-long defensive rating.
- **Matchup Factor** — see the note above the table for what the color and tags mean. A missing
  opponent or possession read (too few recent games for that team) stays neutral (1.00×) rather
  than guessing.
- **Matchup Score** — Form × Matchup Factor × fatigue (own back-to-back, opponent back-to-back). The number this board is sorted by.
- **Position Matchup** — NBA: what this opponent allows to this player's position (G/F/C), shrunk for small samples and
  blended with last season — the same number the H2 props model uses. When present it is the Matchup Factor.
- **Rest** — the PLAYER'S OWN team's rest heading into tonight (not the opponent's), computed from
  game dates already on file — zero extra API cost. "⚠️ B2B" = second night of a back-to-back, a
  well-documented real fatigue risk. Deliberately separate from Matchup Factor/Score, which are
  entirely about the opponent's defense — rest is a different kind of risk, not another input into
  the same number. "—" means no recent game was found in the lookback window (start of season),
  reported honestly as unknown rather than assumed "well-rested."
- **Spread / Blowout Risk** — the player's OWN team's live game spread (negative = favorite, positive =
  underdog) and a simple ±10-point threshold flag on it. Needs the "📡 Fetch game spreads" button
  clicked once (a cheap, slate-wide fetch, cached — switching players/markets afterward doesn't
  re-fetch). NOT a claim about which specific player is affected: a wide spread means the
  favorite's stars risk reduced 4th-quarter minutes AND the underdog's bench risks extended run —
  read it alongside the player's own role (AvgMin), not as a directional adjustment to the player's number.
    """)

st.caption(C.for_audience(
    "Pace-, rest- and blowout-aware, and (NBA) position-level: the matchup and form here match Position "
    "Matchups and Matchup Lab. Still no individual-defender data or injury-driven usage changes on this page "
    "— those live on Position Matchups' Player props tab.",
    "Pace-, rest- and blowout-aware, and (NBA) position-level: the matchup and form here match the H2 props model "
    "behind Best Bets. No individual-defender data or injury-driven usage changes on this page — Best Bets' "
    "projections include those."))
