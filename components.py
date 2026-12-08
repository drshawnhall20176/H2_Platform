"""
components.py — shared, reusable "commercial feel" layout components.

WHY THIS EXISTS: the platform's actual functionality has been real and deep for a long time, but
the visual presentation was running on default Streamlit widgets (st.metric, st.subheader) that
look like an internal tool, not a product. Added directly on request, using Command Center as the
first real proof of concept -- built as a SHARED module from the start, not page-specific inline
CSS, so the same visual language can extend to other pages later without rebuilding it each time.

A REAL, DELIBERATE CONSTRAINT worth stating plainly: raw HTML rendered via st.markdown cannot
wrap around other Streamlit widgets (st.dataframe, st.tabs, etc.) -- each call renders as its own
separate DOM node, not nested inside the previous one. That shapes everything here:
  - Fully self-contained elements (KPI tiles, section headers) ARE built as custom HTML, since
    they don't need to contain other Streamlit widgets.
  - Anything that needs to hold a table, tabs, or other widgets uses st.container(border=True) --
    Streamlit's own native mechanism, already stable, already gets rounded corners from this
    platform's own config.toml (baseRadius="medium") -- not a hand-rolled HTML wrapper that
    can't actually contain those widgets.

CSS RISK, STATED HONESTLY: base_css() below styles a couple of Streamlit's own internal
data-testid hooks (e.g. dataframe corners) for extra polish. These are reasonably stable,
well-known hooks, but they are still Streamlit internals, not a documented public API -- a future
Streamlit version could change them. If that happens, the CSS rule simply stops matching anything
(inert, not broken) -- the page keeps working, it just loses that specific polish until updated.
Nothing here targets fragile internals like the sidebar nav DOM.
"""

from __future__ import annotations

import base64
from datetime import datetime

import pytz
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import streamlit as st

_ASSETS_DIR = Path(__file__).parent / "assets"


@st.cache_resource(show_spinner=False)
def _b64_asset(filename: str) -> Optional[str]:
    """Base64-encoded bytes of a static file under assets/, cached for the life of the process
    (a real logo file never changes mid-session, so re-reading/re-encoding it on every hero_
    banner call across every rerun would be pure waste). Returns None if the file isn't there --
    hero_banner below must degrade to its original icon+title+subtitle look, not crash, if an
    asset is ever missing (e.g. a stripped-down deploy, or the file simply not committed)."""
    path = _ASSETS_DIR / filename
    if not path.exists():
        return None
    return base64.b64encode(path.read_bytes()).decode("ascii")


def hero_banner(icon: str, title: str, subtitle: str) -> None:
    """Dark gradient hero banner -- extracted from Command Center's own original inline CSS
    (already proven working there) into this shared module, so every page that wants this same
    "front door" treatment reuses the exact same visual language instead of each page
    duplicating and potentially drifting from its own copy of the CSS.

    Real H2 Sports logo (assets/h2_logo.png) rendered to the left of the title/subtitle stack --
    added directly on request. FAILS SAFE: if the asset is ever missing, this silently falls back
    to the original icon+title+subtitle layout with no logo slot at all, never a broken-image
    icon or a crash -- same fail-soft posture this module already uses everywhere else (base_css's
    own CSS-hook risk, the sidebar CSS removed after it was confirmed inert, etc.)."""
    logo_b64 = _b64_asset("h2_logo.png")
    logo_html = (f'<img src="data:image/png;base64,{logo_b64}" '
                f'style="height:56px;width:auto;flex-shrink:0;">' if logo_b64 else "")
    st.markdown(f"""
    <style>
    .h2-hero {{background:linear-gradient(110deg,#0f172a,#1e293b);padding:22px 26px;
              border-radius:14px;color:#f8fafc;margin-bottom:6px;display:flex;
              align-items:center;gap:18px;}}
    .h2-hero h1 {{margin:0;font-size:30px;letter-spacing:-0.5px;}}
    .h2-hero p {{margin:4px 0 0;color:#94a3b8;font-size:15px;}}
    </style>
    <div class="h2-hero">
      {logo_html}
      <div>
        <h1>{icon} {title}</h1>
        <p>{subtitle}</p>
      </div>
    </div>
    """, unsafe_allow_html=True)
    if needs_load_notice(title):
        load_notice()


def pipeline_chips(steps: List[str]) -> None:
    """Horizontal chain of pill-shaped step chips connected by arrows -- extracted from Command
    Center's own original "How every play is built" pipeline visualization into this shared
    module, same reasoning as hero_banner above. steps is rendered in order, left to right."""
    st.markdown("""
    <style>
    .pipe {display:inline-block;background:#1e293b;color:#e2e8f0;border:1px solid #334155;
           padding:6px 12px;border-radius:999px;margin:3px 4px;font-size:13px;}
    .pipe-arrow {color:#64748b;margin:0 2px;}
    </style>
    """, unsafe_allow_html=True)
    chips = f'<span class="pipe-arrow">→</span>'.join(f'<span class="pipe">{s}</span>' for s in steps)
    st.markdown(chips, unsafe_allow_html=True)


def wrapped_tab_picker(items: List[tuple], key: str, default_index: int = 0):
    """A tab-like selector that WRAPS to multiple rows instead of overflowing off-screen with a
    truncating ">" arrow, the way native st.tabs() does with many options. Built on st.pills
    (confirmed directly against Streamlit's own docs before using it: pills wrap to the next
    line by default when they overflow, the same real behavior st.container(horizontal=True)
    has, unlike st.tabs or st.columns which don't wrap at all).

    items: [(display_label, value), ...] -- same shape as the existing _TOP_TABS-style pattern
    already used for market tabs, so converting a call site is a straightforward swap, not a
    rewrite of the surrounding logic.

    required=True (fixed, not exposed as a parameter) matches real st.tabs() behavior: there's
    always exactly one selection, never a "nothing selected" state a caller would have to
    handle as a special case.

    Returns the VALUE (not the label) of the selected item -- caller checks this directly and
    renders only that one branch's content (see this function's own module docstring on why
    that's also more efficient than st.tabs, which computes every tab's content on every rerun
    whether it's visible or not)."""
    labels = [i[0] for i in items]
    values = {i[0]: i[1] for i in items}
    selected_label = st.pills(f"tab_picker_{key}", labels, default=labels[default_index],
                              required=True, key=key, label_visibility="collapsed")
    return values[selected_label]


# Nov 7: pages that read live data (sportsbook odds, box scores, every opponent's recent games) can take a while on the
# first load of the day; after that most of it is cached for 5-15 minutes. Said once, the same way, on each of them.
LIVE_DATA_PAGES = {
    "Analyst Desk", "Anytime TD Engine", "Best Bets", "Bullpen Watch", "Edge Board", "First Innings Totals", "Game Lab",
    "Game Script", "Game Watch", "Graded Picks", "H2 Sports — Dinger Engine", "Hot Hand Engine", "International Hoops",
    "Matchup Lab", "NCAAF Anytime TD Engine", "NCAAF Game Lab", "NCAAF Hot Hand Engine", "NCAAF Matchup Lab",
    "NCAAF Player Lines", "NCAAF QB Lab", "NFL Game Lab", "NFL Player Lines", "Pitching Lab", "Player Lines",
    "Postgame Review", "QB Lab", "Slip Lab", "Speculative Basket", "Suggested Parlays", "Tennis Lab", "UFC Fight Card",
    "Model Dashboard", "Retrospective", "Position Matchups", "Command Center", "League Schedules",
}
# Nov 27 (owner: too much text above the content; the pages are fast now): one short line
LOAD_NOTICE = "⏳ Live odds and game data — the first load after a quiet spell takes longer; then it's quick."


def needs_load_notice(title: str) -> bool:
    t = (title or "").strip()
    return any(t == p or t.startswith(p + " ") or t.startswith("H2 Sports — " + p) for p in LIVE_DATA_PAGES) \
        or t.startswith("H2 Sports — The Sports Trading Desk")


def load_notice() -> None:
    """The shared load-time disclaimer (one line, muted)."""
    st.caption(LOAD_NOTICE)


RECORDS_SINCE = "2026-11-01"   # Dec 8 (QC): "total" on every page means since this day (Dec 5 owner: total + yesterday)


def since_days(today=None) -> int:
    """Days from RECORDS_SINCE to today, for the records that read a day at a time."""
    from datetime import date as _d
    t = today or datetime.now(pytz.timezone("US/Eastern")).date()
    t = _d.fromisoformat(str(t)[:10]) if not isinstance(t, _d) else t
    return max(1, (t - _d.fromisoformat(RECORDS_SINCE)).days)


def since_label(start: str = RECORDS_SINCE) -> str:
    """'total, since 11/1' -- the one way every record names its window."""
    m, d = int(start[5:7]), int(start[8:10])
    return f"total, since {m}/{d}"


AFTER_HEADER = []   # Dec 8 (QC): the app's shared sport bar, drawn under the page's title like Today's (one-shot)


def page_header(icon: str, title: str, subtitle: str) -> None:
    """Lighter-weight page header for ordinary sub-pages -- replaces a plain st.title()+
    st.caption() pair with a consistent icon-badge treatment. Deliberately NOT the full
    gradient hero_banner() above -- that stays reserved for the two genuine "front door" pages
    (Home, Command Center) on purpose. A big gradient banner identically repeated at the top of
    20+ sub-pages would read as visual fatigue, not polish; this is the lighter, consistent
    alternative for everywhere else."""
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:14px;margin-bottom:2px;">
      <div style="font-size:32px;line-height:1;">{icon}</div>
      <div>
        <div style="font-size:27px;font-weight:800;letter-spacing:-0.5px;line-height:1.15;">{title}</div>
        <div style="font-size:14px;color:#9aa4b2;margin-top:2px;">{subtitle}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)
    if needs_load_notice(title):
        load_notice()
    # Nov 29 (grades plan 4): the same "How to read this page" fold under every page's header, chosen by the calling
    # page file's number (page_guides.py)
    try:
        import sys as _sys
        import page_guides as _PG
        _PG.show(_sys._getframe(1).f_code.co_filename)
    except Exception:                                                   # noqa: BLE001
        pass
    while AFTER_HEADER:                                                 # Dec 8 (QC): the sport bar sits under the
        try:                                                            # title on every page, as on Today
            AFTER_HEADER.pop(0)()
        except Exception:                                               # noqa: BLE001
            pass


def money_md(text) -> str:
    """Nov 11: Streamlit reads two "$" in one markdown string as a math formula ("+$5.65 ... $31.74" came out in a
    different, larger font). Escape them so dollar amounts render as plain text."""
    return str(text).replace("\\$", "$").replace("$", "\\$")


def base_css() -> None:
    """One-time, page-level CSS polish. Call once near the top of a page, after st.title/caption.
    Safe, self-contained rules only -- see this module's own docstring for the honest risk
    accounting on the couple of internal hooks used here."""
    st.markdown("""
    <style>
    /* Rounded, subtly-elevated dataframes -- a small but real step away from the flat default
       table look. Falls through harmlessly if this hook ever changes in a future Streamlit
       version; nothing else on the page depends on it. */
    [data-testid="stDataFrame"] {
        border-radius: 10px;
        overflow: hidden;
        box-shadow: 0 1px 3px rgba(0,0,0,0.12);
    }
    /* Tab strip: a bit more breathing room and a clearer active-tab indicator than the stock
       thin underline, closer to the denser, more deliberate tab styling both reference products
       use. */
    [data-testid="stTabs"] button[role="tab"] {
        padding: 8px 16px;
        font-weight: 600;
    }
    </style>
    """, unsafe_allow_html=True)


# Doink-style vibrant, distinct accent colors for KPI tiles -- deliberately NOT red/green for the
# neutral count-style tiles (games, plays, top lean), since red/green are reserved platform-wide
# for real data meaning (grades, RdYlGn gradients). Performance tiles (beat-close rate, CLV) use
# a SEPARATE, dynamic good/bad/neutral scheme instead -- see kpi_row's own "trend" parameter.
_KPI_PALETTE = ["#3b82f6", "#8b5cf6", "#f59e0b", "#06b6d4", "#ec4899"]
_TREND_COLOR = {"good": "#16a34a", "bad": "#dc2626", "neutral": "#6b7280"}


def kpi_row(items: List[dict]) -> None:
    """Doink-style row of vibrant, icon-led stat tiles -- replaces a plain st.columns()+st.metric()
    row. Each item: {"icon": str, "value": str, "label": str, "help": Optional[str],
    "trend": Optional["good"|"bad"|"neutral"]}.

    trend, when given, OVERRIDES the tile's accent color with a real good/bad/neutral color
    instead of the decorative palette -- for metrics where the color itself is real information
    (a positive CLV should look different from a negative one), not just visual variety. Omit
    trend for neutral counts (games, plays) where any color is purely decorative.

    Self-contained HTML by design (see this module's own docstring) -- no nested Streamlit
    widgets inside a tile, so this is safe to render as one block via st.markdown."""
    if not items:
        return
    cols_html = []
    for i, item in enumerate(items):
        color = _TREND_COLOR.get(item.get("trend"), _KPI_PALETTE[i % len(_KPI_PALETTE)])
        help_attr = f' title="{item["help"]}"' if item.get("help") else ""
        cols_html.append(f"""
        <div style="flex:1;min-width:140px;background:linear-gradient(135deg,{color}22,{color}0d);
                    border:1px solid {color}44;border-radius:12px;padding:14px 16px;"{help_attr}>
          <div style="font-size:22px;line-height:1;">{item.get('icon', '')}</div>
          <div style="font-size:24px;font-weight:650;margin-top:6px;color:{color};font-variant-numeric:tabular-nums;letter-spacing:-0.01em;">
            {item.get('value', '—')}
          </div>
          <div style="font-size:11.5px;color:#9aa4b2;margin-top:4px;text-transform:uppercase;letter-spacing:0.05em;font-weight:500;">{item.get('label', '')}</div>
        </div>""")
    st.markdown(
        f'<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:4px;">'
        f'{"".join(cols_html)}</div>',
        unsafe_allow_html=True)


def season_notice(sport_key: str, date_str: str) -> None:
    """Show sports.season_notice's early-season / preseason warning (when there is one) as an info box."""
    import sports
    msg = sports.season_notice(sport_key, date_str)
    if msg:
        st.info(msg)


def slate_scope(sport_key: str, key: str = "slate_scope") -> str:
    """The "Games shown" switch every football page carries: Selected date (default) or This week. Football slates
    are weekly, so a Saturday would otherwise list Tuesday's game first. Drawn only for NFL / NCAAF — every other
    sport's slate already is the picked date. The choice follows the user from page to page. Returns sports.SCOPE_*."""
    import sports
    if sport_key not in sports.WEEKLY_SLATE_SPORTS:
        return sports.SCOPE_DATE
    pref = st.session_state.get("_slate_scope_pref", sports.SCOPE_DATE)
    choice = st.radio("Games shown", list(sports.SCOPES), index=list(sports.SCOPES).index(pref) if pref in sports.SCOPES else 0,
                      horizontal=True, key=key,
                      help="Selected date: only the games kicking off on the date you picked. This week: every game in "
                           "that week (football slates are weekly).")
    st.session_state["_slate_scope_pref"] = choice
    return choice


def scope_items(sport_key: str, scope: str, items, date_of, date_str: str) -> list:
    """`items` narrowed to the picked date's games when the sport is a weekly-slate one and Selected date is on;
    every other sport (and This week) returns them untouched."""
    import sports
    if sport_key not in sports.WEEKLY_SLATE_SPORTS:
        return list(items or [])
    return sports.scope_filter(items, date_of, date_str, scope)


def scope_plays(sport_key: str, label: str, plays, meta, date_str: str, key: str = "slate_scope"):
    """The control + the narrowing for pages that work from a plays list and a per-game meta list (Best Bets, Graded
    Picks, Suggested Parlays, Speculative Basket, Highlights): returns (plays, meta) for the games in scope. If the
    picked date has no games but the week does, says so and stops the page."""
    import sports
    scope = slate_scope(sport_key, key=key)
    if sport_key not in sports.WEEKLY_SLATE_SPORTS:
        return plays, meta
    day_meta = sports.scope_filter(meta, lambda m: m.get("game_date"), date_str, scope)
    if meta and not day_meta:
        no_games_in_scope(label, date_str, len(meta))
        st.stop()
    labels = {m.get("label") for m in day_meta}
    return [p for p in plays if p.get("Game") in labels], day_meta


def scope_rows(sport_key: str, label: str, rows, date_str: str, key: str = "slate_scope", date_of=None) -> list:
    """The control + the narrowing for pages built on per-player rows that carry the game's start in `_game_date`
    (the Hot Hand / Anytime TD / Matchup Lab / Player Lines pages): returns the rows for the games in scope. If the
    picked date has no games but the week does, says so and stops the page."""
    import sports
    scope = slate_scope(sport_key, key=key)
    if sport_key not in sports.WEEKLY_SLATE_SPORTS:
        return rows
    date_of = date_of or (lambda r: r.get("_game_date"))
    kept = sports.scope_filter(rows, date_of, date_str, scope)
    if rows and not kept:
        no_games_in_scope(label, date_str, len({(r.get("GameLabel") or r.get("label"), date_of(r)) for r in rows}))
        st.stop()
    return kept


def scope_meta(sport_key: str, label: str, meta, date_str: str, key: str = "slate_scope") -> list:
    """The control + the narrowing for pages that pick a game from the slate's per-game meta (the Game Labs, QB
    Labs): returns the games in scope; stops the page with a hint when the picked date has none but the week does."""
    return scope_rows(sport_key, label, meta, date_str, key=key, date_of=lambda m: m.get("game_date"))


def scope_is_week(sport_key: Optional[str] = None) -> bool:
    """Whether the football week list is on right now (for labels that should then carry the weekday)."""
    import sports
    key = sport_key or sports.active_key()
    return key in sports.WEEKLY_SLATE_SPORTS and st.session_state.get("_slate_scope_pref") == sports.SCOPE_WEEK


def kickoff_label(dt, sport_key: Optional[str] = None) -> str:
    """A game's kickoff for a picker label: the weekday is added when the This-week list is showing."""
    import sports
    return sports.kickoff_text(dt, with_day=scope_is_week(sport_key))


def no_games_in_scope(sport_key_label: str, date_str: str, n_week: int) -> None:
    """The message when the picked date has no games but the week does."""
    st.info(f"No {sport_key_label} games kick off on {date_str}. Switch **Games shown** to **This week** to see the "
            f"{n_week} game(s) later or earlier that week, or pick another date.", icon="📅")


def section_header(icon: str, title: str, subtitle: Optional[str] = None,
                   color: str = "#1f6feb") -> None:
    """PropFinder-style dense section header: icon in a colored circular badge + bold title,
    replacing a plain st.subheader(). Purely decorative HTML, self-contained -- call this, then
    use normal st.* calls (st.dataframe, st.tabs, etc.) immediately after; this does NOT open a
    container those calls render inside (see this module's own docstring for why)."""
    sub_html = (f'<div style="font-size:13px;color:#9aa4b2;margin-top:2px;">{subtitle}</div>'
               if subtitle else "")
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:12px;margin:6px 0 10px 0;">
      <div style="background:{color};color:white;width:38px;height:38px;border-radius:10px;
                  display:flex;align-items:center;justify-content:center;font-size:19px;
                  flex-shrink:0;">{icon}</div>
      <div>
        <div style="font-size:19px;font-weight:750;line-height:1.15;">{title}</div>
        {sub_html}
      </div>
    </div>
    """, unsafe_allow_html=True)


def _team_logo_html(url: Optional[str]) -> str:
    """Small inline team logo on a light backdrop chip, or nothing at all when no URL is
    available/known -- never a broken-image icon. onerror hides the OUTER chip entirely on a
    404/bad URL (not just the image), so a failed logo never leaves an empty light square behind
    -- still a completely standard, stable HTML behavior, not a fragile internal hook.

    LIGHT BACKDROP ADDED DIRECTLY ON REQUEST, a real confirmed problem, not a style preference:
    several real team logos (Yankees, Tigers, other navy/black-primary marks) are predominantly
    dark-colored artwork with a transparent background -- dropped directly onto this platform's
    own dark row background, they were genuinely losing most of their contrast/visibility. A
    small light-gray rounded chip behind every logo guarantees contrast regardless of that
    specific team's own color palette, the same fix real sports apps use for exactly this reason."""
    if not url:
        return ""
    return (f'<span style="display:inline-flex;align-items:center;justify-content:center;'
           f'width:18px;height:18px;border-radius:5px;background:#eef0f3;flex-shrink:0;'
           f'margin-right:4px;vertical-align:middle;">'
           f'<img src="{url}" style="width:13px;height:13px;object-fit:contain;" '
           f'onerror="this.parentElement.style.display=\'none\'"></span>')


# Game-status badge colors -- a genuinely separate semantic dimension from the conference accent
# color or _TREND_COLOR's own good/bad/neutral judgment (a live game isn't "good", a final score
# isn't "bad") -- its own small, fixed map so it never accidentally collides with either.
_STATUS_STYLE = {
    "delayed": ("#f59e0b", "Delayed"),
    "canceled": ("#dc2626", "Canceled"),
    "in-progress": ("#16a34a", "Live"),
    "finished": ("#8b93a1", "Final"),
    # "scheduled" deliberately has no entry -- the time chip already communicates "upcoming",
    # a same-meaning "Scheduled" badge next to it would be pure redundancy, not new information.
}


def _status_badge_html(status: Optional[str]) -> str:
    """A small colored status badge for anything OTHER than 'scheduled' (see _STATUS_STYLE's own
    comment on why) -- empty string for scheduled/unknown, never a placeholder badge for the
    common case."""
    style = _STATUS_STYLE.get(status or "")
    if not style:
        return ""
    color, label = style
    return (f'<span style="font-size:11px;font-weight:700;white-space:nowrap;'
           f'background:{color}22;color:{color};padding:3px 8px;border-radius:6px;'
           f'border:1px solid {color}55;margin-left:6px;">{label}</span>')


def _lineup_dot_html(confirmed: Optional[bool]) -> str:
    """One red-or-green dot -- green when confirmed, red otherwise. Split out from
    _lineup_bubble_html below so the legend (see _lineup_legend_html) can reuse the EXACT same
    dot styling instead of a second, potentially-drifting copy."""
    color = _TREND_COLOR["good"] if confirmed else _TREND_COLOR["bad"]
    return (f'<span style="width:8px;height:8px;border-radius:50%;background:{color};'
           f'display:inline-block;"></span>')


def _lineup_bubble_html(g: dict) -> str:
    """H:/A: red-or-green dots showing whether each side's REAL starting lineup is officially
    posted yet (green) or still just this platform's own projection (red) -- MLB only right now,
    see schedule_board.py's own module notes on why other sports don't have a confirmed signal
    for this yet. Empty string entirely when both sides are None (not applicable for this sport),
    so nothing renders instead of a pair of misleading always-red dots."""
    home_c, away_c = g.get("home_lineup_confirmed"), g.get("away_lineup_confirmed")
    if home_c is None and away_c is None:
        return ""
    return (f'<span style="display:inline-flex;align-items:center;gap:4px;font-size:10.5px;'
           f'color:#9aa4b2;font-weight:600;white-space:nowrap;">H: {_lineup_dot_html(home_c)}'
           f'<span style="margin-left:8px;">A:</span> {_lineup_dot_html(away_c)}</span>')


def _lineup_legend_html() -> str:
    """One-line legend explaining the H:/A: bubbles -- added directly on request, shown once per
    Today's Schedule section (see todays_schedule_board), not per conference box, and only when
    at least one game in the result actually carries real lineup data (no point explaining a
    bubble that isn't on screen for this sport)."""
    return (f'<div style="font-size:11.5px;color:#9aa4b2;margin:2px 0 10px 2px;">'
           f'{_lineup_dot_html(True)}&nbsp;Lineup officially posted&nbsp;&nbsp;&nbsp;'
           f'{_lineup_dot_html(False)}&nbsp;Not yet confirmed (showing projected roster)</div>')


# Grid column widths shared by the header row, every division-label row, and every game row in a
# conference box, so Teams/Time/Roster Status/Location genuinely align down the page instead of
# each row sizing itself independently -- directly reported feedback that the previous flex-based
# layout looked "ragged" once team-name lengths varied row to row. Roster Status is its own
# narrower column ONLY for sports that actually have lineup data (see show_roster below) -- no
# empty column for sports that never populate it.
#
# TEAMS GIVEN MUCH MORE OF THE FLEXIBLE WIDTH (3.2fr vs Location's 1fr) -- real, confirmed
# problem, not a style choice: full team names on both sides plus two logos were getting cut off
# with an ellipsis at the old, closer-to-even ratio. Location loses relative width in the trade,
# but venue names were already truncating at the old width too, so it's a real net improvement
# for the column that actually needs the room.
_GRID_COLS_WITH_ROSTER = "minmax(160px,2.4fr) 78px 92px minmax(90px,1.4fr)"
_GRID_COLS_NO_ROSTER = "minmax(160px,2.4fr) 78px minmax(90px,1.4fr)"
_TIME_COL, _TIME_COL_DAY = "108px", "138px"


def _grid_row(columns: str, cells: List[str], extra_style: str = "") -> str:
    """One grid row (header, division label, or game) using the SAME grid-template-columns as
    every other row in this conference box -- each row is its own small grid container, but
    because they all share an identical column template, the column boundaries line up visually
    down the page without needing one unified mega-grid across division boundaries. Single-line,
    deliberately -- see _schedule_game_row's own docstring for the real, confirmed reason
    (multiple rows get joined together into one st.markdown() call; embedded newlines in that
    joined string get misread by the markdown renderer as an indented code block)."""
    cells_html = "".join(cells)
    return (f'<div style="display:grid;grid-template-columns:{columns};align-items:center;'
           f'gap:10px;{extra_style}">{cells_html}</div>')


def _schedule_header_html(columns: str, show_roster: bool) -> str:
    """Column header row (Teams / Time / [Roster Status] / Location) -- added directly on
    request so the schedule genuinely reads as an aligned table, not just a list that happens to
    have consistent-ish spacing. Labels centered within their own column, also on request --
    each header <span> becomes a grid item (stretches to fill its column width the same as any
    other grid item), so text-align:center centers the label text within that full column, not
    just within the label's own short text width."""
    label_style = ('display:block;text-align:center;font-size:10.5px;font-weight:700;'
                  'color:#6b7280;text-transform:uppercase;letter-spacing:0.5px;')
    cells = [f'<span style="{label_style}">Teams</span>', f'<span style="{label_style}">Time</span>']
    if show_roster:
        cells.append(f'<span style="{label_style}">Roster Status</span>')
    cells.append(f'<span style="{label_style}">Location</span>')
    return _grid_row(columns, cells, extra_style="padding:0 10px 6px;border-bottom:1px solid #262b33;margin-bottom:4px;")


def _schedule_game_row(g: dict, color: str, columns: str, show_roster: bool, with_day: bool = False) -> str:
    """One game's self-contained HTML row, laid out as grid cells matching the shared column
    template (see _GRID_COLS_WITH_ROSTER/_GRID_COLS_NO_ROSTER and _schedule_header_html) so it
    genuinely aligns under the header instead of each row sizing its own content independently.
    color is the SAME accent color assigned to this game's conference (see todays_schedule_board)
    -- carries the conference's own color through to the row level via the same alpha-blended-
    background technique kpi_row already uses, rather than introduce an unrelated new color
    scheme. Also carries a real game-status badge (Live/Delayed/Canceled/Final -- see
    _STATUS_STYLE), inline next to the time.

    BUILT AS A SINGLE-LINE STRING, DELIBERATELY -- a real, confirmed rendering bug, not a style
    choice: many of these rows get joined together (see todays_schedule_board's own rows =
    "".join(...)) into ONE st.markdown() call. A pretty-printed, multi-line/indented f-string
    gets misread by the markdown renderer once several are concatenated -- deeply-indented inner
    lines get treated as an indented Markdown code block and leak as literal escaped text instead
    of rendering as HTML."""
    if g.get("time_known") and g.get("dt") is not None:
        time_str = g["dt"].strftime("%a %-I:%M %p ET" if with_day else "%-I:%M %p ET")
    elif g.get("dt") is not None:
        # A REAL, CONFIRMED FIX, not the original design: NCAAF's own start_time_tbd case still
        # carries a real, parsed dt (the DATE parses fine even when the specific kickoff time
        # doesn't) -- this used to fall straight through to a bare "Time TBD" below, discarding
        # a real date that was already sitting right there on the dict. Shows the real date,
        # honestly labeled TBD for the time specifically, not the date too.
        time_str = g["dt"].strftime("%a %-m/%-d") + " · Time TBD"
    elif g.get("date_str"):
        # NFL's own real case: dt is always None here (date-only field, can't safely parse a
        # time -- see schedule_board._nfl_games' own comment), but a real YYYY-MM-DD string is
        # still available and was being silently discarded before this fix.
        try:
            time_str = datetime.strptime(g["date_str"], "%Y-%m-%d").strftime("%a %-m/%-d") + " · Time TBD"
        except (ValueError, TypeError):
            time_str = "Time TBD"
    else:
        time_str = "Time TBD"
    away_logo = _team_logo_html(g.get('away_logo'))
    home_logo = _team_logo_html(g.get('home_logo'))
    away_name = g.get('away', '?')
    home_name = g.get('home', '?')
    teams_cell = (
        f'<div style="font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">'
        f'{away_logo}<span style="font-weight:600;">{away_name}</span>'
        '<span style="color:#6b7280;margin:0 4px;">@</span>'
        f'{home_logo}<span style="font-weight:600;">{home_name}</span></div>'
    )
    time_cell = (
        f'<div><span style="font-size:11.5px;font-weight:700;white-space:nowrap;background:{color}1e;'
        f'color:{color};padding:3px 9px;border-radius:6px;">{time_str}</span>'
        f'{_status_badge_html(g.get("status"))}</div>'
    )
    cells = [teams_cell, time_cell]
    if show_roster:
        cells.append(f'<div>{_lineup_bubble_html(g)}</div>')
    venue_cell = (f'<div style="font-size:11.5px;color:#9aa4b2;overflow:hidden;'
                 f'text-overflow:ellipsis;white-space:nowrap;">{g.get("venue") or ""}</div>')
    cells.append(venue_cell)
    return _grid_row(columns, cells,
                     extra_style="padding:8px 10px;border-radius:8px;margin-bottom:3px;"
                                "background:rgba(255,255,255,0.025);")


def todays_schedule_board(result: Optional[dict], icon: str, label: str,
                          heading: Optional[str] = None) -> None:
    """Renders schedule_board.todays_schedule()'s own return shape -- conference (and division,
    where that data exists) sections, each game sorted chronologically within its group. result
    is None for a sport schedule_board.py doesn't cover (NCAAMB, UFC) or that had a live fetch
    error already absorbed upstream -- the caller should check for None and simply not call this
    at all rather than render an empty section, same "hidden, not shown broken" posture used
    elsewhere on this platform. Renders a plain, honest "no games today" message for a real empty
    schedule (a legitimate off-day), which IS worth showing, unlike a None result.

    heading: None (the default) preserves the exact original "Today's {label} Schedule" text --
    Home.py's own real usage always shows today, so that wording is still correct there. Added
    directly on request for League Schedules, which lets a person browse ANY real date/week, not
    just today -- passing an explicit heading (e.g. "Aug 12, 2026 — MLB Schedule") there avoids
    the real, confusing "Today's Schedule" header sitting above a genuinely different date.

    CONFERENCE BOXES LAID OUT SIDE BY SIDE, not stacked full-width -- directly reported feedback:
    stacking wasted real estate on a wide screen, and would get genuinely painful for a many-
    conference sport (NCAAF: up to ~10 conferences full-width would mean 10 screens of scrolling
    just to see today's whole slate). Up to 3 conferences per row -- exactly fills one row for
    every 2-conference sport here (MLB/NBA/NFL/WNBA), and wraps into multiple rows for NCAAF
    without going so narrow that a game row's team names + time chip stop fitting comfortably.

    EVERY ROW (header, division label, game) IN A CONFERENCE BOX SHARES THE SAME GRID COLUMN
    TEMPLATE -- added directly on request, so Teams/Time/Roster Status/Location genuinely align
    down the page instead of each row sizing its own content independently (the previous flex-
    based layout looked "ragged" once team-name lengths varied row to row). Roster Status is its
    own column ONLY when at least one game in the whole result actually carries lineup data
    (checked once, up front) -- no empty column for a sport that never populates it.

    Each conference gets one color, cycled from _KPI_PALETTE -- the SAME palette kpi_row already
    uses for decorative-but-distinguishing variety (not the red/green/yellow reserved platform-
    wide for real win/loss data meaning). That color carries through to the division label and
    every game's time chip underneath it, so the section reads as one coherent design instead of
    plain, uncolored text rows -- matching the "commercial feel" component language established
    everywhere else on this platform, not a separately-styled, flatter-looking bolt-on."""
    if result is None:
        return
    section_header(icon, heading if heading is not None else f"Today's {label} Schedule")

    grouped = result["grouped"]
    other = result["other"]
    has_divisions = result["has_divisions"]

    if not grouped and not other:
        st.caption("No games scheduled today.")
        return

    # Checked ONCE across the whole result, not per conference/game -- a sport either has real
    # lineup data or it doesn't, so the Roster Status column (and its legend) should be all-or-
    # nothing for this render, not flicker in and out box to box.
    # Nov 18 (owner): every group earliest to latest -- a football week merges several dates, so each list is sorted
    # again here, and when the games span more than one day the time shows its day ("Fri 7:30 PM ET"): a Friday night
    # game at the top of a Saturday list otherwise reads as out of order.
    def _when(g):
        dt = g.get("dt")
        return (dt is None and not g.get("date_str"), dt.isoformat() if dt is not None else (g.get("date_str") or ""),
                g.get("away") or "")
    for divs in grouped.values():
        for k in list(divs):
            divs[k] = sorted(divs[k], key=_when)
    other = sorted(other, key=_when)
    all_games = [g for divs in grouped.values() for gs in divs.values() for g in gs] + other
    days = {(g["dt"].date() if g.get("dt") is not None else g.get("date_str")) for g in all_games
            if g.get("dt") is not None or g.get("date_str")}
    with_day = len(days) > 1
    show_roster = any(g.get("home_lineup_confirmed") is not None
                      or g.get("away_lineup_confirmed") is not None for g in all_games)
    columns = _GRID_COLS_WITH_ROSTER if show_roster else _GRID_COLS_NO_ROSTER
    # Nov 18 (owner: "the time and location fields run together"): the time chip ("12:00 PM ET", or "Sat 12:00 PM ET"
    # on a multi-day week) was wider than its 78px column and spilled into Location. The column fits the chip now.
    columns = columns.replace(" 78px ", f" {_TIME_COL_DAY if with_day else _TIME_COL} ", 1)

    if show_roster:
        st.markdown(_lineup_legend_html(), unsafe_allow_html=True)

    def _render_conference(conf: str, color: str) -> None:
        with st.container(border=True):
            st.markdown(
                f'<div style="display:inline-block;background:{color}22;border:1px solid '
                f'{color}55;color:{color};padding:4px 12px;border-radius:8px;font-weight:700;'
                f'font-size:13px;letter-spacing:0.3px;margin-bottom:10px;">{conf}</div>',
                unsafe_allow_html=True)
            st.markdown(_schedule_header_html(columns, show_roster), unsafe_allow_html=True)
            divisions = grouped[conf]
            if has_divisions:
                for div in sorted(k for k in divisions.keys() if k is not None):
                    st.markdown(
                        _grid_row(columns,
                                 [f'<span style="grid-column:1/-1;font-size:11px;color:{color};'
                                  f'opacity:0.9;font-weight:700;text-transform:uppercase;'
                                  f'letter-spacing:0.6px;">{div}</span>'],
                                 extra_style="margin:8px 0 4px;"),
                        unsafe_allow_html=True)
                    rows = "".join(_schedule_game_row(g, color, columns, show_roster, with_day)
                                   for g in divisions[div])
                    st.markdown(rows, unsafe_allow_html=True)
            else:
                # No division level for this sport (WNBA/NCAAF) -- every game for this
                # conference lives under the single None key group_games always uses.
                rows = "".join(_schedule_game_row(g, color, columns, show_roster, with_day)
                               for g in divisions.get(None, []))
                st.markdown(rows, unsafe_allow_html=True)

    confs = sorted(grouped.keys())
    per_row = 3
    for row_start in range(0, len(confs), per_row):
        row_confs = confs[row_start:row_start + per_row]
        cols = st.columns(len(row_confs))
        for col, conf in zip(cols, row_confs):
            i = confs.index(conf)
            with col:
                _render_conference(conf, _KPI_PALETTE[i % len(_KPI_PALETTE)])

    if other:
        # Deliberately the neutral trend gray, not another palette color -- "Other" is a real
        # gap being surfaced honestly (see schedule_board.py), not a real grouped category that
        # deserves equal visual billing with AL/NL, Eastern/Western, etc.
        gray = _TREND_COLOR["neutral"]
        with st.container(border=True):
            st.markdown(
                f'<div style="display:inline-block;background:{gray}22;border:1px solid '
                f'{gray}55;color:{gray};padding:4px 12px;border-radius:8px;font-weight:700;'
                f'font-size:13px;letter-spacing:0.3px;margin-bottom:10px;">Other</div>',
                unsafe_allow_html=True)
            st.caption("Home team not in this platform's own conference/division reference "
                      "table yet (a real gap, not a hidden game) -- still shown below.")
            st.markdown(_schedule_header_html(columns, show_roster), unsafe_allow_html=True)
            rows = "".join(_schedule_game_row(g, gray, columns, show_roster, with_day) for g in other)
            st.markdown(rows, unsafe_allow_html=True)



# --------------------------------------------------------------------------- owner vs public wording (Oct 29)
def is_owner() -> bool:
    """True on the owner deployment (AUDIENCE unset or "owner"), False on the public Discord build -- for text that
    points at owner-only pages (Position Matchups, Matchup Lab...), which public viewers can't open."""
    try:
        return st.secrets.get("AUDIENCE", "owner") == "owner"
    except Exception:                                       # noqa: BLE001 -- no secrets file: a local/dev run
        return True


def for_audience(owner_text: str, public_text: str) -> str:
    return owner_text if is_owner() else public_text



# --------------------------------------------------------------------------- market group + side filters (Nov 1)
MARKET_GROUPS = ("All", "Offense", "Defense", "Special Teams")
SIDES = ("All Sides", "Under", "Over")


def market_group_filter(markets, key: str, label: str = "Market group"):
    """Football boards: an All / Offense / Defense / Special Teams radio that narrows a market list (display names or
    Odds API keys). Any other sport's list comes back unchanged with no radio drawn."""
    import football_props as FP
    markets = list(markets)
    if not any(FP.market_unit(m) for m in markets):
        return markets
    unit = st.radio(label, MARKET_GROUPS, horizontal=True, key=key,
                    help="Offense: passing, rushing, receiving, TDs (Interceptions = the QB's thrown picks). "
                         "Defense: sacks and tackles. Special Teams: kicking.")
    if unit == "All":
        return markets
    return [m for m in markets if (FP.market_unit(m) or "Offense") == unit]


def side_filter(rows, key: str, label: str = "Side") -> str:
    """An All Sides / Under / Over radio, drawn only when some row is an Over or Under. Use with side_ok()."""
    if not any((r.get("Side") if isinstance(r, dict) else None) in ("Over", "Under") for r in rows):
        return "All Sides"
    return st.radio(label, SIDES, horizontal=True, key=key)


def side_ok(row, pick: str) -> bool:
    return pick == "All Sides" or row.get("Side") == pick


# --------------------------------------------------------------------------- shared game filter (Nov 7)
_KICK_MEMO: dict = {}                                           # Nov 30 (live profile: 0.5 s of Pick'em's 1.3 s)


def _kick_dt(value):
    """A kickoff (ISO string / datetime / an Eastern clock time like "7:30 PM") as an Eastern datetime, or None."""
    if isinstance(value, str) and value:                        # an ISO time: parsed once, then remembered
        hit = _KICK_MEMO.get(value)
        if hit is not None:
            return hit
        try:
            import datetime as _d
            import pytz as _tz
            t = _d.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=_d.timezone.utc)
            out = t.astimezone(_tz.timezone("America/New_York"))
            if len(_KICK_MEMO) > 20000:
                _KICK_MEMO.clear()
            _KICK_MEMO[value] = out
            return out
        except ValueError:
            pass                                                # not ISO: the slower parse below
    import pandas as _pd
    try:
        if value is None or value == "":
            return None
        if isinstance(value, str):
            import re as _re
            m = _re.match(r"^\s*(?:[A-Za-z]{3},?\s+)?(\d{1,2}):(\d{2})\s*([AaPp][Mm])", value)
            if m:                                               # Nov 11: a bare clock time is Eastern, today
                import datetime as _d
                import pytz as _tz
                h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
                now = _d.datetime.now(_tz.timezone("America/New_York"))
                return now.replace(hour=h, minute=int(m.group(2)), second=0, microsecond=0)
        ts = _pd.to_datetime(value)
        if _pd.isna(ts):
            return None
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        return ts.tz_convert("America/New_York").to_pydatetime()
    except Exception:                                           # noqa: BLE001
        return None


def by_kickoff(items, when=lambda x: x.get("kickoff")):
    """Items sorted earliest kickoff first (no known time last). Stable: items with the same start keep their order,
    so a list already ranked (best first) stays ranked within each start time."""
    import datetime as _d
    far = _d.datetime.max.replace(tzinfo=_d.timezone.utc)
    return sorted(items or [], key=lambda x: _kick_dt(when(x)) or far)


def df_by_time(df, col: str):
    """Nov 11: a DataFrame in game-time order, earliest first (stable: rows at the same start keep their ranking)."""
    if df is None or getattr(df, "empty", True) or col not in df.columns:
        return df
    import datetime as _d
    far = _d.datetime.max.replace(tzinfo=_d.timezone.utc)
    keys = [_kick_dt(v) or far for v in df[col]]
    order = sorted(range(len(keys)), key=lambda i: keys[i])
    return df.iloc[order]


def game_select(items, key: str, when=lambda x: x.get("kickoff"),
                label=lambda x: f"{x.get('away')} @ {x.get('home')}", container=None, title: str = "Game"):
    """Nov 7: the Game filter every game page shares -- games in kickoff order, each shown with its start time
    ("Sat 7:30 PM — Away @ Home"), 'All games' by default. Returns the items for the picked game (all when none)."""
    import streamlit as _st
    where = container or _st
    order, first = [], {}
    for it in by_kickoff(items, when):
        g = label(it)
        if g not in first:
            first[g] = _kick_dt(when(it))
            order.append(g)
    fmt = lambda g: g if g == "All games" or first.get(g) is None else \
        f"{first[g].strftime('%a %-I:%M %p')} — {g}"           # noqa: E731
    pick = where.selectbox(title, ["All games"] + order, format_func=fmt, key=key)
    return list(items) if pick == "All games" else [it for it in items if label(it) == pick]


ALL_TEAMS = "All teams"


def team_names(items, home=lambda x: x.get("home"), away=lambda x: x.get("away")) -> list:
    """Every team in these games, A to Z."""
    return sorted({str(t) for it in items or [] for t in (home(it), away(it)) if t}, key=str.lower)


def team_select(items, key: str, home=lambda x: x.get("home"), away=lambda x: x.get("away"), container=None,
                title: str = "Find a team", options=None):
    """Nov 16: the Find-a-team dropdown every Game Lab shares -- the teams playing, A to Z, 'All teams' by default
    (the box filters as you type, so it still works as a search). Returns the picked team's games (all when none).
    `options`: the full team list to offer when `items` has already been narrowed by another filter."""
    import streamlit as _st
    where = container or _st
    names = list(options) if options is not None else team_names(items, home, away)
    if _st.session_state.get(key) not in [ALL_TEAMS] + names:
        _st.session_state.pop(key, None)                        # yesterday's team isn't playing today
    pick = where.selectbox(title, [ALL_TEAMS] + names, key=key,
                           help="Pick a team to show only its game. Type in the box to search.")
    return list(items) if pick == ALL_TEAMS else [it for it in items if pick in (str(home(it)), str(away(it)))]


def date_slot_select(items, key: str, when=lambda x: x.get("kickoff"), container=None):
    """Nov 7: Date + Time slot for pages that list several days at once (the dates present, earliest first)."""
    import streamlit as _st
    import sports as _S
    where = container or _st
    cols = where.columns(2)
    days = sorted({d.date() for d in (_kick_dt(when(it)) for it in items) if d is not None})
    dpick = cols[0].selectbox("Date", ["All dates"] + days, key=f"{key}_date",
                              format_func=lambda d: d if d == "All dates" else d.strftime("%a %b %-d"))
    out = [it for it in items if dpick == "All dates" or ((_kick_dt(when(it)) or None) and _kick_dt(when(it)).date() == dpick)]
    slots = sorted({_S.slot_of(_kick_dt(when(it))) for it in out}, key=lambda x: _S.SLOT_ORDER.get(x, 9))
    spick = cols[1].selectbox("Time slot", ["All slate"] + slots, key=f"{key}_slot")
    return out if spick == "All slate" else [it for it in out if _S.slot_of(_kick_dt(when(it))) == spick]


def schedule_slot_filter(result, key: str, picker=None):
    """Nov 18 (owner): Date / Time slot pickers on a conference schedule board (todays_schedule's shape) -- the boxes
    then show only the games in the slot picked; a conference with none drops out. `picker` (tests) replaces
    date_slot_select."""
    if not result:
        return result
    games = [g for divs in result["grouped"].values() for gs in divs.values() for g in gs] + list(result["other"])
    if not games:
        return result
    pick = picker or date_slot_select
    keep = {id(g) for g in pick(games, key=key, when=lambda g: g.get("dt") or g.get("date_str"))}
    grouped = {}
    for conf, divs in result["grouped"].items():
        kept = {d: [g for g in gs if id(g) in keep] for d, gs in divs.items()}
        kept = {d: gs for d, gs in kept.items() if gs}
        if kept:
            grouped[conf] = kept
    return {"grouped": grouped, "other": [g for g in result["other"] if id(g) in keep],
            "has_divisions": result["has_divisions"]}


# --------------------------------------------------------------------------- football weather (Nov 8)
WEATHER_SPORTS = ("NFL", "NCAAF")
WEATHER_KEY = ("☀️ clear · ⛅ partly cloudy · ☁️ cloudy · 🌧️ rain · 🌨️/❄️ snow · ⛈️ storms · 🌫️ fog · 🏟️ dome · "
               "💨 wind 10+ mph · 🥶 40°F or colder · ⚠️ the model adjusted this game's passing, receiving and "
               "rushing props for it (rain and snow are shown, not yet adjusted)")


@st.cache_data(ttl=1800, show_spinner=False)
def _weather_label(sport: str, date_str: str, game: str) -> str:
    try:
        import football_weather as FW
        return FW.label_for(sport, date_str, game)
    except Exception:                                           # noqa: BLE001
        return ""


def weather_label(sport: str, date_str: str, game) -> str:
    """Kickoff weather for a football game label 'Away @ Home' ('' for other sports or unknown)."""
    if sport not in WEATHER_SPORTS or not game:
        return ""
    return _weather_label(sport, str(date_str)[:10], str(game))


@st.cache_data(ttl=1800, show_spinner=False)
def _kickoff_label(sport: str, date_str: str, game: str) -> str:
    try:
        import football_weather as FW
        return FW.kickoff_for(sport, date_str, game)
    except Exception:                                           # noqa: BLE001
        return ""


def _kickoff_sort(t: str):
    """'1:00 PM ET' -> minutes after midnight, for listing games earliest first (unknown times last)."""
    try:
        hm, ap = t.replace(" ET", "").split()
        h, m = [int(x) for x in hm.split(":")]
        return (h % 12 + (12 if ap == "PM" else 0)) * 60 + m
    except (ValueError, AttributeError):
        return 10 ** 6


def weather_note(sport: str, date_str: str, games) -> None:
    """Under a game picker: one game -> its weather; several -> the games the weather touches, and the full list."""
    if sport not in WEATHER_SPORTS:
        return
    games = [g for g in (games or []) if g]
    if not games:
        return
    labels = {g: weather_label(sport, date_str, g) for g in games}
    if len(games) == 1:
        lab = labels[games[0]]
        if lab and lab != "—":
            st.caption(f"**Weather at kickoff:** {lab}", help=WEATHER_KEY)
        return
    hit = [g for g in games if labels[g].endswith("⚠️")]
    msg = ("**Weather:** " + "; ".join(f"{g} — {labels[g]}" for g in hit)) if hit else \
        "**Weather:** no game here is windy or cold enough to move the model."
    st.caption(msg, help=WEATHER_KEY)
    with st.expander("🌤️ Every game's weather at kickoff"):         # text, not a table: pages count their tables
        # Dec 6 (owner): show each game's kickoff time beside its weather, earliest first
        kos = {g: _kickoff_label(sport, str(date_str)[:10], str(g)) for g in games}
        order = sorted(games, key=lambda g: (_kickoff_sort(kos[g]), str(g)))
        st.markdown("\n".join(f"- {('🕒 ' + kos[g] + ' · ') if kos[g] else ''}**{g}** — {labels[g] or '—'}"
                               for g in order))
        st.caption(WEATHER_KEY)


# --------------------------------------------------------------------------- hits & misses (Nov 19)
# Owner: "on pages like Long Shots, a breakout of the ranges that hit and missed, with a pie chart; and alongside
# 'only the ones that hit', a way to see only the misses -- on every page that shows this kind of data."
HIT_COLOR, MISS_COLOR = "#0ca30c", "#d03b3b"      # status good / critical (always shown with a label, never alone)
CHANCE_BANDS = [0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.80, 1.0001]
SHOW_ALL, SHOW_HITS, SHOW_MISSES = "All", "✅ Hits only", "❌ Misses only"


def outcome(v) -> Optional[str]:
    """'hit' / 'miss' / None from any result spelling the pages use (✅ / ❌, hit / miss, win / loss, True / False)."""
    if v is True:
        return "hit"
    if v is False:
        return "miss"
    s = str(v or "").strip().lower()
    if not s:
        return None
    if s.startswith("✅") or s in ("hit", "win", "won", "✅ won", "yes"):
        return "hit"
    if s.startswith("❌") or s in ("miss", "loss", "lost", "❌ lost", "no"):
        return "miss"
    return None


def _band_label(lo: float, hi: float) -> str:
    return f"{lo:.0%}+" if hi > 1 else f"{lo:.0%}–{hi:.0%}"


def chance_bands(rows, result_key: str, chance_key: str) -> List[Dict]:
    """Hits and misses by the chance the model gave, low to high: [{Chance, Picks, Hits, Misses, Hit rate, Expected}]
    -- only bands with a decided pick. Expected = the average chance in the band (what fair chances would hit)."""
    out = []
    dec = [(outcome(r.get(result_key)), r.get(chance_key)) for r in rows or []]
    dec = [(o, float(c)) for o, c in dec if o is not None and c is not None and c == c]
    for lo, hi in zip(CHANCE_BANDS, CHANCE_BANDS[1:]):
        g = [(o, c) for o, c in dec if lo <= c < hi]
        if not g:
            continue
        h = sum(o == "hit" for o, _ in g)
        out.append({"Chance": _band_label(lo, hi), "Picks": len(g), "Hits": h, "Misses": len(g) - h,
                    "Hit rate": h / len(g), "Expected": sum(c for _, c in g) / len(g)})
    return out


def show_filter(rows, result_key: str, key: str, apply_to=None, by: Optional[Dict[str, str]] = None):
    """All / ✅ Hits only / ❌ Misses only. Returns the rows to show (apply_to: a parallel list filtered the same way).
    by (Nov 19): {label: result key} when a table has more than one result column -- a picker chooses which one."""
    if by:
        c1, c2 = st.columns([3, 2])
        pick = c1.radio("Show", [SHOW_ALL, SHOW_HITS, SHOW_MISSES], horizontal=True, key=key,
                        label_visibility="collapsed")
        result_key = by[c2.radio("Of", list(by), horizontal=True, key=f"{key}_by", label_visibility="collapsed",
                                 disabled=pick == SHOW_ALL)]
    else:
        pick = st.radio("Show", [SHOW_ALL, SHOW_HITS, SHOW_MISSES], horizontal=True, key=key,
                        label_visibility="collapsed")
    want = {SHOW_HITS: "hit", SHOW_MISSES: "miss"}.get(pick)
    if want is None:
        return (list(rows), list(apply_to)) if apply_to is not None else list(rows)
    keep = [i for i, r in enumerate(rows) if outcome(r.get(result_key)) == want]
    picked = [rows[i] for i in keep]
    return (picked, [apply_to[i] for i in keep]) if apply_to is not None else picked


def _donut(h: int, m: int):
    import plotly.graph_objects as go
    fig = go.Figure(go.Pie(labels=["Hit", "Missed"], values=[h, m], hole=0.55, sort=False,
                           marker=dict(colors=[HIT_COLOR, MISS_COLOR], line=dict(color="rgba(0,0,0,0)", width=2)),
                           textinfo="label+percent", hovertemplate="%{label}: %{value} (%{percent})<extra></extra>"))
    fig.update_layout(height=230, margin=dict(l=0, r=0, t=0, b=0), showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
                      annotations=[dict(text=f"<b>{h}/{h + m}</b>", showarrow=False, font=dict(size=16))])
    return fig


def hit_miss_pair(parts, key: str = "hmp", title: str = "Hits and misses") -> None:
    """Nov 19 (owner: game lines point to two result columns): one donut per result column, side by side, each with
    its own chance-range breakout. parts = [(label, rows, result_key, chance_key or None)]."""
    parts = [(lab, rows, rk, ck) for lab, rows, rk, ck in parts
             if any(outcome(r.get(rk)) for r in rows or [])]
    if not parts:
        return
    import pandas as _pd
    with st.expander(f"📊 {title}", expanded=True):
        for col, (lab, rows, rk, ck) in zip(st.columns(len(parts)), parts):
            dec = [outcome(r.get(rk)) for r in rows]
            h, m = dec.count("hit"), dec.count("miss")
            col.markdown(f"**{lab}**: {h} hit, {m} missed ({h / (h + m):.0%})")
            col.plotly_chart(_donut(h, m), width="stretch", key=f"{key}_{rk}_pie", config={"displayModeBar": False})
            bands = chance_bands(rows, rk, ck) if ck else []
            if len(bands) > 1 or (bands and bands[0]["Picks"] < h + m):
                col.dataframe(_pd.DataFrame([{"Chance": b["Chance"], "Hit": b["Hits"], "Missed": b["Misses"],
                                              "Hit rate": f"{b['Hit rate']:.0%}", "Expected": f"{b['Expected']:.0%}"}
                                             for b in bands]), hide_index=True, width="stretch")
            elif bands:
                col.caption(f"Every one carried about the same chance ({bands[0]['Expected']:.0%}), so there's no "
                            "range to break out.")
        st.caption("By the chance shown before the game. Hit rate near Expected = the chances were honest in that "
                   "range; well above = the model undersold it, well below = oversold. Small ranges are noisy.")


def hit_miss_breakdown(rows, result_key: str, chance_key: Optional[str] = None, key: str = "hm",
                       title: str = "Hits and misses") -> None:
    """A donut of hits vs misses beside the breakout by chance range (when the rows carry a chance)."""
    dec = [outcome(r.get(result_key)) for r in rows or []]
    h, m = dec.count("hit"), dec.count("miss")
    if not h + m:
        return
    import plotly.graph_objects as go
    with st.expander(f"📊 {title}: {h} hit, {m} missed ({h / (h + m):.0%})", expanded=True):
        c1, c2 = st.columns([1, 2])
        fig = go.Figure(go.Pie(labels=["Hit", "Missed"], values=[h, m], hole=0.55, sort=False,
                               marker=dict(colors=[HIT_COLOR, MISS_COLOR], line=dict(color="rgba(0,0,0,0)", width=2)),
                               textinfo="label+percent", hovertemplate="%{label}: %{value} (%{percent})<extra></extra>"))
        fig.update_layout(height=230, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                          paper_bgcolor="rgba(0,0,0,0)",
                          annotations=[dict(text=f"<b>{h}/{h + m}</b>", showarrow=False, font=dict(size=16))])
        c1.plotly_chart(fig, width="stretch", key=f"{key}_pie", config={"displayModeBar": False})
        bands = chance_bands(rows, result_key, chance_key) if chance_key else []
        if bands:
            import pandas as _pd
            c2.dataframe(_pd.DataFrame(bands), hide_index=True, width="stretch",
                         column_config={"Hit rate": st.column_config.NumberColumn(format="percent"),
                                        "Expected": st.column_config.NumberColumn(
                                            format="percent", help="The average chance shown in this range: what "
                                                                   "fair chances would have hit")})
            c2.caption("By the chance shown before the game. Hit rate near Expected = the chances were honest in "
                       "that range; well above = the model undersold it, well below = oversold. Small ranges are noisy.")
        else:
            c2.caption("No chance was saved with these picks, so there's no range breakout — just the split.")


# --------------------------------------------------------------------------- Dec 5: total record + yesterday
def yesterday_et() -> str:
    """Yesterday's date (US/Eastern) as YYYY-MM-DD."""
    from datetime import timedelta
    import pytz
    return (datetime.now(pytz.timezone("US/Eastern")) - timedelta(days=1)).strftime("%Y-%m-%d")


def _wl(w: int, l: int, p: int = 0) -> str:
    return f"{w}–{l}" + (f"–{p}" if p else "")


def record_pair(total: Dict, yday: Dict, day: Optional[str] = None, total_label: str = "Record (total)",
                total_help: Optional[str] = None, cols=None) -> None:
    """Dec 5 (owner: "on areas of the platform where picks are generated ... I need the total wins and losses and the
    wins and losses from yesterday so I can track"): two metrics side by side. Each dict: w, l, and optional p (pushes)
    and units (shown as the metric's delta)."""
    day = day or yesterday_et()
    c1, c2 = cols if cols else st.columns(2)

    def _delta(d):
        u = d.get("units")
        return None if u is None or not (d.get("w") or d.get("l")) else f"{u:+.2f} u"
    c1.metric(total_label, _wl(total.get("w", 0), total.get("l", 0), total.get("p", 0)), delta=_delta(total),
              help=total_help)
    yd = datetime.strptime(day, "%Y-%m-%d")
    has = (yday.get("w") or 0) + (yday.get("l") or 0) + (yday.get("p") or 0)
    c2.metric(f"Yesterday ({yd:%a %b %-d})", _wl(yday.get("w", 0), yday.get("l", 0), yday.get("p", 0)) if has else "—",
              delta=_delta(yday), help="Graded picks from yesterday's games")


@st.cache_data(ttl=1800, show_spinner=False, max_entries=2)
def tracked_groups_record(yday: str) -> List[Dict]:
    """The tracked pick groups (picks_performance.GROUPS: 🧪 close-gap, 💰 money props, 💰 money game lines): per group
    {label, total, yday}, each {w, l, p, units}. Small: summaries only are kept."""
    import picks_performance as PP

    def s(ps):
        x = PP.summary(ps)
        return {"w": x["wins"], "l": x["losses"], "p": x["pushes"], "units": x["units"]}
    out = []
    for g in PP.GROUPS:
        try:
            allp = PP.ledger_picks(g["kind"], g["sports"], g["from"], yday)
        except Exception:                                       # noqa: BLE001
            continue
        out.append({"label": g["label"], "total": s(allp), "yday": s([p for p in allp if p["day"] == yday])})
    return out


def tracked_groups_pair(title: str = "Tracked picks") -> None:
    """The combined total + yesterday of the tracked groups, with each group's line under it."""
    yd = yesterday_et()
    try:
        groups = tracked_groups_record(yd)
    except Exception:                                           # noqa: BLE001
        groups = []
    if not groups:
        return

    def add(key):
        return {k: sum(g[key].get(k, 0) for g in groups) for k in ("w", "l", "p", "units")}
    record_pair(add("total"), add("yday"), yd, total_label=f"{title} (total)",
                total_help="Every graded pick since each group started, one unit each at its price")
    st.caption(" · ".join(f"{g['label']}: {_wl(g['total']['w'], g['total']['l'], g['total']['p'])} total, "
                          f"yesterday {_wl(g['yday']['w'], g['yday']['l'], g['yday']['p']) if g['yday']['w'] + g['yday']['l'] + g['yday']['p'] else '—'}"
                          for g in groups))


@st.cache_data(ttl=6 * 3600, show_spinner="Grading the pocket plays' record (the first look each morning takes a "
                                          "minute)…", max_entries=2)
def pocket_record(today: str, days: int = 30) -> Dict:
    """Dec 5: pocket.record shared by Pocket Plays and the Records scoreboard (one grading, not two)."""
    from datetime import date
    import pocket as PK
    return PK.record(date.fromisoformat(today), days=days)


# --------------------------------------------------------------------------- Dec 5: hit rate vs needs to win
def needs_to_win(rows, price_of=lambda r: r.get("price")) -> Optional[float]:
    """The hit rate the graded picks' prices need to break even (their average implied chance; -110 when none)."""
    vals = []
    for r in rows or []:
        if r.get("result") not in ("win", "loss"):
            continue
        try:
            a = float(price_of(r) if price_of(r) is not None else -110)
        except (TypeError, ValueError):
            a = -110.0
        if -100 < a < 100:
            a = -110.0
        vals.append(100 / (a + 100) if a > 0 else -a / (-a + 100))
    return sum(vals) / len(vals) if vals else None


def hit_vs_need(rows, price_of=lambda r: r.get("price")) -> None:
    """Dec 5 (owner): members see whether a record makes money, not just whether it wins more than it loses."""
    w = sum(r.get("result") == "win" for r in rows or [])
    l_ = sum(r.get("result") == "loss" for r in rows or [])
    need = needs_to_win(rows, price_of)
    if not (w + l_) or need is None:
        return
    hit = w / (w + l_)
    c1, c2 = st.columns(2)
    c1.metric("Hit rate", f"{hit:.1%}", delta=f"{(hit - need) * 100:+.1f} pts vs needed",
              delta_color="normal")
    c2.metric("Needs to win", f"{need:.1%}", help="The hit rate these picks' prices need to break even. At -124 a win "
                                                 "pays $0.81 per $1 and a loss costs $1.00, so 55% just breaks even.")
    st.caption(("✅ Winning often enough to beat the price." if hit >= need else
                f"⚠️ Winning {hit:.0%} — the prices need {need:.0%}. A winning record can still lose money: what "
                "matters is beating the price, not winning more than you lose.") +
               " Graded picks only, one unit each at the price shown.")
