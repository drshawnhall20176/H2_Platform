"""
all_sports_views.py -- the 🌐 All sports versions of All picks and Live (Dec 4, owner: "yes" to every tab opening on
All sports where it means something).

  * picks(day)  -- every sport's playable picks and game lines in one list: the same saved boards, records and rules
                   as Today (todays_best.collect / winner_rows, customer_today.prop_picks / line_picks). Nothing is
                   recomputed per sport, so it costs what one Today view costs.
  * live()      -- a scoreboard of every league in progress (each league's feed is already cached and shared); a
                   league opens the full live page (win chance, fair lines, live props) for it.
Picking a league here is the same choice as the sidebar (sport_scope). Never raises into the page.
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Sequence

import pandas as pd
import pytz
import streamlit as st

ET = pytz.timezone("US/Eastern")
LIVE_LEAGUES = ("NBA", "NCAAMB", "NHL", "NFL", "NCAAF", "WNBA")


def league_buttons(keys: Sequence[str], key: str, note: str) -> None:
    """A row of league buttons under All sports: one opens that league's own view of the page."""
    import sport_scope as SC
    import sports
    st.caption(note)
    with st.container(horizontal=True, horizontal_alignment="left"):
        for k in keys:
            sp = sports.get(k)
            if sp is None:
                continue
            if st.button(f"{sp.icon} {sp.label}", key=f"{key}_{k}", type="secondary", width="content"):
                SC.choose(k)
                st.rerun()


# --------------------------------------------------------------------------- All picks
@st.cache_data(ttl=1800, show_spinner=False, max_entries=4)
def _boards(day: str, keys: tuple):
    import todays_best as TB
    best = TB.collect(day, list(keys))
    try:
        winners = TB.winner_rows(day)
    except Exception:                                           # noqa: BLE001
        winners = []
    return best.get("rows") or [], winners


@st.cache_data(ttl=3600, show_spinner=False)
def _tag_recs(sp):
    import pick_records as PR
    return PR.tag_records(sp)


@st.cache_data(ttl=3600, show_spinner=False)
def _lean_recs(lg):
    import pick_records as PR
    f = getattr(PR, "lean_records_fast", None)
    return f(lg) if f else PR.lean_records(lg)


def _screen(day: str, rows: List[Dict]) -> List[Dict]:
    try:
        import injury_check as IC
        if not IC.live_for(day):
            return rows
        return IC.screen(rows, lambda r: r.get("sport"), lambda r: r.get("player") or r.get("Player"))
    except Exception:                                           # noqa: BLE001
        return rows


def picks(day: str = None) -> None:
    import card_links as CL
    import components as C
    import customer_today as CT
    import sports
    day = day or datetime.now(ET).strftime("%Y-%m-%d")
    keys = tuple(s.key for s in sports.enabled_sports() if sports.in_season(s.key) and s.key in CT.PROPS_SPORTS)
    try:
        rows, winners = _boards(day, keys)
    except Exception:                                           # noqa: BLE001
        rows, winners = [], []
    rows = _screen(day, rows)
    props = CT.prop_picks(rows, records_for=_tag_recs, parse_time=C._kick_dt)
    lines = CT.line_picks(winners, records_for=_lean_recs, parse_time=C._kick_dt)
    pct = {"Chance": st.column_config.NumberColumn(format="percent")}
    C.section_header("🎯", f"Player picks — every sport ({len(props)})")
    if props:
        def _src(d):
            pick = str(d.get("Pick") or "").replace(" ⚠️ questionable", "")
            return next((r for r in rows if r.get("sport") == d.get("Sport") and r.get("pick") == pick), d)
        CL.table(pd.DataFrame(props), key="allpicks_props", items=[_src(d) for d in props],
                 open_fn=lambda r: CL.open_player(r.get("sport") or r.get("Sport") or "")(r),
                 hide_index=True, width="stretch", column_config=pct,
                 caption="Tick the box at the left of a row to open the player's card.")
    else:
        st.info("No player picks yet today. Boards are built through the day as the books post their lines.")
    C.section_header("🏟️", f"Game lines — every sport ({len(lines)})")
    if lines:
        CL.table(pd.DataFrame(lines), key="allpicks_lines", items=lines, open_fn=CL.open_game(lambda d: d.get("Sport")),
                 hide_index=True, width="stretch", column_config=pct,
                 caption="Tick the box at the left of a row to open the game card.")
    else:
        st.info("No playable game lines today.")
    league_buttons(keys, "allpicks_league", "Pick a league for its full board — ranked by conviction, with the "
                                            "reasoning and time slots:")


# --------------------------------------------------------------------------- Live
@st.cache_data(ttl=25, show_spinner=False)
def _games(lg: str, day):
    import live_games as LG
    return LG.games(lg, day)


def _row(g: Dict, lg: str) -> Dict:
    def n(x):
        try:
            return f"{float(x):g}"
        except (TypeError, ValueError):
            return "—"
    return {"Sport": lg, "Game": f"{g.get('away')} @ {g.get('home')}",
            "Score": f"{n(g.get('away_score'))} – {n(g.get('home_score'))}", "Status": g.get("detail") or ""}


def live(leagues: Sequence[str] = None) -> None:
    import card_links as CL
    import components as C
    import sports
    leagues = [k for k in (leagues or LIVE_LEAGUES) if sports.get(k) and sports.in_season(k)]
    today = datetime.now(ET).date()

    @st.fragment(run_every=60)
    def _board():
        now, later, done = [], [], []
        for lg in leagues:
            try:
                gs = _games(lg, today) or []
            except Exception:                                   # noqa: BLE001
                gs = []
            for g in gs:
                (now if g.get("state") == "in" else later if g.get("state") == "pre" else done).append((lg, g))
        C.section_header("🔴", f"In progress — every league ({len(now)})")
        if now:
            CL.auto_table(pd.DataFrame([_row(g, lg) for lg, g in now]), key="live_all_now", hide_index=True,
                          width="stretch")
        else:
            st.info("No games in progress right now.")
        if later:
            first = {}
            for lg, g in later:
                k = C._kick_dt(g.get("kickoff"))
                if k and (lg not in first or k < first[lg]):
                    first[lg] = k
            st.caption("Later today: " + " · ".join(
                f"{sports.get(lg).icon} {lg} {sum(1 for x, _ in later if x == lg)} games"
                + (f" from {first[lg].astimezone(ET).strftime('%-I:%M %p')}" if lg in first else "")
                for lg in leagues if any(x == lg for x, _ in later)))
        if done:
            with st.expander(f"Final today ({len(done)})"):
                CL.auto_table(pd.DataFrame([_row(g, lg) for lg, g in done]), key="live_all_done", hide_index=True,
                              width="stretch")
        st.caption("Scores update every minute.")
    _board()
    league_buttons(leagues, "live_league_btn", "Pick a league for live win chances, projected finals, fair live "
                                               "lines and live player props:")
