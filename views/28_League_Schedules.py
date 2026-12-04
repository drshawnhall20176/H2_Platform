"""
League Schedules — a real, standalone season/week (or day-by-day) schedule browser for
whichever sport is currently active. Its own process, on purpose, per direct request: this page
reads real schedule data and displays it, full stop. It never writes anything to session_state
beyond the sport selector (the SAME session_state["sport"] key Home.py's own tabs already use --
switching sport here changes it everywhere else too, by design, not a page-local copy of it) and
its own local widget state. Never touches best_bets_data/build_mlb_board or any sport's own
build_best_bets, never feeds a projection, a conviction, a grade, or the calibration feedback
loop. If this page's own schedule fetch fails or a sport has no schedule source at all, every
other page keeps working exactly as it did before this page existed.

SPORT TABS, REUSING HOME.PY'S OWN REAL PATTERN, NOT A SEPARATE ONE -- added directly on request.
Same st.session_state["sport"] key, same button-row layout, so picking a sport here and picking
one on Home.py (or the sidebar) are the exact same action, never two competing sources of truth
for "which sport is active."

CONFERENCE/DIVISION GROUPING, REUSING schedule_board.py + components.todays_schedule_board --
added directly on request, NOT reimplemented here. Those two already do this correctly (real
per-sport conference/division reference tables, real lineup-confirmation status for MLB, a real
"Other" bucket for any team missing from the reference data rather than silently dropped) for
MLB/NBA/WNBA/NFL/NCAAF/NCAAMB (schedule_board.SUPPORTED_SPORTS) -- NCAAMB added directly on
request too, using that SAME "Other" bucket rather than a fabricated 350+-team conference table
(see schedule_board.py's own module docstring for the full reasoning). This page's own earlier,
simpler flat-list rendering below is now a purely DEFENSIVE fallback -- every sport in this
platform's registry that has a real get_schedule is also in schedule_board.SUPPORTED_SPORTS as of
this fix, so there's no currently-reachable case for it, but it's kept (rather than deleted) for
a future sport that gains get_schedule before schedule_board.py is updated for it -- the same
"never silently disappears, lands somewhere reasonable" posture streamlit_app.py's own SECTION_OF
catch-all already uses elsewhere on this platform.

TWO GENUINELY DIFFERENT REAL SHAPES, HANDLED EXPLICITLY, NOT PAPERED OVER: NFL/NCAAF's own
get_schedule(season) returns a WHOLE SEASON at once (these sports play once a week, so "browse
by week" is the real, natural unit) -- schedule_board.todays_schedule is scoped to ONE calendar
date, so a selected week's real games (which span several real dates -- Thu/Sun/Mon for NFL) are
fetched one date-call per real date in that week (each already cached at its own 300s TTL) and
merged before rendering, not reimplemented as a new fetch path. MLB/WNBA/NBA's own
get_schedule(date_str) returns ONE DAY at a time, matching schedule_board's own contract exactly,
no merge needed.
"""

import card_links as _cl  # Dec 2: every table opens its player / game card
import streamlit as st
import components as C
from datetime import datetime
import pytz

import sports
import schedule_board as SB

eastern = pytz.timezone("US/Eastern")
game_dt = sports.game_dt

C.base_css()
C.hero_banner("📅", "League Schedules", "Real season schedules, browsed by whichever league you pick below")

# ----------------------------------------------------------------- sport tabs (Home.py's own pattern)
st.divider()
try:
    _owner = st.secrets.get("AUDIENCE", "owner") == "owner"
except Exception:                                               # noqa: BLE001
    _owner = True
# Nov 18: the same list the Home sport picker offers -- in-season leagues plus the labs (Tennis, International
# Hoops, Soccer). The page used enabled_sports() alone, so the labs never showed here.
live = sports.selectable_sports(_owner)
keys = [s.key for s in live]
current = st.session_state.get("sport", sports.DEFAULT_SPORT)
if current not in keys:
    current = sports.default_selectable(_owner) if keys else sports.DEFAULT_SPORT

import sport_scope as _SC  # noqa: E402                          Dec 4 (owner): "there is no All Sports selection"
_all = _SC.current() in (_SC.ALL, _SC.MANY)

C.section_header("🏟", "Select League")
with st.container(horizontal=True, horizontal_alignment="left"):
    if st.button("🌐 All sports", key="league_sched_sport_btn_all", type="primary" if _all else "secondary",
                 width="content"):
        _SC.choose(_SC.ALL)
        st.rerun()
    for s in live:
        if st.button(f"{s.icon} {s.label}", key=f"league_sched_sport_btn_{s.key}",
                     type="primary" if (not _all and current == s.key) else "secondary", width="content"):
            _SC.choose(s.key)                                   # the same choice as the sidebar picker
            st.rerun()


def _count(x) -> int:
    """Games in a schedule_board result (groups nest conference -> division -> games)."""
    if isinstance(x, dict):
        return sum(_count(v) for k, v in x.items() if k != "has_divisions")
    if isinstance(x, (list, tuple)):
        return sum(1 if isinstance(g, dict) and ("home" in g or "away" in g or "home_team" in g) else _count(g)
                   for g in x)
    return 0


if _all:                                                        # Dec 4 (owner): one day, every league that plays
    _day = st.date_input("Date", datetime.now(eastern), key="ls_all_day")
    _ds = _day.strftime("%Y-%m-%d")
    _shown = 0
    for s in live:
        if s.key not in SB.SUPPORTED_SPORTS:
            continue
        try:
            _res = SB.todays_schedule(s.key, _ds)
        except Exception:                                       # noqa: BLE001
            _res = None
        if not _res or not _count(_res):
            continue
        _shown += 1
        C.todays_schedule_board(_res, s.icon, s.label, heading=f"{s.icon} {s.label} — {_ds}")
    if not _shown:
        st.info(f"No games scheduled in any league for {_ds}.")
    st.caption("Pick a league above for its full season, week by week, and its game cards.")
    st.divider()
    st.caption("Read-only schedule data — this page doesn't feed any projection, pick, grade, or "
               "the calibration feedback loop. It's its own process, not part of the model pipeline.")
    st.stop()

# ----------------------------------------------------------------- the labs (Nov 18): Tennis, International Hoops, Soccer
if current in sports.LAB_SPORTS:
    import pandas as pd
    import lab_schedule as LS

    _lab = sports.LAB_SPORTS[current]
    st.divider()

    @st.cache_data(ttl=600, show_spinner="Loading schedule...", max_entries=16)
    def _lab_games(sport_key_inner: str):
        return LS.load(sport_key_inner)

    _by_league = _lab_games(current)
    _today = datetime.now(eastern).date()
    _days = sorted({d for ps in _by_league.values() for p in ps if (k := LS.kickoff_et(p)) and (d := k.date()) >= _today})
    _days = _days or [_today]
    c1, c2 = st.columns([1, 2])
    _day = c1.selectbox("Date", _days, key=f"ls_lab_day_{current}",
                        format_func=lambda d: "Today" if d == _today else (f"Tomorrow ({d:%a %b %-d})" if (d - _today).days == 1 else f"{d:%a %b %-d}"))
    _rows = LS.rows(current, _by_league, _day)
    if current != "TENNIS":
        _names = sorted({r["League"] for r in _rows})
        _pick = c2.selectbox("League", ["All leagues"] + _names, key=f"ls_lab_league_{current}_{_day}")
        if _pick != "All leagues":
            _rows = [r for r in _rows if r["League"] == _pick]
    if not _rows:
        st.info(f"No {_lab.label} games on the schedule for {_day:%a %b %-d}. "
                + ("Soccer and international hoops list only leagues playing today or tomorrow; the list refreshes "
                   "every few hours." if current != "TENNIS" else "The tennis list refreshes every few hours."))
        st.stop()
    st.markdown(f"#### {_lab.icon} {_lab.label} — {_day:%a %b %-d}")
    st.caption(f"{len(_rows)} game(s), earliest first. Times are US Eastern.")
    _cl.auto_table(pd.DataFrame([{k: v for k, v in r.items() if k != "_ko"} for r in _rows]),
                 hide_index=True, width="stretch")
    st.stop()

_active = sports.REGISTRY.get(current)
if not _active:
    st.stop()
E = _active.engine
st.divider()

if not hasattr(E, "get_schedule"):
    st.info(f"No real schedule data source is wired up for {_active.label} yet."
           + (" Head to **UFC Fight Card** for tonight's real card." if _active.key == "UFC" else ""))
    st.stop()

WEEKLY_SPORTS = {"NFL", "NCAAF"}   # see this file's own module docstring for the real reasoning


# ----------------------------------------------------------------- fallback flat renderer (defensive; no currently-reachable case, see module docstring)
def _team(g: dict, side: str) -> str:
    return g.get(f"{side}_name") or g.get(f"{side}_team") or "?"


def _score(g: dict, side: str):
    return g.get(f"{side}_score") if g.get(f"{side}_score") is not None else g.get(f"{side}_points")


def _render_game_flat(g: dict):
    home, away = _team(g, "home"), _team(g, "away")
    hs, as_ = _score(g, "home"), _score(g, "away")
    raw_date = g.get("game_date") or g.get("start_date")
    dt = game_dt(raw_date)
    when = dt.strftime("%a %-I:%M %p ET") if dt else (raw_date or "TBD")
    status = g.get("status") or g.get("status_detail") or ""
    line = f"**{away} @ {home}**  ·  {when}"
    if hs is not None and as_ is not None:
        line += f"  ·  {away} {as_:g} – {home} {hs:g}"
    if status:
        line += f"  ·  _{status}_"
    st.markdown(line)


def _slot_filter(result, key: str):
    return C.schedule_slot_filter(result, key)


def _merge_schedule_results(results: list) -> dict:
    """Merges several schedule_board.todays_schedule() results (one per real calendar date
    within a selected week) into one combined grouped/other/has_divisions structure -- needed
    because todays_schedule() itself is scoped to ONE date, but an NFL/NCAAF week spans several
    real ones. Reuses todays_schedule() completely as-is per date; this only combines the
    already-correct per-date results, no grouping logic reimplemented here."""
    merged_grouped: dict = {}
    merged_other: list = []
    has_divisions = False
    for r in results:
        if r is None:
            continue
        has_divisions = has_divisions or r["has_divisions"]
        for conf, divs in r["grouped"].items():
            merged_grouped.setdefault(conf, {})
            for div, gs in divs.items():
                merged_grouped[conf].setdefault(div, []).extend(gs)
        merged_other.extend(r["other"])
    return {"grouped": merged_grouped, "other": merged_other, "has_divisions": has_divisions}


rich = current in SB.SUPPORTED_SPORTS

if current in WEEKLY_SPORTS:
    season = st.number_input("Season", min_value=2015, max_value=2100, value=datetime.now().year, step=1)

    @st.cache_data(ttl=3600, show_spinner="Loading season schedule...")
    def load_schedule(sport_key_inner: str, season_inner: int):
        # sport_key_inner is a REAL, CONFIRMED FIX, not the original design: this function used
        # to close over the page-level E (this sport's engine module) without taking the sport
        # itself as an argument -- Streamlit's cache_data keys purely on a function's own
        # arguments, never on outer/closure variables, so NFL and NCAAF (both WEEKLY_SPORTS,
        # both commonly the same real season number) silently collided in the cache: whichever
        # was loaded first in a session got reused for the OTHER sport too, mislabeled, until the
        # 3600s TTL expired. Confirmed directly from a real report: the NCAAF tab was showing
        # NFL's own real schedule. Every relevant piece of state a cached function's result
        # actually depends on must be a real argument to it -- E was never safe to close over here.
        return sports.get(sport_key_inner).engine.get_schedule(int(season_inner))

    schedule = load_schedule(current, season)
    if not schedule:
        st.info(f"No real schedule data available for the {int(season)} {_active.label} season yet.")
        st.stop()

    weeks = sorted({g["week"] for g in schedule if g.get("week") is not None})
    if not weeks:
        st.info("Real schedule data loaded, but no week numbers were present on it.")
        st.stop()

    today_str = datetime.now(eastern).strftime("%Y-%m-%d")
    default_week = E._resolve_week(schedule, today_str) if hasattr(E, "_resolve_week") else None
    default_idx = weeks.index(default_week) if default_week in weeks else 0
    week = st.selectbox("Week", weeks, index=default_idx)

    games = [g for g in schedule if g.get("week") == week]
    date_field = "game_date" if current == "NFL" else "start_date"   # real, confirmed per-sport field name
    if current == "NFL":
        real_dates = sorted({g[date_field] for g in games if g.get(date_field)})   # NFL's own field is date-only already
    else:
        real_dates = sorted({dt.strftime("%Y-%m-%d") for g in games if (dt := game_dt(g.get(date_field)))})

    if rich and real_dates:
        with st.spinner(f"Loading Week {week}..."):
            results = [SB.todays_schedule(current, d) for d in real_dates]
        merged = _slot_filter(_merge_schedule_results(results), f"ls_slot_{current}_{week}")
        C.todays_schedule_board(merged, _active.icon, _active.label,
                                heading=f"Week {week}, {int(season)} — {_active.label} Schedule")
        try:                                                    # Nov 25 (owner): each game opens its game card
            import card_links as _CL
            _CL.game_buttons(current, datetime.now(eastern).strftime("%Y-%m-%d"), "🃏 Game cards (this week's board)")
        except Exception:                                       # noqa: BLE001
            pass
    else:
        games.sort(key=lambda g: g.get("game_date") or g.get("start_date") or "")
        st.caption(f"{len(games)} game(s) — Week {week}, {int(season)}")
        for g in games:
            _render_game_flat(g)
        try:
            import card_links as _CL
            _CL.game_buttons(current, datetime.now(eastern).strftime("%Y-%m-%d"), "🃏 Game cards (this week's board)")
        except Exception:                                       # noqa: BLE001
            pass

else:
    target = st.date_input("Date", datetime.now(eastern))
    date_str = target.strftime("%Y-%m-%d")

    if rich:
        with st.spinner("Loading schedule..."):
            result = SB.todays_schedule(current, date_str)
        result = _slot_filter(result, f"ls_slot_{current}_{date_str}")
        C.todays_schedule_board(result, _active.icon, _active.label,
                                heading=f"{date_str} — {_active.label} Schedule")
        try:                                                    # Nov 25 (owner): each game opens its game card
            import card_links as _CL
            _CL.game_buttons(current, date_str)
        except Exception:                                       # noqa: BLE001
            pass
    else:
        @st.cache_data(ttl=300, show_spinner="Loading schedule...")
        def load_schedule_for_date(sport_key_inner: str, date_str_inner: str):
            # sport_key_inner: same real, confirmed fix as load_schedule above -- never close
            # over the page-level E across a sport switch inside a cached function.
            return sports.get(sport_key_inner).engine.get_schedule(date_str_inner)

        games = load_schedule_for_date(current, date_str)
        if not games:
            st.info(f"No {_active.label} games scheduled for {date_str}.")
            st.stop()
        games.sort(key=lambda g: g.get("game_date") or "")
        st.caption(f"{len(games)} game(s) — {date_str}")
        for g in games:
            _render_game_flat(g)
        try:
            import card_links as _CL
            _CL.game_buttons(current, date_str)
        except Exception:                                       # noqa: BLE001
            pass

st.divider()
st.caption("Read-only schedule data — this page doesn't feed any projection, pick, grade, or "
          "the calibration feedback loop. It's its own process, not part of the model pipeline.")
