"""
table_style.py -- one look for every table on the site (Nov 23).

Owner, Nov 23: "Can you center all column headers?" Streamlit's tables (st.dataframe / st.data_editor, and the same
calls on columns, tabs and expanders) align a header with its column's content, and there is no header-only setting,
so every column is centered -- header and cells -- unless a page sets its own alignment. Installed once from the
entry point (streamlit_app.py), like cache_guard, so no page has to remember it.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

CENTER = "center"


def centered(data: Any, column_config: Optional[Dict] = None) -> Optional[Dict]:
    """column_config with every column of `data` (a DataFrame or Styler) centered; a page's own settings are kept, its
    own alignment wins, and a hidden column (None) stays hidden."""
    frame = getattr(data, "data", data) if type(data).__name__ == "Styler" else data
    cols = list(getattr(frame, "columns", None) if getattr(frame, "columns", None) is not None else [])
    if not cols:
        return column_config
    cfg = dict(column_config or {})
    for c in cols:
        if not isinstance(c, str):
            continue
        cur = cfg.get(c, ...)
        if cur is ...:
            cfg[c] = {"alignment": CENTER}
        elif cur is None:
            continue
        elif isinstance(cur, str):
            cfg[c] = {"label": cur, "alignment": CENTER}
        elif isinstance(cur, dict) and not cur.get("alignment"):
            cfg[c] = dict(cur, alignment=CENTER)
    return cfg


# --------------------------------------------------------------------------- one table convention (Nov 24)
# Owner, Nov 24: "all data tables should include the ... column heading alignments, arrangements etc we discussed with
# the game labs ... all important data should be to the left and all tables should be game time ascending and each
# consistent with each other." Every st.dataframe passes through here, so the convention holds on every page:
#   * a slate table (a start-time column plus a game / player / pick column) is sorted by start time, earliest first
#     (times before 6 AM are after-midnight starts and sort last);
#   * the start time and the game lead, in that order;
#   * the comparison headers say Model / Market, never "Book" (the sportsbook's NAME column keeps "Book").
# Row-selection tables and data editors are left in their own order (their callers map rows by position).
import re as _re

TIME_COLS = ("Time", "Tip (ET)", "Kickoff (ET)", "Time (ET)", "Start (ET)", "Start", "Kickoff", "When", "Tip",
             "Game time (ET)", "Starts")
GAME_COLS = ("Game", "Matchup", "Fight", "Match")
ROW_COLS = ("Game", "Matchup", "Fight", "Player", "Pick", "Bet")
RENAME = {"Book says": "Market says", "Book price": "Market price", "Book no-vig": "Market no-vig",
          "Book line": "Market line", "Book implied*": "Market implied*", "Book has": "Market has",
          "Book spread": "Market spread", "Book total": "Market total", "Book ML": "Market moneyline"}
_T = _re.compile(r"(?:(\d{1,2})/(\d{1,2})\s+)?(\d{1,2}):(\d{2})\s*([AaPp][Mm])")
_WD = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def time_key(v):
    """Sort key for a start time as the site writes it ('7:00 PM', 'Sat 12:00 PM', '11/23 7:00 PM'); None if not a
    time (TBD, Final, blank)."""
    s = str(v or "").strip()
    m = _T.search(s)
    if not m:
        return None
    mo, dy, h, mi, ap = m.groups()
    h = int(h) % 12 + (12 if ap.upper() == "PM" else 0)
    mins = h * 60 + int(mi)
    day = 0
    if mo and dy:
        day = int(mo) * 40 + int(dy)
    else:
        wd = next((i for i, w in enumerate(_WD) if s.startswith(w)), None)
        if wd is not None:
            day = 1000 + wd
    if mins < 6 * 60 and not (mo or day >= 1000):
        mins += 24 * 60                                         # 12:30 AM tonight comes after 11:59 PM
    return (day, mins)


def conform(frame, column_config=None):
    """(frame, column_config) in the site's convention: Model/Market headers, time then game first, earliest start
    first. Anything unexpected returns the inputs untouched."""
    import pandas as pd
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return frame, column_config
    cfg = dict(column_config or {})
    ren = {c: RENAME[c] for c in frame.columns if isinstance(c, str) and c in RENAME and RENAME[c] not in frame.columns}
    if ren:
        frame = frame.rename(columns=ren)
        cfg = {ren.get(k, k): v for k, v in cfg.items()}
    t = next((c for c in TIME_COLS if c in frame.columns), None)
    g = next((c for c in GAME_COLS if c in frame.columns), None)
    rowc = next((c for c in ROW_COLS if c in frame.columns), None)
    if t and rowc:
        keys = [time_key(v) for v in frame[t]]
        if sum(k is not None for k in keys) >= max(2, 0.8 * len(keys)):
            order = sorted(range(len(keys)), key=lambda i: (keys[i] is None, keys[i] or (0, 0), i))
            if order != list(range(len(keys))):
                frame = frame.iloc[order]
                if isinstance(frame.index, pd.RangeIndex) or list(frame.index) == sorted(frame.index):
                    frame = frame.reset_index(drop=True)
        lead = [t] + ([g] if g and g != t else [])
        cols = list(frame.columns)
        if cols[:len(lead)] != lead:
            frame = frame[lead + [c for c in cols if c not in lead]]
    return frame, cfg


def league_first(frame, column_config=None, editable: bool = False):
    """Nov 24 (owner: "All tables should have League as the first column for consistency"). A table with a League
    column leads with it; one with only a Sport column (a props list, a sport summary) shows it as League. A Sport
    column that just repeats League is hidden. An editable table (a tick grid) is only reordered / hidden, never
    renamed, so the page reading it back still finds its columns."""
    import pandas as pd
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return frame, column_config
    cfg = dict(column_config or {})
    cols = list(frame.columns)
    if "League" not in cols and "Sport" in cols and not editable:
        frame = frame.rename(columns={"Sport": "League"})
        if "Sport" in cfg:
            cfg["League"] = cfg.pop("Sport")
    cols = list(frame.columns)
    if "League" in cols and "Sport" in cols:
        try:
            same = all(str(a).strip() == str(b).strip() for a, b in zip(frame["League"], frame["Sport"]))
        except Exception:                                       # noqa: BLE001
            same = False
        if same:
            if editable:
                cfg["Sport"] = None
            else:
                frame = frame.drop(columns=["Sport"])
    cols = list(frame.columns)
    if "League" in cols and cols[0] != "League":
        frame = frame[["League"] + [c for c in cols if c != "League"]]
    return frame, cfg


# Dec 8 (owner: "every page is a new discovery ... Aside from a result column or a tick box, the League identifier
# should be the first column, followed by league or match time, team, player, etc."): one leading order, site-wide.
RESULT_COLS = ("Result", "W/L")            # not "Graded": on a summary it is a count, not a result
TEAM_COLS = ("Team", "Teams")
PLAYER_COLS = ("Player", "Fighter")
TICK_HINTS = ("✓", "✅", "Log", "Pick it", "Tick", "Select", "Add")


def lead_cols(cols, frame=None):
    """The leading order for a table's columns: a tick box, a result, League, the time, the game, the team, the player
    -- then everything else as the page had it."""
    cols = [c for c in cols]
    s = [str(c) for c in cols]
    lead = []
    if frame is not None:                                       # a tick grid's checkbox column stays first
        try:
            for c in cols:
                if str(frame[c].dtype) == "bool" and (str(c) in TICK_HINTS or c == cols[0]):
                    lead.append(c)
                    break
        except Exception:                                       # noqa: BLE001
            pass
    for group in (RESULT_COLS, ("League", "Sport"), TIME_COLS, GAME_COLS, TEAM_COLS, PLAYER_COLS):
        c = next((cols[i] for i, x in enumerate(s) if x in group and cols[i] not in lead), None)
        if c is not None:
            lead.append(c)
    return lead + [c for c in cols if c not in lead]


def sport_all() -> bool:
    """All sports is on for THIS page: a page that spans sports with the All choice. A one-league page (a Game Lab,
    Hot Hand) shows one sport whatever the scope flag says."""
    try:
        import streamlit as _st
        import sport_scope as _SS
        here = _st.session_state.get(_SS.PAGE_KEY) or ""
        return _SS.current() in (_SS.ALL, _SS.MANY) and (here in _SS.MULTI_PAGES)
    except Exception:                                           # noqa: BLE001
        return False


TABLE_LEAGUE = "_table_league"          # set by a page that shows one league of a many-league sport (soccer, intl)


def add_league(frame, sport=None):
    """A table of games or players with no league column gets one, from the page's single sport (Dec 8). An all-sports
    page (or an unknown sport) is left alone."""
    import pandas as pd
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return frame
    s = {str(c) for c in frame.columns}
    if s & {"League", "Sport"} or not s & set(GAME_COLS + TEAM_COLS + PLAYER_COLS + ("Pick", "Bet")):
        return frame
    if sport is None:
        try:
            import streamlit as _st
            sport = _st.session_state.get(TABLE_LEAGUE) or None  # a page whose sport holds several leagues names one
        except Exception:                                       # noqa: BLE001
            sport = None
    if sport is None:
        try:
            import sports as _S
            sport = _S.active_key()
            if sport not in _S.REGISTRY:
                return frame
            if sport_all():
                return frame                                    # all sports on: the league is unknown per row
        except Exception:                                       # noqa: BLE001
            return frame
    if not sport or str(sport).upper() in ("ALL", "ALL SPORTS", "__ALL__"):
        return frame
    frame = frame.copy()
    frame.insert(0, "League", str(sport))
    return frame


def order_for(frame, order):
    """Dec 7 (owner: no league identifier on Best prices' All sports table): league_first renames a lone Sport column
    to League, but a caller's column_order still named "Sport" -- so the column was left out. The order follows the
    rename, and League leads it when the table has one."""
    cols = [str(c) for c in getattr(frame, "columns", [])]
    out = ["League" if c == "Sport" and "Sport" not in cols and "League" in cols else c for c in order]
    if "League" in cols and "League" not in out:
        out = ["League"] + out
    elif "League" in out and out[0] != "League":
        out = ["League"] + [c for c in out if c != "League"]
    return lead_cols(out, frame if all(c in cols for c in out) else None)   # Dec 8: the same leading order


TIME_LABEL = "Time (ET)"
_ISO_DAY = __import__("re").compile(r"^\d{4}-\d{2}-\d{2}$")


def tidy_times(frame, cfg, editable=False):
    """Dec 8 (QC): one name and one look for times and dates in every table -- the time column is headed
    "Time (ET)" (the header carries the zone, so " ET" leaves the cells), and a plain 2026-12-07 date reads Mon Dec 7.
    A tick grid only gets the header; its data stays as the page wrote it."""
    import pandas as pd
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return frame, cfg
    cfg = dict(cfg or {})
    tcol = next((c for c in frame.columns if str(c) in TIME_COLS and str(c) != "When"), None)
    if tcol is not None and str(tcol) != TIME_LABEL:
        cur = cfg.get(tcol)
        if cur is None and tcol not in cfg:
            import streamlit as _st
            cfg[tcol] = _st.column_config.TextColumn(TIME_LABEL)
        elif isinstance(cur, dict):
            cur = dict(cur)
            cur["label"] = TIME_LABEL
            cfg[tcol] = cur
    if editable:
        return frame, cfg
    out = frame
    _txt = lambda col: col.dtype == object or pd.api.types.is_string_dtype(col)   # noqa: E731
    if tcol is not None and _txt(out[tcol]):
        vals = out[tcol].astype(str)
        if vals.str.endswith(" ET").any():
            out = out.copy()
            out[tcol] = [v[:-3] if isinstance(v, str) and v.endswith(" ET") else v for v in out[tcol]]
    for c in out.columns:
        if str(c) in ("Date", "Day", "Slate", "Since") and _txt(out[c]):
            sv = [v for v in out[c] if isinstance(v, str)]
            if sv and sum(bool(_ISO_DAY.match(v)) for v in sv) * 2 >= len(sv):   # a Total row stays as written
                from datetime import date as _d
                out = out.copy() if out is frame else out
                out[c] = [(_d.fromisoformat(v).strftime("%a %b ") + str(_d.fromisoformat(v).day))
                          if isinstance(v, str) and _ISO_DAY.match(v) else v for v in out[c]]
    return out, cfg


def _table_call(orig, name, self, data, args, kw):
    """The styling every st.dataframe / st.data_editor gets. Dec 8: a module-level function the installed wrapper looks
    up on each call, so a redeploy's reload of this module (streamlit_app) changes it without a reboot -- before, the
    wrapper's own body was frozen at the first install and the Dec 7 column-order fix needed both sites rebooted."""
    try:
        if name == "dataframe" and not kw.get("on_select") and kw.get("selection_mode") is None:
            data, cc = conform(data, kw.get("column_config"))
            if cc is not None:
                kw["column_config"] = cc
        if name == "dataframe":
            data = add_league(data)                             # Dec 8: every games/players table names its league
        data, cc = league_first(data, kw.get("column_config"), editable=name == "data_editor")
        if cc is not None:
            kw["column_config"] = cc
        import pandas as pd
        base = getattr(data, "data", None) if not isinstance(data, pd.DataFrame) else data
        if isinstance(base, pd.DataFrame) and "Sport" in base.columns \
                and "League" not in base.columns:               # Dec 8: a tick grid or a styled table keeps its
            cfg = dict(kw.get("column_config") or {})           # Sport column (the card reads it back) but heads it
            if cfg.get("Sport", "") is not None and not isinstance(cfg.get("Sport"), dict):   # League everywhere
                import streamlit as _st
                cfg["Sport"] = cfg.get("Sport") or _st.column_config.TextColumn("League")
                kw["column_config"] = cfg
        if base is not None and base is not data:               # Dec 8 (QC 2): a styled table gets the same header
            _, cc = tidy_times(base, kw.get("column_config"), editable=True)    # names; its cells stay as styled
        else:
            data, cc = tidy_times(data, kw.get("column_config"), editable=name == "data_editor")
        if cc:
            kw["column_config"] = cc
        if kw.get("column_order"):
            kw["column_order"] = order_for(data, kw["column_order"])
        else:
            import pandas as pd
            if isinstance(data, pd.DataFrame) and not data.empty:
                order = lead_cols(list(data.columns), data)
                if order != list(data.columns):
                    if name == "dataframe":
                        data = data[order]                      # Dec 8: the one leading order, every table
                    else:
                        kw["column_order"] = [str(c) for c in order]    # a tick grid: shown in order, data untouched
        kw["column_config"] = centered(data, kw.get("column_config"))
    except Exception:                                           # noqa: BLE001 -- styling never breaks a table
        pass
    return orig(self, data, *args, **kw)


def install() -> None:
    import streamlit as st
    from streamlit.delta_generator import DeltaGenerator as DG
    if getattr(DG.dataframe, "_h2_centered", False):
        return
    for name in ("dataframe", "data_editor"):
        orig = getattr(DG, name)

        def wrap(self, data=None, *args, _orig=orig, _name=name, **kw):
            return _table_call(_orig, _name, self, data, args, kw)   # looked up per call: a redeploy's reload counts
        wrap._h2_centered = True
        wrap.__doc__ = orig.__doc__
        setattr(DG, name, wrap)
    st.dataframe = st._main.dataframe                           # the module-level calls were bound before the patch
    st.data_editor = st._main.data_editor


# --------------------------------------------------------------------------- phones (Nov 23)
# Owner, Nov 23: "The site is not scalable for a device other than a laptop ... especially on a phone." On a phone
# a 15-20 column table shows two columns and the rest scrolls sideways inside the grid. On a phone, every wide table
# (PHONE_MIN_COLS+ columns, not a row-selection table) is drawn as stacked cards -- one per row, the left-most
# (most important) columns first -- with the full table one tap away. Desktop is untouched; anything unexpected falls
# back to the normal table.
import html as _html
import math as _math

PHONE_MIN_COLS = 5
CARD_FIELDS = 10
CARD_ROWS = 40
LAYOUT_KEY = "h2_layout"                 # "Auto" / "Phone" / "Full"
_TIME = ("Time", "Tip (ET)", "Kickoff (ET)", "Kickoff", "Start", "When")
_TITLE = ("Game", "Pick", "Player", "Matchup", "Bet", "Team", "Market", "Name")
CARD_CSS = """<style>
.h2c{background:#1a1f2b;border:1px solid #2d3344;border-radius:10px;padding:8px 11px;margin:0 0 7px}
.h2c-t{font-weight:600;font-size:.92rem;line-height:1.25;margin-bottom:5px;color:#e6e6e6}
.h2c-t span{color:#9aa4b2;font-weight:500;margin-right:6px}
.h2c-g{display:grid;grid-template-columns:minmax(84px,40%) 1fr;gap:2px 10px;font-size:.82rem;line-height:1.3}
.h2c-k{color:#9aa4b2}.h2c-v{color:#e6e6e6;overflow-wrap:anywhere}
</style>"""


def is_phone(ua: str) -> bool:
    ua = ua or ""
    return "iPhone" in ua or "iPod" in ua or ("Android" in ua and "Mobile" in ua) or "Windows Phone" in ua


def phone_mode() -> bool:
    """The layout choice ('Phone' / 'Full'), else the device: a phone's browser says so in its user agent."""
    import streamlit as st
    try:
        choice = st.session_state.get(LAYOUT_KEY, "Auto")
        if choice == "Phone":
            return True
        if choice == "Full":
            return False
        return is_phone(st.context.headers.get("User-Agent", ""))
    except Exception:                                           # noqa: BLE001
        return False


def _fmt(v, cfg) -> str:
    if v is None or (isinstance(v, float) and _math.isnan(v)):
        return ""
    if isinstance(v, bool):
        return ""
    fmt = ((cfg or {}).get("type_config") or {}).get("format") if isinstance(cfg, dict) else None
    if isinstance(v, (int, float)):
        if fmt == "percent":
            return f"{v:.0%}"
        if isinstance(v, float):
            return f"{v:.2f}".rstrip("0").rstrip(".")
    s = str(v).strip()
    return "" if s in ("—", "-", "nan", "None") else s


def cards_html(frame, column_config: Optional[Dict] = None, limit: int = CARD_ROWS) -> str:
    cfg = column_config or {}
    cols = [c for c in frame.columns if isinstance(c, str) and cfg.get(c, ...) is not None]
    t_col = next((c for c in _TIME if c in cols), None)
    m_col = next((c for c in _TITLE if c in cols), None) or next((c for c in cols if c != t_col), None)
    rest = [c for c in cols if c not in (t_col, m_col)]
    out = []
    for _, row in frame.head(limit).iterrows():
        title = _html.escape(_fmt(row.get(m_col), cfg.get(m_col)) if m_col else "")
        when = _html.escape(_fmt(row.get(t_col), cfg.get(t_col))) if t_col else ""
        fields = []
        for c in rest:
            v = _fmt(row.get(c), cfg.get(c))
            if v:
                label = cfg.get(c, {}).get("label") if isinstance(cfg.get(c), dict) else None
                fields.append(f'<div class="h2c-k">{_html.escape(str(label or c))}</div>'
                              f'<div class="h2c-v">{_html.escape(v)}</div>')
            if len(fields) >= CARD_FIELDS:
                break
        out.append(f'<div class="h2c"><div class="h2c-t">{f"<span>{when}</span>" if when else ""}{title}</div>'
                   f'<div class="h2c-g">{"".join(fields)}</div></div>')
    return CARD_CSS + "".join(out)


def _as_frame(data):
    import pandas as pd
    if type(data).__name__ == "Styler":
        return data.data
    if isinstance(data, pd.DataFrame):
        return data
    return None


def _phone_call(orig, self, data, args, kw):
    """On a phone, a wide table drawn as cards with the full table one tap away; otherwise the normal table."""
    try:
        frame = _as_frame(data)
        if (frame is not None and len(frame.columns) >= PHONE_MIN_COLS and not kw.get("on_select")
                and kw.get("selection_mode") is None and len(frame) and phone_mode()):
            frame, cc = conform(frame, kw.get("column_config"))           # Nov 24: same order as the table
            frame, cc = league_first(frame, cc)
            cfg = centered(frame, cc) or {}
            self.markdown(cards_html(frame, cfg), unsafe_allow_html=True)
            more = len(frame) - CARD_ROWS
            exp = self.expander(f"Full table ({len(frame)} rows, scroll sideways)" if more <= 0 else
                                f"+{more} more — open the full table ({len(frame)} rows)")
            orig(exp, data, *args, **kw)
            return None
    except Exception:                                           # noqa: BLE001 -- a phone never gets a broken page
        pass
    return orig(self, data, *args, **kw)


def install_phone() -> None:
    """On a phone, wide st.dataframe tables become cards (the data editors keep their table: they're for ticking)."""
    from streamlit.delta_generator import DeltaGenerator as DG
    import streamlit as st
    if getattr(DG.dataframe, "_h2_phone", False):
        return
    orig = DG.dataframe

    def wrap(self, data=None, *args, **kw):
        return _phone_call(orig, self, data, args, kw)          # Dec 8: looked up per call, like _table_call
    wrap._h2_phone = True
    wrap._h2_centered = getattr(orig, "_h2_centered", False)
    setattr(DG, "dataframe", wrap)
    st.dataframe = st._main.dataframe


# --------------------------------------------------------------------------- dollar signs (Nov 29)
# Site audit, Nov 29: Streamlit reads two "$" in one markdown string as a math formula -- the Bet Log's "With the model"
# line and the pace captions rendered in a code font with their **bold** asterisks showing. components.money_md fixed
# it one call at a time (13 places); this escapes every markdown, caption and alert string that has two or more
# unescaped "$", site-wide. The platform has no intentional math formulas.
_DOLLAR = __import__("re").compile(r"(?<!\\)\$")


def escape_dollars(text):
    if not isinstance(text, str) or len(_DOLLAR.findall(text)) < 2:
        return text
    return _DOLLAR.sub(r"\\$", text)


def install_dollars() -> None:
    from streamlit.delta_generator import DeltaGenerator as DG
    import streamlit as st
    if getattr(DG.markdown, "_h2_dollars", False):
        for name in ("markdown", "caption", "info", "success", "warning", "error"):
            setattr(st, name, getattr(st._main, name))        # a site patched by the first version: rebind only
        return
    for name in ("markdown", "caption", "info", "success", "warning", "error"):
        orig = getattr(DG, name)

        def wrap(self, body=None, *args, _orig=orig, **kw):
            return _orig(self, escape_dollars(body), *args, **kw)
        wrap._h2_dollars = True
        setattr(DG, name, wrap)
    for name in ("markdown", "caption", "info", "success", "warning", "error"):
        setattr(st, name, getattr(st._main, name))            # module-level calls were bound before the patch
