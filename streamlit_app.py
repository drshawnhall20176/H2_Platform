"""
Entry point for the H2 Sports MLB dashboard (explicit st.navigation).

Each page is given a STABLE, clean url_path so navigation state round-trips across reruns even
though the page filenames contain emoji. Without an explicit url_path, Streamlit derives the slug
from the (emoji-escaped) filename, which can fail to match on rerun and silently fall back to the
default page (Home) — the "every click goes back to Home" bug.

DEPLOY NOTE (owner build): set the app's "Main file path" to  streamlit_app.py
DEPLOY NOTE (Discord/public build): Streamlit Community Cloud won't let two apps in the same repo
share one entrypoint file — trying to "create a new app" pointed at streamlit_app.py just reopens
the existing app instead of making a second one. streamlit_app_discord.py exists solely to give
the second deployment its own entrypoint path; it contains no logic of its own, just `run()`.
"""

import re
import streamlit as st
import cache_guard as _CG
_CG.install()             # Nov 20: cap every cache before any module defines one
import deploy_reload as _DR
if _DR.check():           # Nov 27: new code merged -> the platform's modules load fresh (no "tap restart")
    # Nov 29 (audit: the 2:39-6:10 AM outage): the modules deploy_reload KEEPs across updates (they patch Streamlit
    # itself, once) never picked up new code, so a merge that added a function to one broke every page. Reload them
    # in place -- their installs check a flag first, so nothing is patched twice.
    import importlib as _il
    import table_style as _TS_keep
    for _m in (_CG, _TS_keep):
        try:
            _il.reload(_m)
        except Exception:                                       # noqa: BLE001 -- the old copy keeps working
            pass
if not hasattr(_CG, "tidy"):
    # Nov 29: cache_guard is kept across code updates (deploy_reload.KEEP), so a running site still held the copy from
    # before tidy() existed and every page failed with AttributeError. Load its new code in place.
    import importlib as _il
    _CG = _il.reload(_CG)
getattr(_CG, "tidy", lambda: None)()   # Nov 29: memory freed by earlier page runs handed back to the system (once a minute)
import table_style as _TS
_TS.install()             # Nov 23 (owner): every table's columns centered, headers included
_TS.install_phone()       # Nov 23 (owner): phones get cards instead of wide tables
_TS.install_dollars()     # Nov 29 (audit): "$5 ... $31" never turns a line into a math formula
from pathlib import Path


def _sweep_boards(since: float) -> None:
    """Nov 30 (memory): after a page runs, drop the page boards this visitor's run didn't use."""
    try:
        import streamlit_page_cache as _PSC
        _PSC.sweep(since)
    except Exception:                                           # noqa: BLE001
        pass

sports = _CG.safe_import("sports")   # Nov 20: survives a code reload landing mid-import

_H2_MARK = Path(__file__).parent / "assets" / "h2_mark.png"


def connection_status() -> str:
    """One sidebar line: is this deployment reading the shared model database and live odds?"""
    import betlog as B
    import best_bets_data as BBD
    db = bool(getattr(B, "USING_POSTGRES", False))
    odds = bool(BBD.get_odds_api_key())
    if db and odds:
        return "🟢 Connected: model database + live odds"
    missing = [x for x, ok in (("model database (DATABASE_URL)", db), ("live odds (ODDS_API_KEY)", odds)) if not ok]
    return "🔴 Not connected: " + ", ".join(missing) + " — numbers here won't match the learned model"


TODAY_SIDEBAR_SPORTS = ("NBA", "NCAAMB", "NHL", "NFL", "NCAAF")


@st.cache_data(ttl=1800, show_spinner=False)
def _model_record_rows():
    """[(sport, bet-tagged hits, graded, pass hits, graded, trust)] over the last 30 days, from the morning reviews."""
    import pick_records as PR
    import calibration as CAL
    out = []
    for sp in TODAY_SIDEBAR_SPORTS:
        rec = PR.tag_records(sp) or {}
        import props_engine as PE
        bh = sum(h for t, (h, n) in rec.items() if not PE.is_pass(t) and t != PE.USE_WATCH)
        bn = sum(n for t, (h, n) in rec.items() if not PE.is_pass(t) and t != PE.USE_WATCH)
        ph = sum(h for t, (h, n) in rec.items() if PE.is_pass(t))
        pn = sum(n for t, (h, n) in rec.items() if PE.is_pass(t))
        try:
            tr = CAL.trust(sp)
        except Exception:                                       # noqa: BLE001
            tr = None
        if bn or pn:
            out.append((sp, bh, bn, ph, pn, tr))
    return out


@st.cache_data(ttl=1800, show_spinner=False)
def _side_rows():
    """[(sport, "Over text", "Under text")] from each sport's latest morning review (trend "sides", Nov 17)."""
    import model_store as MS
    out = []
    for sp in TODAY_SIDEBAR_SPORTS:
        for m in MS.daily_review_mornings(sp)[:3]:
            sides = ((MS.load_daily_review(sp, m) or {}).get("trend") or {}).get("sides")
            if sides:
                # Nov 17: bet-tagged picks only -- every read mixes in long shots (NHL goals, anytime TDs) whose low
                # hit rate is expected and says nothing about the picks members are shown
                txt = {r["Side"]: (f"{r['Bet hits'] / r['Bet graded']:.0%} ({r['Bet graded']:,})"
                                   if r.get("Bet graded") else "—") for r in sides}
                out.append((sp, txt.get("Over", "—"), txt.get("Under", "—")))
                break
    return out


@st.cache_data(ttl=1800, show_spinner=False)
def _clv_rows():
    """[(sport, "bet picks text", "watch text")] -- closing-line value from each sport's latest morning review (Nov 18)."""
    import model_store as MS
    import props_engine as PE
    out = []
    for sp in TODAY_SIDEBAR_SPORTS:
        for m in MS.daily_review_mornings(sp)[:3]:
            rec = ((MS.load_daily_review(sp, m) or {}).get("trend") or {}).get("clv")
            if rec is None:
                continue
            def txt(tags):
                b = sum((rec.get(t) or {}).get("beat", 0) for t in tags)
                lo = sum((rec.get(t) or {}).get("lost", 0) for t in tags)
                return f"{b / (b + lo):.0%} ({b + lo})" if b + lo else "—"
            out.append((sp, txt((PE.USE_BOTH, PE.USE_PARLAY, PE.USE_SINGLE)), txt((PE.USE_WATCH,))))
            break
    return [r for r in out if r[1] != "—" or r[2] != "—"]


def _today_sidebar() -> None:
    """The model's 30-day record in the sidebar on the Today page."""
    try:
        rows = _model_record_rows()
    except Exception:                                           # noqa: BLE001
        rows = []
    with st.sidebar:
        st.markdown("**📊 Model record · last 30 days**")
        if not rows:
            st.caption("The record appears after the first morning reviews.")
            return
        import pick_records as _PR
        lines = ["| Sport | Bet picks | Likely | No edge |", "|---|---|---|---|"]
        for sp, bh, bn, ph, pn, tr in rows:
            bet = f"{bh / bn:.0%} ({bn})" if bn else "—"
            rng = _PR.range_text(bh, bn) if bn else "—"
            pas = f"{ph / pn:.0%}" if pn else "—"
            lines.append(f"| {sp} | {bet} | {rng} | {pas} |")
        st.markdown("\n".join(lines))
        st.caption("**Bet picks** = every read tagged 🎯 / 🎟️ (hit rate, graded count); **Likely** = where the true hit "
                   "rate probably sits given how many have been graded (a small sample is a wide range); **No edge** = the coin flips "
                   "the platform said to skip — near 50% is what it should be. A −110 price needs 52.4%.")
        try:
            sides = _side_rows()
        except Exception:                                       # noqa: BLE001
            sides = []
        if sides:
            st.markdown("**⬆️⬇️ Over vs Under picks · last 30 days**")
            sl = ["| Sport | Over calls | Under calls |", "|---|---|---|"]
            for sp, o, u in sides:
                sl.append(f"| {sp} | {o} | {u} |")
            st.markdown("\n".join(sl))
            st.caption("Bet-tagged picks (🎯 / 🎟️) only: how often the model's Over calls and Under calls were right "
                       "(graded count). While a sport's Overs aren't winning, its Over picks are tagged ⚪ No edge — "
                       "re-checked every morning.")
        try:
            clvs = _clv_rows()
        except Exception:                                       # noqa: BLE001
            clvs = []
        if clvs:
            st.markdown("**📈 Beat the closing line · last 30 days**")
            cl = ["| Sport | Bet picks | 👀 Watch |", "|---|---|---|"]
            for sp, b, w in clvs:
                cl.append(f"| {sp} | {b} | {w} |")
            st.markdown("\n".join(cl))
            st.caption("How often the market moved toward a pick between when it was first tagged and game time "
                       "(the line, or the no-vig price on the same line). Over 50% is the earliest sign of a real "
                       "edge -- it shows up long before wins and losses do. Counted from Nov 18.")
        trusts = [f"{sp} {tr:.2f}" for sp, *_x, tr in rows if tr is not None and tr < 1.0]
        if trusts:
            st.caption("**Trust in the model vs the books** (1.00 = the model as is): " + ", ".join(trusts) +
                       ". Refit every morning; it rises only when the model beats the books on held-out games.")


# Nov 17 (owner: "a site that is considered professional ... fonts like this look quite elementary"): one set of
# type rules for every page. Big st.metric numbers were 2.25rem in the default weight -- they read like a scoreboard,
# not a trading desk. Values are now 1.55rem semibold with tabular figures; labels are small, muted and tracked.
GLOBAL_CSS = """
<style>
html, body, [class*="st-"] { font-feature-settings: "tnum" 1, "cv11" 1; }
[data-testid="stMetricValue"] { font-size: 1.55rem !important; font-weight: 600 !important; line-height: 1.2 !important;
    letter-spacing: -0.01em; font-variant-numeric: tabular-nums; }
[data-testid="stMetricValue"] > div { font-size: inherit !important; }
[data-testid="stMetricLabel"] p, [data-testid="stMetricLabel"] { font-size: 0.74rem !important; font-weight: 500 !important;
    text-transform: uppercase; letter-spacing: 0.05em; color: #9aa4b2 !important; }
[data-testid="stMetricDelta"] { font-size: 0.78rem !important; }
[data-testid="stDataFrame"] { font-variant-numeric: tabular-nums; }
[data-testid="stCaptionContainer"] { color: #9aa4b2; }
h1 { letter-spacing: -0.02em; } h2, h3, h4 { letter-spacing: -0.01em; }
/* Nov 25: player-name links in the cards stay left-aligned when a long name wraps */
div[role="dialog"] [data-testid="stBaseButton-tertiary"] { justify-content: flex-start !important; text-align: left !important; }
div[role="dialog"] [data-testid="stBaseButton-tertiary"] p { text-align: left !important; }
/* Dec 2 (owner: "Have to double tap sidebar on iPad when should be single tap"): on a touch screen Safari treats a
   link whose look changes on hover as "show the hover first, follow on the second tap", and waits to see if a tap is
   a double-tap zoom. On touch devices the sidebar links keep one look and answer the first tap. */
@media (hover: none), (pointer: coarse) {
  [data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"], [data-testid="stSidebar"] a,
  [data-testid="stSidebar"] button { touch-action: manipulation; -webkit-tap-highlight-color: transparent; }
  [data-testid="stSidebarNav"] a:hover, [data-testid="stSidebarNavLink"]:hover,
  [data-testid="stSidebarNav"] a:hover *, [data-testid="stSidebarNavLink"]:hover * {
    background-color: inherit !important; color: inherit !important; transition: none !important; }
}
/* Nov 23 (owner: "unusable, especially on a phone"): phone-sized spacing. The banner drops its logo and shrinks,
   metric tiles and tick-box rows go two to a row instead of one per line, headings and padding tighten. */
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"], .block-container { padding: 0.75rem 0.8rem 3rem !important; }
  .h2-hero { padding: 12px 14px !important; gap: 10px !important; }
  .h2-hero img { display: none !important; }
  .h2-hero h1 { font-size: 20px !important; line-height: 1.2 !important; }
  .h2-hero p { font-size: 13px !important; }
  h1 { font-size: 1.45rem !important; } h2 { font-size: 1.2rem !important; } h3 { font-size: 1.05rem !important; }
  [data-testid="stMetricValue"] { font-size: 1.15rem !important; }
  [data-testid="stMetricLabel"] p, [data-testid="stMetricLabel"] { font-size: 0.66rem !important; }
  [data-testid="stCaptionContainer"] { font-size: 0.8rem !important; }
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"], [data-testid="stCheckbox"]):not(:has([data-testid="stDataFrame"], [data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stImage"])) {
    flex-wrap: wrap !important; gap: 0.2rem 0.75rem !important; }
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"], [data-testid="stCheckbox"]):not(:has([data-testid="stDataFrame"], [data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stImage"])) > [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 0.75rem) !important; min-width: calc(50% - 0.75rem) !important; width: auto !important; }
  [data-testid="stBaseButton-pills"], [data-testid="stBaseButton-pillsActive"] { padding: 0 9px !important; min-height: 1.75rem !important; font-size: 0.8rem !important; }
  /* Nov 25 (owner: compact phone layout): card grids (picks, games, moves, streaks) go two to a row instead of one
     full-width card per line; the cards drop their fixed height, tighten their type, and pop-ups use the screen. */
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3)):has(.h2-card) {
    flex-wrap: wrap !important; gap: 0.45rem !important; }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3)):has(.h2-card) > [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 0.45rem) !important; min-width: calc(50% - 0.45rem) !important; width: auto !important; }
  .h2-card { min-height: 0 !important; }
  .h2-card div { font-size: 12px !important; line-height: 1.3 !important; }
  .h2-card div[style*="font-weight:800"] { font-size: 13.5px !important; }
  .h2-card div[style*="font-size:24px"] { font-size: 19px !important; }
  [data-testid="stColumn"]:has(.h2-card) [data-testid="stBaseButton-secondary"] { min-height: 2rem !important; padding: 0.15rem 0.4rem !important; font-size: 0.8rem !important; }
  div[role="dialog"] { width: 100vw !important; max-width: 100vw !important; margin: 0 !important; padding: 0.9rem 0.7rem !important; border-radius: 0 !important; }
}
</style>
"""


def _page_path() -> str:
    try:
        from urllib.parse import urlparse
        return urlparse(st.context.url).path.rsplit("/", 1)[-1] or "today"
    except Exception:                                           # noqa: BLE001
        return "?"


def run():
    """Every page run, on both sites (streamlit_app_discord.py calls this too). Nov 30: ?profile=1 on the owner site
    profiles the run live; after the page, the memory watchdog runs again and the heartbeat is saved."""
    import live_profile as _LP
    _lp = _LP.begin()
    _before = getattr(_CG, "rss_mb", lambda: None)()            # Dec 3: which page adds memory (cache_guard.note_run)
    try:
        _run()
    finally:
        _LP.end(_lp)
        try:
            getattr(_CG, "note_run", lambda *a: None)(_page_path(), _before, _CG.rss_mb())
        except Exception:                                       # noqa: BLE001
            pass
        getattr(_CG, "after_run", lambda: None)()
        try:                                                    # Nov 30: the cards' one-time work, in the background
            import card_warm as _CW
            _CW.kick()
        except Exception:                                       # noqa: BLE001
            pass


def _run():
    # Real H2 Sports mark as the browser tab icon when the asset is present, the original
    # emoji as an honest fallback otherwise (a stripped-down deploy missing assets/ should never
    # crash page config) -- same fail-soft posture components.hero_banner's own logo uses.
    page_icon = str(_H2_MARK) if _H2_MARK.exists() else "⚾"
    st.set_page_config(page_title="H2 Sports", page_icon=page_icon, layout="wide")
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

    # Sport selector state must be set BEFORE building navigation (it drives which pages show).
    # We read/set session state directly here rather than rendering UI, so the sidebar widget
    # rendered below can pick up the correct current value without a double-render issue.
    import sports as _sports
    try:
        _owner = st.secrets.get("AUDIENCE", "owner") == "owner"
    except Exception:                                           # noqa: BLE001 -- no secrets file: a local/owner run
        _owner = True
    keys = [s.key for s in _sports.selectable_sports(_owner)]     # Nov 5: in-season sports + the labs
    if st.session_state.get("sport") not in keys:
        # Nov 25 (owner: "Page not found" after a restart): a restart forgets the session, so a sport-only page's
        # link landed on the default sport, where that page doesn't exist. The sport rides in the link (?sport=NBA)
        # and a fresh session starts on it.
        _games_today = None
        if not _sports.from_link(keys):
            try:                                                # Nov 28: open on a sport playing today
                import customer_today as _CT
                from datetime import datetime as _dtm
                import pytz as _ptz
                _games_today = _CT.saved_games_on(_dtm.now(_ptz.timezone("US/Eastern")).strftime("%Y-%m-%d"))
            except Exception:                                   # noqa: BLE001
                _games_today = None
        st.session_state["sport"] = _sports.from_link(keys) or _sports.default_selectable(_owner, games=_games_today)
    active_sport = st.session_state["sport"]
    # Nov 27: the link is kept by the Sport picker, once the page is known (sports.render_sport_selector)

    # Sidebar sport picker -- called here so it renders in the sidebar. Streamlit places
    # st.navigation() page links at the top of the sidebar regardless of call order, so the
    # selector ends up below the nav list. This is a known Streamlit constraint with no clean
    # workaround -- the selector is still functional, just positioned at the bottom of the nav
    # links rather than above them. The dropdown itself opens upward when near the bottom of
    # the viewport, which avoids the truncation issue seen when it was buried below "View less".
    # Nov 17 (owner): on the Today entry page the sidebar shows only START HERE and the model's record -- no sport is
    # chosen yet, so "Sport: ..." and the sport-specific pages would contradict the page.
    # (the sidebar's sport line / the Today record are drawn after navigation resolves the page -- see the end of run)

    # Audience gate: same codebase, deployed twice on Streamlit Cloud, differing only in one
    # secret. The owner deployment's secrets.toml has no AUDIENCE (or AUDIENCE = "owner") -> sees
    # everything. The Discord-facing deployment sets AUDIENCE = "public" in ITS secrets.toml ->
    # Bet Log, Media Room, Podcast Studio, Edge Board, Matchup Lab, and Track Record are dropped
    # from st.navigation() entirely, so they're not just hidden from the sidebar, they have no
    # route at all — visiting the URL directly finds nothing to run.
    #
    # Matchup Lab and Track Record moved to this list on 2026-07-18, for two GENUINELY DIFFERENT
    # reasons, not one blanket monetization call — worth keeping straight since they point to
    # different futures for each page:
    #   - Matchup Lab: a real paid-feature decision. The analysis is genuinely valuable and
    #     working; it's being reserved for payers.
    #   - Track Record: NOT primarily monetization. Shawn's own call — there isn't enough real
    #     graded bet history logged yet for this page to show anything meaningful, so a public
    #     visitor would just find an empty page. Gated because it currently has nothing to show,
    #     not because the content itself is being held back from public view on purpose. Worth
    #     revisiting once there's enough real logged history for it to actually demonstrate
    #     something — this is closer to "not ready" than "not for you."
    # This doesn't reverse the earlier ANALYTICAL reasoning for why Track Record had been public
    # in the first place: it's still true that a track record only shows historical, already-
    # graded results ("the evidence of edge, not the edge itself") — that reasoning about what's
    # SAFE to show publicly hasn't changed, and isn't why it's gated now. Track Record's own
    # docstring was updated to match, not left describing a public-facing purpose it no longer has.
    audience = st.secrets.get("AUDIENCE", "owner")
    # Nov 16: the commercial (customer) sidebar -- nav_layout.py. Nov 25: live on the Discord build and the owner's
    # default (the toggle below goes back to the classic workbench).
    import nav_layout as NL
    import players_hub as PH
    if audience == "owner":
        st.session_state.setdefault(NL.PREVIEW_KEY, True)       # Nov 25: the customer layout is live -- on by default
    # Nov 25 (owner): the sidebar's controls in this order -- Sport, My sportsbook, My pick'em app, Layout, then the
    # public-build note -- on every page, the Owner Office included (Nov 27, owner: "synergy site wide").
    import office as _OF0
    _early_sport = (NL.is_commercial(audience, st.session_state.get(NL.PREVIEW_KEY))
                    and not (audience == "owner" and _OF0.active(st.session_state)))
    import sport_scope as _SC
    # Nov 27: the Sport picker keeps its place at the top of the sidebar, but is drawn once the page is known, so it
    # can offer All sports on a page that spans sports (sport_scope)
    _sport_slot = st.sidebar.container()
    try:                                                        # Nov 25: site-wide "My sportsbook / pick'em app"
        import my_books as MB
        MB.sidebar()
    except Exception:                                           # noqa: BLE001
        pass
    # Nov 23 (owner: phones and tablets): every build -- Auto picks cards on a phone; anyone can switch
    st.sidebar.segmented_control("📱 Layout", ["Auto", "Phone", "Full"], key=_TS.LAYOUT_KEY, default="Auto",
                                 help="Auto: cards on a phone, tables everywhere else. Phone: always cards (good on a "
                                      "small tablet). Full: always the full tables.")
    if audience == "public":
        st.sidebar.caption("🌐 Public build — some tools are owner-only")
    if audience == "owner":
        st.sidebar.toggle("👀 Customer layout", key=NL.PREVIEW_KEY,
                          help="What members see: a Today front page, four sections, your Owner tools at the bottom. "
                               "Turn off for the classic workbench. Your log boxes show either way.")
    commercial = NL.is_commercial(audience, st.session_state.get(NL.PREVIEW_KEY))
    if commercial and audience == "owner":
        st.sidebar.caption("👀 Customer layout — what members see, plus your Owner tools")
    # Nov 10: both builds run this same code, so if their numbers differ it's their settings. Everything the model
    # has learned (the record, calibration, tunings, cold markets) lives in the shared database -- a build that isn't
    # connected to it shows unlearned numbers.
    try:
        if audience == "owner" or not commercial:               # Nov 16: an internal note, not for a paying customer
            st.sidebar.caption(connection_status())
    except Exception:                                           # noqa: BLE001
        pass

    here = Path(__file__).parent
    views_dir = here / "views"

    # Pages that only make sense for a SPECIFIC SET of sports are hidden entirely — not shown
    # greyed out — when a different sport is active.
    sport_only_leads = {
        "5": ("MLB",),                                   # Bullpen Watch -- built directly on
                                                          # mlb_engine's own bullpen-fatigue
                                                          # functions, no WNBA/NFL equivalent
                                                          # exists yet, same posture as Pitching
                                                          # Lab/Dinger Engine below
        "6": ("MLB",),                                   # Game Watch -- same MLB-only posture,
                                                          # built on the same bullpen functions
                                                          # plus build_pitching_slate's FIP
        "7": ("MLB",), "8": ("MLB",), "9": ("MLB",),      # Pitching Lab, Dinger Engine, Matchup Lab (MLB)
        "10": ("WNBA", "NBA", "NCAAMB"),                 # Hot Hand Engine (opponent-adjusted leaderboard)
        "11": ("WNBA", "NBA", "NCAAMB"),                 # Matchup Lab (WNBA/NBA/NCAAMB) — same slot as page 9, different sport
        "12": ("NFL",),                                  # Matchup Lab (NFL) — own page, not the shared basketball one (see its own module docstring for why)
        "13": ("NFL",),                                  # Anytime TD Engine — NFL's Dinger Engine analog
        "14": ("NFL",),                                  # QB Lab — NFL's Pitching Lab analog
        "23": ("UFC",),                                  # UFC Fight Card -- MMA-only, no MLB/NFL equivalent
        "24": ("MLB",),                                  # Highlights -- already gated MLB-only at the
                                                          # page level (its own real fields aren't wired
                                                          # into other sports yet), just never had the
                                                          # matching sidebar-level gate until now.
        "25": ("NFL",),                                  # Hot Hand Engine (NFL) -- own page, not the
                                                          # shared basketball one, same real reasoning
                                                          # as Matchup Lab (NFL)'s own page 12.
        "26": ("MLB",),                                  # Player Lines -- recent-form trend charts,
                                                          # pitcher or batter, MLB's own real markets.
        "27": ("MLB",),                                  # First Innings Totals -- built directly on
                                                          # mlb_engine's own first-N-innings functions,
                                                          # no WNBA/NFL equivalent exists yet.
        "29": ("NCAAF",),                                # QB Lab (NCAAF) -- adapted directly from
                                                          # NFL QB Lab (page 14), confirmed-matching
                                                          # function signatures and output shapes.
        "30": ("NCAAF",),                                # Matchup Lab (NCAAF) -- adapted directly
                                                          # from NFL Matchup Lab (page 12), on real,
                                                          # individually-tested engine functions.
        "31": ("NCAAF",),                                # Player Lines (NCAAF) -- adapted directly
                                                          # from MLB Player Lines (page 26), the fast
                                                          # browse-by-position trend-chart tool.
        "32": ("NCAAF",),                                # Game Lab (NCAAF) -- first game-level
                                                          # modeling page (moneyline/spread/total/
                                                          # quarter/half), built from schedule data
                                                          # + drives cache.
        "33": ("NFL",),                                  # Player Lines (NFL) -- browse-by-position
                                                          # trend charts, adapted from NCAAF/MLB
                                                          # versions, using nflreadpy column names.
        "34": ("NFL",),                                  # Game Lab (NFL) -- moneyline/spread/total
                                                          # + real injury reports via nflreadpy.
        "35": ("NCAAF",),                                # Hot Hand Engine (NCAAF) -- matchup-
                                                          # adjusted slate-wide leaderboard.
        "36": ("NCAAF",),                                # Anytime TD Engine (NCAAF) -- Bernoulli
                                                          # TD probability board.
        "43": ("TENNIS",),                               # Tennis Lab -- picked as its own sport on Home (Nov 5)
        "44": ("INTL",),                                 # International Hoops -- likewise
        "55": ("SOCCER",),                               # Soccer Lab (Nov 13)
        "45": ("NCAAMB",),                               # Game Lab (college basketball) -- game lines
        "46": ("NBA",),                                  # Game Lab (NBA)
        "47": ("NHL",),                                  # Game Lab (NHL)
        "50": ("NBA", "NCAAMB", "WNBA", "NFL", "NCAAF", "NHL"),
        "54": ("NBA", "NCAAMB", "NHL", "WNBA", "INTL", "TENNIS", "NFL", "NCAAF", "SOCCER"),   # Live Games: in-game reads (Nov 12)
        "53": ("NBA", "NFL", "NHL", "NCAAF"),             # Long Shots: tail + price tests cover these (Nov 14)   # Game Script: each sport's own study (Nov 7)
        "41": ("NFL", "NCAAF", "NBA", "NCAAMB", "NHL", "UFC"),                    # Postgame Review -- kickoff snapshots graded vs box scores
        "62": ("NBA", "NFL", "NCAAF", "NCAAMB", "NHL"),   # Weak defenses: league ranks (NBA Nov 25; rest Nov 26; NHL Dec 2)
        "63": ("NBA", "NFL", "NHL", "NCAAF"),             # Alt Lines (Nov 25): the long-shot scan's archived alternates
        "66": ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB"),   # Price Edge (Nov 29): the props sports
        "67": ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB"),   # Trends Finder (Nov 29)
        "38": ("NFL", "NCAAF", "NBA", "NCAAMB", "NHL"),  # Position Matchups -- depth chart vs the opposing
                                                          # defense by position + team head-to-head.
    }

    # REAL, REPORTED GAP CLOSED HERE: these titles all carry a has_projections check that shows
    # "doesn't apply to UFC, head to UFC Fight Card" and st.stop()s immediately for any sport with
    # no projections pipeline (has_projections=False -- currently just UFC) -- confirmed by
    # reading each page's own gate, not assumed. Model Dashboard doesn't literally st.stop(), but
    # every section on it is driven entirely by graded plays that are always [] for such a sport,
    # so it silently renders an all-empty page instead. None of these were graceful degradation in
    # practice — every one was a guaranteed dead end reachable from the sidebar, real clutter for
    # exactly the reason a person reported: a UFC user sees 10 live-looking links that all lead to
    # the same "this isn't for you" message. Matched by TITLE (not page number), same reasoning as
    # owner_only_titles below. Bet Log stays visible on purpose -- it's a real, functional log for
    # any sport with a market_map (UFC has one), not projections-dependent at all.
    projections_only_titles = {"Best Bets", "Graded Picks", "Suggested Parlays", "Speculative Basket",
                               "Edge Board", "Retrospective", "Model Dashboard", "Track Record",
                               "Media Room", "Podcast Studio", "Slip Lab", "Analyst Desk"}

    # Internal/paid tools kept off the Discord/public build — matched by TITLE (not page number)
    # so a future re-numbering of the views/ files can't silently un-gate one of these by
    # accident. Matching by title is also what makes gating "Matchup Lab" here correctly cover
    # all three variants (MLB, WNBA/NBA/NCAAMB, NFL) with one entry, since they share the title.
    # Nov 10: Matchup Lab and Position Matchups opened to the Discord/public build (owner's call); their odds
    # lookups stay behind a button, so opening them spends no Odds API credits.
    # Dec 1 (owner: "direct the orchestra"): + the Office's conductor tools (Morning Orders ... Responsible Gaming)
    owner_only_titles = {"Bet Log", "Media Room", "Podcast Studio", "Edge Board",
                         "Track Record", "Data Health",
                         "Suggested Parlays", "Speculative Basket", "Graded Picks",
                         "Model Dashboard", "First Innings Totals", "Player Lines", "Slip Lab",
                         "Postgame Review", "Progression Plan", "Reports", "My Coach", "Model Performance", "Game Script", "Pocket Plays",
                         "Morning Orders", "Experiment Log", "H2 Line", "Capper League", "Risk Desk", "Book Accounts",
                         "Data Moat", "Business", "Responsible Gaming", "Owner's Card",
                         "Long-shot Finder", "Options for you", "Records Scoreboard", "CTO Picks",
                         "Live Calculator"}
    # Nov 14: Tennis Lab, International Hoops and Long Shots opened to the public build (owner rule: public = owner
    # minus the Bet Log and owner data) -- their log boxes and credit-spending loads stay owner-only

    # leading page-number -> (title, icon, stable url slug). The url_path is the key fix: it pins
    # each page to a predictable URL so reruns keep you on the same page instead of defaulting to
    # Home.
    #
    # NUMBERING, RE-GROUPED DIRECTLY ON REQUEST AFTER A PLATFORM AUDIT (previously reflected build
    # order, not a designed sidebar journey -- recommendation pages and self-grading pages were
    # each scattered across the full 0-22 range with unrelated pages between them): 1-4
    # recommendations (shared board, different lenses), 5-6 moneyline signals, 7-14 deep research,
    # 15 trading desk, 16-19 self-grading/proof (now cross-linked to each other, see each page's
    # own docstring), 20-22 ops/content. Command Center stays 0, the landing page throughout.
    meta = {
        "0": ("Command Center", "🏆", "command_center"),
        "1": ("Best Bets",      "⭐", "best_bets"),
        "2": ("Graded Picks",   "🏅", "graded_picks"),
        "3": ("Suggested Parlays", "🎫", "suggested_parlays"),
        "4": ("Speculative Basket", "🧺", "speculative_basket"),
        "37": ("Slip Lab", "🧪", "slip_lab"),   # model + pressure-test singles/parlays/pick'em slips
        "5": ("Bullpen Watch",  "🛡️", "bullpen_watch"),
        "6": ("Game Watch",     "📡", "game_watch"),
        "7": ("Pitching Lab",   "🎯", "pitching_lab"),
        "8": ("Dinger Engine",  "💣", "dinger_engine"),
        "9": ("Matchup Lab",    "🔬", "matchup_lab"),
        "10": ("Hot Hand Engine", "🔥", "hot_hand_engine"),
        "11": ("Matchup Lab",   "🔬", "matchup_lab"),   # WNBA version — same slot as page 9
        "12": ("Matchup Lab",   "🔬", "nfl_matchup_lab"),   # NFL version — same title, distinct url_path
        "13": ("Anytime TD Engine", "🎯", "anytime_td_engine"),
        "14": ("QB Lab",        "🏈", "qb_lab"),
        "15": ("Edge Board",    "📈", "edge_board"),
        "16": ("Retrospective", "🔍", "retrospective"),
        "17": ("Model Dashboard", "🏆", "model_dashboard"),
        "18": ("Bet Log",       "📒", "bet_log"),
        "19": ("Track Record",  "📊", "track_record"),
        "20": ("Data Health",   "🩺", "data_health"),
        "21": ("Media Room",    "📣", "media_room"),
        "22": ("Podcast Studio", "🎙️", "podcast_studio"),
        "23": ("UFC Fight Card", "🥊", "ufc_fight_card"),
        "24": ("Highlights",    "✨", "highlights"),
        "25": ("Hot Hand Engine", "🔥", "nfl_hot_hand_engine"),   # NFL version — same title as
                                                                  # page 10, distinct url_path
        "26": ("Player Lines",   "📉", "mlb_player_lines"),
        "27": ("First Innings Totals", "1️⃣", "mlb_first_innings_totals"),
        "28": ("League Schedules", "📅", "league_schedules"),
        "29": ("QB Lab",         "🏈", "ncaaf_qb_lab"),   # NCAAF version — same title as page 14, distinct url_path
        "30": ("Matchup Lab",    "🔬", "ncaaf_matchup_lab"),   # NCAAF version — same title as page 9/11/12, distinct url_path
        "31": ("Player Lines",   "📉", "ncaaf_player_lines"),   # NCAAF version — same title as page 26, distinct url_path
        "32": ("Game Lab",      "🏟️", "ncaaf_game_lab"),
        "33": ("Player Lines",   "📉", "nfl_player_lines"),   # NFL version — same title, distinct url_path
        "34": ("Game Lab",      "🏟️", "nfl_game_lab"),       # NFL version — same title, distinct url_path
        "35": ("Hot Hand Engine", "🔥", "ncaaf_hot_hand_engine"),   # NCAAF version
        "36": ("Anytime TD Engine", "🎯", "ncaaf_anytime_td_engine"),  # NCAAF version
        "38": ("Position Matchups", "🧭", "position_matchups"),   # depth chart vs opposing defense + H2H
        "39": ("Analyst Desk", "🎙️", "analyst_desk"),   # angles + hidden gems + commentary + graded record
        "40": ("Analyst Record", "🧾", "analyst_record"),   # public, verifiable record of every locked call
        "41": ("Postgame Review", "🩻", "postgame_review"),   # kickoff snapshots graded vs box scores + approvals
        "42": ("Progression Plan", "🧭", "progression_plan"),   # the slow-build business framework, from the Bet Log
        "43": ("Tennis Lab", "🎾", "tennis_lab"),   # ATP/WTA surface Elo vs the books (tracking)
        "44": ("International Hoops", "🌍", "intl_hoops"),   # EuroLeague / NBL ratings vs the books (tracking)
        "55": ("Soccer Lab", "⚽", "soccer_lab"),   # Europe / MLS / Liga MX goals model + sharp line (tracking, Nov 13)
        "45": ("Game Lab", "🏟️", "ncaamb_game_lab"),   # college basketball spreads/totals/ML (tracking)
        "46": ("Game Lab", "🏟️", "nba_game_lab"),      # NBA spreads/totals/ML (ratings vs the books)
        "47": ("Game Lab", "🏟️", "nhl_game_lab"),      # NHL puck lines/totals/ML
        "48": ("Reports", "📑", "reports"),             # P&L statements for any period + CSV / PDF (Nov 6)
        "49": ("Model Performance", "📊", "model_performance"),   # Investor Relations: the edge evidence (Nov 6)
        "50": ("Game Script", "🎬", "game_script"),
        "51": ("My Coach", "🧑‍🏫", "my_coach"),
        "57": ("Today", "🏠", "today"),                  # the customer's front page (commercial layout only, Nov 16)
        "61": ("Pick'em Board", "🎲", "pickem_board"),
        "64": ("Test list", "🎯", "test_list"),
        "65": ("Rule scoreboard", "📈", "rule_scoreboard"),   # Nov 26: the Rulebook's records and trends (Office)          # Nov 26: the owner's 🃏 / 💰 / 🧪 close-gap list (Office)  # PrizePicks / Underdog / Pick6 lines, books-checked (Nov 18)
        "62": ("Soft Spots", "🎯", "soft_spots"),        # tonight's softest defense-vs-position spots, NBA (Nov 25)
        "63": ("Alt Lines", "📐", "alt_lines"),          # alternate rungs' hit rates vs break-even (Nov 25)
        "68": ("Pocket Plays", "👝", "pocket_plays"),    # Nov 30 (owner): small-stake long shots, Office only
        "66": ("Price Edge", "💲", "price_edge"),        # every price that beats the market's fair price (Nov 29)
        "69": ("Market Guide", "🧭", "market_guide"),    # Dec 1 (owner): play / watch / pass by sport and market
        # Dec 1 (owner: "direct the orchestra"): the Office's conductor tools
        "70": ("Morning Orders", "🎼", "morning_orders"),
        "71": ("Experiment Log", "🧪", "experiment_log"),
        "72": ("H2 Line", "📐", "h2_line"),
        "73": ("Capper League", "🏆", "capper_league"),
        "74": ("Risk Desk", "🛡️", "risk_desk"),
        "75": ("Book Accounts", "🏦", "book_accounts"),
        "76": ("Data Moat", "🏰", "data_moat"),
        "77": ("Business", "📊", "business"),
        "78": ("Responsible Gaming", "🤝", "responsible_gaming"),
        "79": ("Owner's Card", "📋", "owners_card"),
        "80": ("Long-shot Finder", "🎰", "long_shot_finder"),
        "81": ("Options for you", "📥", "options_for_you"),   # Dec 1 (owner): the executive assistant's inbox
        "82": ("Official Record", "🏁", "official_record"),   # Dec 2 (owner): the baseline P/L from Dec 2, 11 AM ET
        "83": ("Scout", "🕷️", "scout"),                 # Dec 2 (owner): the always-on spider's hunting grounds
        "84": ("DMV Daily", "📰", "dmv_daily"),          # Dec 2 (owner): the daily DMV desk report, public (media passes)
        "85": ("Edge Reports", "📡", "edge_reports"),    # Dec 3 (owner): the alert feed, off Discord and on the site
        "87": ("Records Scoreboard", "🚦", "records_scoreboard"),   # Dec 5 (owner): every pick record, Office only
        "89": ("CTO Picks", "🧠", "cto_picks"),   # Dec 7 (owner): the CTO's own picks, Office only
        "90": ("Live Calculator", "🧮", "live_calculator"),   # Dec 11 (owner): live math for leagues with no feed
        "86": ("Discord Picks", "📣", "discord_picks"),  # Dec 3 (owner): the record's picks, trend-checked, own record
        "67": ("Trends Finder", "🔎", "trends"),         # how a kind of read has done (Nov 29)
        "59": ("Promotions", "🎁", "promotions"),       # the books' recurring promotions + the tools that play them (Nov 17)
        "58": ("Players", "👤", "players"),              # every player tool behind one switcher (commercial only, Nov 16)
        "56": ("Model Record", "📊", "model_record"),    # the model's graded record, no Bet Log: the public proof page (Nov 16)
        "54": ("Live Games", "🔴", "live_games"),        # in-game win chance / projected final / fair live lines (Nov 12)
        "53": ("Long Shots", "💎", "long_shots"),        # alternate-line value vs the model's honest chance (Nov 10)          # simple tables from your own bets: what works, what to stop (Nov 8)     # props under each kind of game + script tickets, every props sport (Nov 7)
    }

    # SIDEBAR SECTIONS, added directly on request: st.navigation natively supports a
    # dict-of-lists (each key becomes a real, collapsible section header in the sidebar) instead
    # of one flat list -- confirmed directly against Streamlit's own docs before using it, not
    # assumed. 6 sections. Started at 7 (the original platform-audit grouping), consolidated to
    # 5 after real, reported sidebar clutter, then split back to 6 directly on request once
    # "Research & Signals" (merged from the old Live Signals + Deep Research + Trading Desk) grew
    # to the sidebar's single largest section. This split back out along the SAME real line the
    # original 7-section grouping already used -- Live Signals is specifically tonight's-game
    # tools (bullpen freshness, game-day signals), Deep Research is projection/analysis tools
    # (pitch-level and matchup-level modeling) -- not an arbitrary 50/50 cut. Edge Board (still
    # only 1 item on its own) stayed folded into Deep Research rather than getting its own
    # section, since a true 1-item section was the original problem this whole restructuring
    # started from.
    #
    # SECTION NAMES ARE UPPERCASE for visual prominence against the page links beneath them --
    # a genuinely safe way to do this (see this comment's own earlier reasoning, preserved
    # below): CSS targeting Streamlit's own internal sidebar DOM (stSidebarNav,
    # stSidebarNavItems) is confirmed unreliable across releases, so uppercase text -- a plain
    # Python string, no dependency on internals that could silently stop working -- is the lever
    # used here instead.
    SECTION_OF = {}
    for k in ("0", "28", "57", "59"):
        SECTION_OF[k] = "🏠 START HERE"
    for k in ("1", "2", "3", "4", "61", "37", "23", "24", "39", "50", "53", "66"):
        SECTION_OF[k] = "🎯 RECOMMENDATIONS"
    for k in ("5", "6", "54", "85"):
        SECTION_OF[k] = "🛰️ LIVE SIGNALS"
    for k in ("7", "8", "9", "10", "11", "12", "13", "14", "15", "25", "26", "27", "29", "30", "31", "32", "33", "34", "35", "36", "43", "44", "45", "46", "47", "55", "58", "38", "62", "63", "67"):
        SECTION_OF[k] = "🔬 DEEP RESEARCH"
    for k in ("16", "17", "18", "19", "40", "41", "42", "48", "51", "56", "64", "65", "68", "69", "82",
              "70", "71", "72", "73", "74", "75", "76", "77", "78", "79", "80", "81", "83", "87", "89", "90"):
        SECTION_OF[k] = "🔍 SELF-GRADING & PROOF"
    for k in ("20", "21", "22"):
        SECTION_OF[k] = "📣 OPS & CONTENT"
    for k in ("84", "86"):
        SECTION_OF[k] = "📰 H2 MEDIA"               # Dec 2 (owner): public on both builds -- the media credential record
    for k in ("49",):
        SECTION_OF[k] = "💼 INVESTOR RELATIONS"     # Nov 6: material for investors (owner only)

    def lead(name: str) -> str:
        """Leading page number as a string ('10_Matchup_Lab.py' -> '10'), else the stem."""
        m = re.match(r"(\d+)", name)
        return m.group(1) if m else Path(name).stem

    # Sort by the NUMERIC leading value so 10 comes after 9 (not after 1 alphabetically).
    view_files = sorted(views_dir.glob("*.py"),
                        key=lambda p: (int(lead(p.name)) if lead(p.name).isdigit() else 999, p.name))

    # Home is the landing page but NOT a forced default fallback (default= is intentionally
    # omitted, so a rerun on any other page stays on that page). Placed in its own section
    # alongside Command Center (see SECTION_OF above) rather than left unsectioned -- st.
    # navigation's dict mode sections everything or nothing, there's no supported way to mix a
    # loose top-level page with sectioned ones (confirmed directly against Streamlit's own docs).
    # Nov 17 (owner's design): Today -- every sport at a glance -- is the entry page (first page = the landing page);
    # Home is one sport's desk, opened from Today's sport buttons or the sidebar.
    sections: dict = {"🏠 START HERE": ([] if commercial else [st.Page(str(here / "Today.py"), title="Today", icon="📅",
                                                                        url_path="today")])
                      + [st.Page(str(here / "Home.py"), title="Sport desk" if not commercial else "Home", icon="🏠",
                                 url_path="home")]}
    lab = active_sport in sports.LAB_SPORTS
    # Nov 18 (owner): the Office pages leave every sport's sidebar; owner build only, behind their own password
    import office as OF
    # Nov 25 (owner): the Owner Office stays reachable while he previews the commercial layout (owner build only;
    # a real commercial deployment never has it)
    office_on = audience == "owner"
    office: dict = {}
    if office_on and not commercial:
        sections["🏠 START HERE"].append(st.Page(str(here / "Owner_Office.py"), title="Owner Office", icon="🔐",
                                                url_path="owner_office"))
    if not commercial:                                          # Nov 21: the restart button (its own password)
        sections["🏠 START HERE"].append(st.Page(str(here / "Maintenance.py"), title="Restart the site", icon="🛠️",
                                                url_path="maintenance"))
    page_of: dict = {}                                          # Nov 19: url_path -> (lead, title), for the sport bar

    def page_ok(key: str, title: str, sp: str) -> bool:
        """Would this page be in the menu for sport `sp`? (the sport gates below, for any sport)"""
        if sp in sports.LAB_SPORTS and key not in (sports.LAB_PAGES[sp],) + sports.LAB_COMMON_PAGES:
            return False
        req = sport_only_leads.get(key)
        if req and sp not in req:
            return False
        if title in projections_only_titles and not sports.get(sp).has_projections:
            return False
        return not (key == "58" and sp not in PH.SPORTS)

    for f in view_files:
        key = lead(f.name)
        if OF.is_office_page(key) and (office_on or not commercial):
            if office_on and OF.unlocked(st.session_state):
                title, icon, slug = meta.get(key, (f.stem, "📄", f"page_{key}"))
                _pg = st.Page(str(f), title=title, icon=icon, url_path=slug)
                if key in OF.FIRST_IN_SECTION:                  # Dec 1: the Owner's card heads its section
                    office.setdefault(OF.PAGES[key], []).insert(0, _pg)
                else:
                    office.setdefault(OF.PAGES[key], []).append(_pg)
            continue
        if lab and key not in (sports.LAB_PAGES[active_sport],) + sports.LAB_COMMON_PAGES + (("56", "57") if commercial else ()):
            continue  # Tennis / Intl Hoops: their own lab page, the Bet Log and the Progression Plan only
        required_sports = sport_only_leads.get(key)
        if required_sports and active_sport not in required_sports:
            continue  # e.g. Dinger Engine makes no sense once WNBA/NBA is selected, and vice versa
        title, icon, slug = meta.get(key, (f.stem, "📄", f"page_{key}"))
        if title in projections_only_titles and not sports.get(active_sport).has_projections:
            continue  # Best Bets / Graded Picks / Edge Board / Retrospective / etc: every one of
                      # these is a guaranteed dead end for an outcome-based sport like UFC -- see
                      # projections_only_titles' own comment above for the real, reported gap this closes
        if title in owner_only_titles and (audience != "owner" or commercial):
            continue  # Bet Log / Media Room / Podcast Studio / Edge Board / Matchup Lab / Track Record: owner deployment only
        if title in getattr(NL, "OWNER_SITE_ONLY", ()) and audience != "owner":
            continue  # Dec 4 (owner): Schedule -- Today shows each day's games; the season view is the owner's
        if title in NL.COMMERCIAL_ONLY and not commercial:
            continue  # Today / Players are the customer's pages; the owner and Discord sidebars keep their own
        if key == "58" and active_sport not in PH.SPORTS:
            continue  # Players: only sports that have player views
        if title == "Model Record" and audience == "public" and not commercial:
            continue  # Nov 16: the Discord build stays exactly as it was until the owner switches it over
        if commercial and title in NL.HIDDEN_PAGES:                 # Dec 1: reached by a button (Promotions -> KOTC)
            sections.setdefault(NL.HIDDEN_PAGES[title], []).append(
                st.Page(str(f), title=title, icon=icon, url_path=slug, visibility="hidden"))
            page_of[slug] = (key, title)
            continue
        if commercial and NL.commercial_section(title) is None:
            continue  # not part of the customer product (Command Center, Retrospective ...)
        section = NL.commercial_section(title) if commercial else SECTION_OF.get(key, "🔬 DEEP RESEARCH")   # a real, sensible default for any
        # future page whose number isn't added to SECTION_OF yet -- never silently disappears,
        # never crashes, just lands somewhere reasonable until explicitly categorized.
        sections.setdefault(section, []).append(st.Page(str(f), title=NL.label(title) if commercial else title,
                                                        icon=icon, url_path=slug,
                                                        visibility="hidden" if (key in sports.DESK_PAGES
                                                                                and not commercial) else "visible"))
        page_of[slug] = (key, title)

    # Nov 18 (owner): League Schedules right under Today, the Owner Office at the bottom of START HERE
    _rank = {"today": 0, "league_schedules": 1, "home": 2, "owner_office": 98, "maintenance": 99}
    if "🏠 START HERE" in sections and not commercial:
        sections["🏠 START HERE"] = sorted(sections["🏠 START HERE"],
                                          key=lambda p: _rank.get(getattr(p, "url_path", "") or "today", 50))
    # Bold/colored sidebar section-header styling was attempted here and confirmed (via a real
    # screenshot, pixel-sampled) to be inert against this Streamlit version's actual DOM -- see
    # the "CSS risk" section of the project handoff. Removed rather than left as dead code.
    # UPPERCASE section names remain the confirmed, real, working lever for visual separation.
    if commercial and not (office_on and OF.active(st.session_state)):
        if office_on:                                           # Nov 25: the owner's own tools, last in the preview
            sections["🔐 OWNER (only you see this)"] = [
                st.Page(str(here / "Owner_Office.py"), title="Owner Office", icon="🔐", url_path="owner_office"),
                st.Page(str(here / "Maintenance.py"), title="Restart the site", icon="🛠️", url_path="maintenance")]
        sections = NL.arrange(sections)      # customer order; Today replaces Home
        # Nov 25 (owner, the day it went live: "there is no way to return to a sports selector"): a real sport picker
        # in the customer sidebar -- Today's bar was the only way to change sport
        _cnav = st.navigation(sections)
        _SC.on_page(getattr(_cnav, "url_path", ""))             # Dec 4 (owner): every page opens on All sports
        sports.render_sport_selector(picker=True, multi=_SC.is_multi(getattr(_cnav, "url_path", "")),
                                     slot=_sport_slot)
        # Nov 27: Today's "Live now" strip changes the sport and parks the Live page here (it only exists in the
        # menu once the menu is built for that sport)
        _goto = st.session_state.pop("_goto_page", None)
        if _goto:
            for _pgs in sections.values():
                for _pg in _pgs:
                    if getattr(_pg, "url_path", None) == _goto and getattr(_cnav, "url_path", None) != _goto:
                        st.switch_page(_pg)
        _page_extras(audience, getattr(_cnav, "url_path", None))
        _cnav.run()
        _rg_footer(audience)
        return
    # Nov 17 (owner): on the Today entry page no sport is chosen yet, so the sidebar shows only START HERE and the
    # model's 30-day record -- not "Sport: ..." and the sport's pages, which would contradict the page. The page the
    # browser asked for is resolved first (hidden menu), then the menu is drawn for it.
    if office_on and OF.active(st.session_state):
        # Nov 18 (owner): a Today link at the very top of the Office menu, above Owner Office, so there is always a
        # way out. The Office door stays the default page (entering the Office lands on it, not on Today); picking
        # Today leaves the Office the same way the "Back to Today" button does.
        door = [st.Page(str(here / "Owner_Office.py"), title="Owner Office", icon="🔐", url_path="owner_office",
                        default=True)]
        today_pg = next((p for ps in sections.values() for p in ps if getattr(p, "title", None) == "Today"), None)
        office_nav = {"🏠 START HERE": [today_pg]} if today_pg is not None else {}
        office_nav["🔐 OWNER OFFICE"] = door
        for sec in OF.SECTION_ORDER[1:]:
            if office.get(sec):
                office_nav[sec] = office[sec]
        if st.sidebar.button("⬅ Back to Today", key="office_back"):
            OF.leave(st.session_state)
            st.rerun()
        page = st.navigation(office_nav)
        _SC.on_page(getattr(page, "url_path", ""))              # Dec 4 (owner): every page opens on All sports
        st.session_state["_office_mode_sport_picker"] = True     # Nov 25: a real sport picker inside the Office
        try:
            sports.render_sport_selector(multi=_SC.is_multi(getattr(page, "url_path", "")), slot=_sport_slot)   # Nov 27 (owner): Sport at the top, as everywhere
        finally:
            st.session_state["_office_mode_sport_picker"] = False
        if today_pg is not None and getattr(page, "title", None) == "Today":
            OF.leave(st.session_state)
            st.rerun()
        import time as _psc_time
        _psc_t0 = _psc_time.time()
        page.run()
        _sweep_boards(_psc_t0)
        return
    # the Office's pages stay resolvable while it is unlocked, so leaving from one of them lands cleanly on Today
    hidden = dict(sections)
    if office:
        hidden["🔐 OWNER OFFICE"] = [p for ps in office.values() for p in ps]
    target = st.navigation(hidden, position="hidden")
    _SC.on_page(getattr(target, "url_path", ""))                # Dec 4 (owner): every page opens on All sports
    if st.session_state.get("_goto_page") == "today":
        st.session_state.pop("_goto_page", None)
        today = next((p for p in sections["🏠 START HERE"] if getattr(p, "title", None) == "Today"), None)
        if today is not None and getattr(target, "title", None) != "Today":
            st.switch_page(today)
    # Nov 27 (owner: "synergy site wide"): the classic workbench gets the same Sport picker in the same top slot. On
    # Today (every sport, no filter of its own) it reads All sports, and picking a sport opens that sport's desk.
    _going = st.session_state.get("_goto_page") not in (None, "today")
    if getattr(target, "title", None) == "Today" and not _going:  # the default page reports an empty url_path
        sports.render_sport_selector(picker=True, multi=True, slot=_sport_slot, sport_goto="home")
        _today_sidebar()
        st.navigation({"🏠 START HERE": sections.get("🏠 START HERE", [])}).run()
        _sweep_boards(float('inf'))                    # Nov 30: Today uses no board -- drop them all
        return
    nav = st.navigation(sections)
    sports.render_sport_selector(picker=True, multi=_SC.is_multi(getattr(nav, "url_path", "")), slot=_sport_slot)
    # Nov 17: a page that changed the sport and wants another sport's page (Promotions -> King of the Court) parks its
    # target here; it can only be switched to once the menu is built for the new sport.
    goto = st.session_state.pop("_goto_page", None)
    if goto:
        for pages in sections.values():
            for pg in pages:
                if getattr(pg, "url_path", None) == goto or (goto == "today" and getattr(pg, "title", None) == "Today"):
                    st.switch_page(pg)
    sport_bar(getattr(nav, "url_path", None), page_of, keys, page_ok)
    _CG.watchdog()                                          # Nov 20: clear caches before memory runs out
    import time as _psc_time
    _psc_t0 = _psc_time.time()
    _page_extras(audience, getattr(nav, "url_path", None))
    try:
        nav.run()
        _rg_footer(audience)
        st.session_state["_reload_retry"] = False
        _sweep_boards(_psc_t0)                                  # Nov 30: only this page's board stays in the session
    except Exception as _exc:                                   # noqa: BLE001
        # Nov 20: a code reload caught this page mid-import -- run it once more instead of showing the crash
        if _CG.is_reload_race(_exc) and not st.session_state.get("_reload_retry"):
            st.session_state["_reload_retry"] = True
            import time as _time
            _time.sleep(0.5)
            st.rerun()
        raise



@st.cache_data(ttl=600, show_spinner=False)
def _rg_settings():
    import rg as _RG
    return _RG.settings()


OWN_BAR = ("", "today", "best_bets", "pickem_board", "live_games")   # pages that draw their own


def sport_pill_label(k: str) -> str:
    """Dec 8 (click-through QC): the same pill names as Today's bar -- "🏀 NCAAMB", "🌍 INTL · beta" -- on every page."""
    sp = sports.get(k)
    return f"{sp.icon} {k}" + (" · beta" if k in sports.LAB_SPORTS else "")


def _top_sport_bar(audience, slug) -> None:
    """Dec 8 (owner: "every page is a new discovery"): the sport pills at the top of every page where the sport
    matters, in the same place and style as Today's -- All sports first where the page spans sports, only the sports
    themselves on a one-league tool. Same choice as the sidebar picker (sport_scope)."""
    import sport_scope as _SCB
    if st.session_state.pop("_bar_drawn", False):                # the classic layout's bar is already on the page
        return
    p = slug or ""
    one = _SCB.is_one_sport(p)
    if p in OWN_BAR or not (one or p in _SCB.MULTI_PAGES):
        return
    keys = [s_.key for s_ in sports.selectable_sports(audience != "public")]
    if p in _SCB.GAMES_PAGES.values():                          # Dec 8 (click-through QC): a Games page offers the
        keys = [k for k in keys if k in _SCB.GAMES_PAGES]       # sports that have a Games page (no dead end on Today)
    opts = keys if one else [ALL_SPORTS] + keys
    if len(opts) < 2:
        return
    cur = _SCB.current()
    now = ALL_SPORTS if (not one and cur in (_SCB.ALL, _SCB.MANY)) else st.session_state.get("sport")

    def _switch():
        k = st.session_state.get("_top_sport_bar")
        if k:
            _SCB.choose(_SCB.ALL if k == ALL_SPORTS else k)
            nxt = _SCB.games_page_for(p, k)
            if nxt:                                             # Dec 8 (click-through QC): Games on NBA -> NHL opened
                st.session_state["_goto_page"] = nxt            # Today; the NHL Game Lab is a different page
    st.session_state["_top_sport_bar"] = now if now in opts else None
    st.pills("Sport", opts, key="_top_sport_bar", on_change=_switch, label_visibility="collapsed",
             format_func=lambda k: "🌐 All sports" if k == ALL_SPORTS else sport_pill_label(k))


def _page_extras(audience, slug) -> None:
    """Dec 1 (owner): count the page view (usage.py: counts only) and, on his switch, the responsible-gaming line in
    the members' sidebar."""
    st.session_state.pop("_table_league", None)                # Dec 8: a page names its own league, never the last one's
    try:                                                        # Dec 4 (owner): a one-league tool says which league
        import sport_scope as _SCX
        import components as C                                  # Dec 8 (owner audit): the same bar on every page,
        C.AFTER_HEADER.clear()
        C.AFTER_HEADER.append(lambda: _top_sport_bar(audience, slug))   # drawn under the page's title (QC)
        if _SCX.is_one_sport(slug):
            if st.session_state.pop(_SCX.NOTE_KEY, False):
                st.toast("This page shows one league at a time. 🌐 All sports is on Today, All picks, Pick'em, Live, "
                         "Schedule and the records.", icon="🌐")
    except Exception:                                           # noqa: BLE001
        pass
    try:
        import uuid as _uuid
        import usage as _US
        sid = st.session_state.setdefault("_usage_sid", _uuid.uuid4().hex)
        try:                                                    # Dec 8 (QC): our own robots (keep-warm, the morning
            _ua = str(st.context.headers.get("User-Agent") or "")   # audit, the QC crawls) are not members
        except Exception:                                       # noqa: BLE001
            _ua = ""
        if not _US.is_robot(_ua):
            _US.hit(audience, slug, sid)
    except Exception:                                           # noqa: BLE001 -- counting never costs a page
        pass
    try:
        s = _rg_settings()
        import rg as _RG
        if _RG.footer_on(s):
            st.sidebar.caption("🤝 " + _RG.line(s))
    except Exception:                                           # noqa: BLE001
        pass


def _rg_footer(audience) -> None:
    try:
        s = _rg_settings()
        import rg as _RG
        if _RG.footer_on(s):
            st.caption("🤝 " + _RG.line(s))
    except Exception:                                           # noqa: BLE001
        pass

def sport_bar(url_path, page_of: dict, keys, page_ok) -> None:
    """Nov 19 (owner: "command center does not give the option to select a sport"): a sport picker at the top of every
    sport page -- only the sports this page exists for, so switching never lands on a missing page. The pick is the
    shared one (session "sport"): the sidebar, the desk and every other page follow it. Not on Today (every sport),
    the Sport desk (its own picker) or the Owner Office."""
    if url_path not in page_of:
        return
    key, title = page_of[url_path]
    opts = [k for k in keys if page_ok(key, title, k)]
    if len(opts) < 2:
        return
    whole = url_path == "command_center"                         # Nov 19 (owner): "All" = the tool as a whole
    if whole:
        opts = [ALL_SPORTS] + opts

    import sport_scope as _SCB                                  # Nov 27: the same choice as the sidebar picker

    def _switch():
        k = st.session_state.get("_sport_bar")
        if k:
            _SCB.choose(_SCB.ALL if k == ALL_SPORTS else k)
    cur = ALL_SPORTS if whole and _SCB.current() in (_SCB.ALL, _SCB.MANY) else st.session_state.get("sport")
    st.session_state["_sport_bar"] = cur if cur in opts else None
    st.session_state["_bar_drawn"] = True                       # Dec 8: the page-level bar below steps aside
    st.pills("Sport", opts, key="_sport_bar", on_change=_switch, label_visibility="collapsed",
             format_func=lambda k: "🌐 All sports" if k == ALL_SPORTS else sport_pill_label(k))


ALL_SPORTS = "__all__"


if __name__ == "__main__":
    run()
