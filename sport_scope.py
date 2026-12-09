"""
sport_scope.py -- one sport choice for the whole site: the sidebar's Sport picker and a page's own sport filter are the
same control (Nov 27).

Owner, Nov 27: "there could be some confusion between what the sidebar shows as a selected sport, in this case NFL
Football, and what the main page shows, in this case all sports. I believe these should be synched and either
filtering mechanism should control the page display."

The state, in session:
  "sport"      -- the one sport every single-sport page shows (as before);
  "cc_all"     -- True when "All sports" is the choice (the flag Command Center already used);
  "sport_many" -- the sports picked when a page's filter holds several (shown in the sidebar as "Several sports").
Pages that span sports (MULTI_PAGES: Today, Test list, Rule scoreboard, Analyst record, My coach, Command Center) offer
"🌐 All sports" in the sidebar picker too; a page's own filter reads its starting value from here (seed_*) and writes
back on change (from_*), so whichever control is used, the other shows the same thing. On a single-sport page the
sidebar shows that page's sport (All sports can't apply there). Never raises.
"""
from __future__ import annotations

from typing import List, Optional, Sequence

ALL = "__all__"
MANY = "__many__"
FLAG = "cc_all"
MANY_KEY = "sport_many"
MULTI_PAGES = ("today", "test_list", "rule_scoreboard", "analyst_record", "my_coach", "command_center", "",
               "pickem_board",                                   # Nov 27: the Pick'em board spans sports
               "long_shots",                                     # Nov 30 (owner): all sports' long shots in one list
               "price_edge",                                     # Dec 2 (owner): best prices across every sport
               "official_record", "discord_picks",               # Dec 3 (owner): All sports by default, a sport filters
               "league_schedules",                               # Dec 4 (owner): every sport's games for a day
               "best_bets", "live_games")                        # Dec 4 (owner, "yes"): All picks and Live too
# Dec 4: tools that study one league's numbers -- they say which league they show, and All sports isn't offered as a
# jump to Today from them any more
LAB_GAMES = ("intl_hoops", "soccer_lab", "tennis_lab")     # Dec 8 (click-through QC): Games for the lab sports
ONE_SPORT_PAGES = ("players", "soft_spots", "alt_lines", "trends", "market_guide", "model_record", "analyst_desk")
NOTE_KEY = "_scope_one_sport_note"


GAMES_PAGES = {"NBA": "nba_game_lab", "NHL": "nhl_game_lab", "NCAAMB": "ncaamb_game_lab", "NFL": "nfl_game_lab",
               "NCAAF": "ncaaf_game_lab", "INTL": "intl_hoops", "SOCCER": "soccer_lab", "TENNIS": "tennis_lab"}


def games_page_for(here: str, sport: str):
    """Dec 8 (click-through QC): each sport's Games page is its own page, so a sport picked on one of them moves the
    member to that sport's Games page -- not to Today, where the menu's fallback used to land him."""
    if here in GAMES_PAGES.values() and GAMES_PAGES.get(sport) not in (None, here):
        return GAMES_PAGES[sport]
    return None


def is_one_sport(url_path: Optional[str]) -> bool:
    p = url_path or ""
    return p in ONE_SPORT_PAGES or p.endswith("_game_lab") or p in LAB_GAMES   # Dec 8: every Games page


def _ss():
    import streamlit as st
    return st.session_state


def wanted() -> Optional[set]:
    """Dec 3: the sports a multi-sport page shows -- None for All sports, else the chosen one(s)."""
    cur = current()
    if cur == ALL or not cur:
        return None
    return set(many()) if cur == MANY else {cur}


PAGE_KEY = "_scope_page"
KEEP_KEY = "_scope_keep"


def on_page(url_path: Optional[str]) -> None:
    """Dec 4 (owner: "all tabs in the sidebar open with all sports as a default ... when a sport is selected then
    navigate to a different tab and then return to the original, it is not defaulting back to all sports"): a sport
    choice holds on the page it was made on; opening another page starts it on All sports again. One-sport pages keep
    showing the last sport ("sport" is left alone). A move the choice itself asked for -- picking a sport that opens
    its desk, the Live strip parking the Live page (both park "_goto_page") -- carries the choice across. Never raises."""
    try:
        ss = _ss()
        here = url_path or ""
        if ss.get("_goto_page"):                                # this run hands off to another page: keep the choice
            ss[KEEP_KEY] = True
        last = ss.get(PAGE_KEY)
        if last is not None and last != here:
            if ss.get(KEEP_KEY):
                ss[KEEP_KEY] = False
            else:
                ss[MANY_KEY] = []
                ss[FLAG] = True
        elif last == here and not ss.get("_goto_page"):
            ss[KEEP_KEY] = False
        ss[PAGE_KEY] = here
    except Exception:                                           # noqa: BLE001
        pass


def is_multi(url_path: Optional[str]) -> bool:
    """Does this page span sports? ("" = the default page, Today in the customer layout.)"""
    return (url_path or "") in MULTI_PAGES


# --------------------------------------------------------------------------- the state
def current() -> str:
    """ALL, MANY or a sport key."""
    ss = _ss()
    if ss.get(MANY_KEY):
        return MANY
    if ss.get(FLAG, True):                                      # a new visit starts on All sports (owner rule)
        return ALL
    return ss.get("sport") or ""


def many() -> List[str]:
    return list(_ss().get(MANY_KEY) or [])


def choose(k: Optional[str]) -> None:
    """The one place the choice changes: ALL, or a sport key."""
    ss = _ss()
    ss[MANY_KEY] = []
    if not k or k == ALL:
        ss[FLAG] = True
    elif k != MANY:
        ss[FLAG] = False
        ss["sport"] = k


def choose_many(sel: Sequence[str]) -> None:
    """A page filter holding several sports (none = All, one = that sport)."""
    sel = [k for k in sel or [] if k]
    if len(sel) <= 1:
        choose(sel[0] if sel else ALL)
        return
    ss = _ss()
    ss[FLAG] = False
    ss[MANY_KEY] = list(sel)
    ss["sport"] = sel[-1]                                       # single-sport pages open on the last one picked


# --------------------------------------------------------------------------- a page's own filter
def seed_single(key: str, options: Sequence[str], all_value: str = ALL) -> None:
    """Set a single-choice filter (pills / radio / selectbox) to the site's choice before it is drawn."""
    cur = current()
    val = all_value if cur in (ALL, MANY) else cur
    if val not in options:
        val = all_value if all_value in options else None
    try:
        _ss()[key] = val
    except Exception:                                           # noqa: BLE001
        pass


def from_single(key: str, all_value: str = ALL) -> None:
    v = _ss().get(key)
    choose(ALL if (v is None or v == all_value) else v)


def seed_multi(key: str, options: Sequence[str]) -> None:
    """Set a multi-select filter ([] = all sports) to the site's choice before it is drawn."""
    cur = current()
    if cur == ALL:
        val = []
    elif cur == MANY:
        val = [k for k in many() if k in options]
    else:
        val = [cur] if cur in options else []
    try:
        _ss()[key] = val
    except Exception:                                           # noqa: BLE001
        pass


def from_multi(key: str) -> None:
    choose_many(list(_ss().get(key) or []))


# --------------------------------------------------------------------------- the sidebar picker
def sidebar_options(keys: Sequence[str], multi: bool = True) -> List[str]:
    """The same list on every page: a picker whose options change between pages is a new widget to the browser, which
    can send back its first option (All sports) and wipe the choice (seen live, Nov 27)."""
    return [ALL] + list(keys)


def sidebar_value(keys: Sequence[str], multi: bool) -> str:
    """All sports on a page that spans sports when that's the choice (several picked shows as All sports here; the
    page's filter lists them); otherwise the sport the page shows."""
    cur = current()
    if multi and cur in (ALL, MANY):
        return ALL
    sp = _ss().get("sport")
    return sp if sp in keys else (list(keys) or [""])[0]


def pick_from_sidebar(k: Optional[str], multi: bool, office: bool = False, sport_goto: Optional[str] = None) -> None:
    """The sidebar picker changed. All sports on a single-sport page opens Today (every sport) -- there is no
    all-sports version of that page."""
    if not k:
        return
    if k == ALL and not multi and not office:
        # Dec 4 (owner): All sports used to jump to Today without a word. A one-league page stays put and says why;
        # the picker goes back to the league shown on the next run (sidebar_value).
        _ss()[NOTE_KEY] = True
        return
    choose(k)
    if k != ALL and sport_goto:                               # a page with no sport filter of its own (the classic
        _ss()["_goto_page"] = sport_goto                        # Today) opens that sport's desk


def label(k: str, get=None) -> str:
    if k == ALL:
        return "🌐 All sports"
    try:
        sp = (get or __import__("sports").get)(k)
        import sports as _S                                     # Dec 9: the sidebar names a sport the way every
        return f"{sp.icon} {k}" + (" · beta" if k in _S.LAB_SPORTS else "")   # page's sport bar does
    except Exception:                                           # noqa: BLE001
        return str(k)
