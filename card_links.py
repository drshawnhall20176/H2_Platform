"""
card_links.py — tables whose rows open the player card or the game card (Nov 25).

Owner: "what other redundancy can be resolved by direct linking such as players and player card ... let's do them
all." Any table of picks or games becomes a way into the one card for that player or game: tap a row, the card opens
(the same pop-ups Today and the Games pages use). The selection opens the card once, not on every rerun.
"""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional, Sequence


def table(data, key: str, items: Sequence, open_fn: Callable, caption: Optional[str] = None, **kwargs) -> None:
    """st.dataframe(data) whose row `i` opens `open_fn(items[i])`. `data` may be a DataFrame or a Styler.

    Nov 28 (owner: Pick'em "especially when clicking a row to open the game card"): the table is drawn in a fragment,
    so ticking a row reruns only the table and opens the card -- not the whole page (Pick'em reloaded every sport's
    lines first: 2.7 s before the card appeared). Falls back to a plain call where fragments aren't available."""
    import streamlit as st
    frag = getattr(st, "fragment", None)
    if frag is None:
        _table(data, key, items, open_fn, caption, **kwargs)
        return
    try:
        frag(_table)(data, key, items, open_fn, caption, **kwargs)
    except Exception as e:                                      # noqa: BLE001
        if type(e).__name__ in ("StreamlitAPIException",):      # e.g. a page that already draws it in a fragment
            _table(data, key, items, open_fn, caption, **kwargs)
        else:
            raise


def resolve_tap(ev, was: Sequence):
    """The item a table tap points at, from the rows that were on screen when it was made (None: no tap)."""
    try:
        rows = list(ev.selection.rows) if ev is not None else []
    except AttributeError:
        rows = list(((ev or {}).get("selection") or {}).get("rows") or [])
    return was[rows[0]] if rows and 0 <= rows[0] < len(was) else None


def _table(data, key: str, items: Sequence, open_fn: Callable, caption: Optional[str] = None, **kwargs) -> None:
    import streamlit as st
    flag, shown = f"{key}__open", f"{key}__shown"

    def _picked():
        # Nov 29 (owner, during games: a tap on Rudy Gobert opened Landry Shamet, then Wendell Carter Jr): the tap is
        # resolved against the rows that were ON SCREEN when it was made (kept below at every render), not against this
        # run's list -- which can differ once games start and drop off, or after the page reloads
        it = resolve_tap(st.session_state.get(key), st.session_state.get(shown) or [])
        if it is not None:
            st.session_state[flag] = it
    st.dataframe(data, key=key, on_select=_picked, selection_mode="single-row", **kwargs)
    st.session_state[shown] = list(items)                       # what this table shows right now, row for row
    st.caption(caption or "Tick the box at the left of a row to open its card.")
    it = st.session_state.pop(flag, None)
    if it is not None:
        st.session_state.pop("_pc_from_row", None)              # Nov 29: only the opener that sets it shows it
        try:
            open_fn(it)
        except Exception:                                       # noqa: BLE001 -- a card that can't open never breaks the page
            st.toast("That card couldn't open just now.")


def open_player(sport: str):
    """An opener for a pick row (board play or saved row): his player card with every prop he has tonight."""
    def _open(row):
        import today_visual as TV
        TV._player_dialog(row, sport, TV.all_props(sport))
    return _open


def open_player_named(sport: str):
    """An opener for a row that only names the player (a long shot, an alt rung): his board row -- the same market if
    he has one -- so the card opens on that prop; a minimal row otherwise."""
    def _open(row):
        import today_visual as TV
        name = row.get("Player") or row.get("player")
        mk = row.get("Market") or row.get("market")
        mine = [r for r in TV.all_props(sport) if TV._norm(TV.player_of(r)) == TV._norm(name)]
        pick = next((r for r in mine if (r.get("market") or r.get("Market")) == mk), None) or (mine[0] if mine else None)
        if pick is None:
            pick = {"player": name, "market": mk, "game": row.get("Game") or row.get("game"),
                    "values": row.get("values") or [], "projection": row.get("Projection") or row.get("projection")}
        TV._player_dialog(pick, sport, TV.all_props(sport))
    return _open


def open_game(sport_of: Callable = None):
    """An opener for a game row: its game card, found among today's game boards by its label."""
    def _open(row):
        import game_card as GC
        import today_visual as TV
        w = game_row(row, sport_of(row) if sport_of else row.get("sport"))
        if w is None:
            import streamlit as st
            st.toast("This game has no model read yet, so there's no game card.")
            return
        TV._game_dialog(w, TV.players_in_game(TV.all_props(w.get("sport") or ""), w))
    return _open


def game_row(row, sport: Optional[str]):
    """The saved board row for a game (`row["game"]` / `row["Game"]`, "Away @ Home") on its date, if any."""
    import game_card as GC
    import todays_best as TB
    label = row.get("game") or row.get("Game") or ""
    day = row.get("date") or row.get("slate_date")
    if not day:
        from datetime import datetime
        import pytz
        day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    try:
        winners = TB.winner_rows(str(day)[:10], leagues=[sport] if sport else None)
    except Exception:                                           # noqa: BLE001
        winners = []
    hit = GC.for_game(winners, label)
    if hit is not None:
        return hit
    import today_visual as TV
    for w in winners:                                           # "NYJ @ MIA", "Jets @ Dolphins" ...
        full = w.get("_full") or {}
        if full.get("home") and full.get("away") and TV.same_game(label, full["home"], full["away"]):
            return w
    return None


def game_buttons(sport: str, day: str, title: str = "🃏 Game cards") -> None:
    """Every game on the date with a model read, as buttons that open its game card (the schedule page, Nov 25)."""
    import streamlit as st
    import today_visual as TV
    import todays_best as TB
    try:
        ws = [w for w in TB.winner_rows(day, leagues=[sport]) if w.get("game")]
        ws.sort(key=lambda w: str((w.get("_rec") or {}).get("kickoff") or w.get("time") or ""))   # Dec 2: in start order
    except Exception:                                           # noqa: BLE001
        ws = []
    if not ws:
        return
    st.markdown(f"**{title}**")

    @st.fragment
    def _grid():
        for start in range(0, len(ws), 3):
            cols = st.columns(3)
            for j, w in enumerate(ws[start:start + 3]):
                if cols[j].button(f"{w['game']} · {w.get('time') or ''}", key=f"cl_gb_{sport}_{day}_{start + j}",
                                  width="stretch"):
                    TV._game_dialog(w, TV.players_in_game(TV.all_props(sport), w))
    _grid()
    st.caption("Tap a game for its card: the model vs the market, who's out, the players and their props.")


def mentioned(text: str, rows, games) -> tuple:
    """(players named in the text who have a line tonight, games of the write-up), in the order they appear."""
    import today_visual as TV
    low = " " + TV._norm(text) + " "
    seen, names = set(), []
    for r in rows or []:
        n = TV.player_of(r)
        k = TV._norm(n)
        if not n or k in seen:
            continue
        for form in (f" {k} ", f" {k}s "):                     # "Brunson's" normalizes to "brunsons"
            if form in low:
                seen.add(k)
                names.append((low.index(form), n))
                break
    return [n for _, n in sorted(names)], [g for g in games or [] if g]


def mentions(sport: str, day: str, text: str, games) -> None:
    """Buttons for every player and game the daily write-up names: each opens its card."""
    import streamlit as st
    import today_visual as TV
    rows = TV.all_props(sport, day)
    names, gl = mentioned(text, rows, games)
    if not names and not gl:
        return
    st.markdown("**Open the cards for what's named above**")

    @st.fragment
    def _chips():
        if names:
            cols = st.columns(4)
            for i, n in enumerate(names[:24]):
                if cols[i % 4].button(f"👤 {n}", key=f"cl_wu_p_{i}", width="stretch"):
                    open_player_named(sport)({"player": n})
        if gl:
            cols = st.columns(3)
            for i, g in enumerate(gl[:15]):
                if cols[i % 3].button(f"🏟️ {g}", key=f"cl_wu_g_{i}", width="stretch"):
                    open_game(lambda r: sport)({"game": g, "date": day})
    _chips()


def card_picker(items: Sequence, key: str, open_fn: Callable, fmt: Callable, label: str = "Open a card",
                placeholder: str = "Choose one") -> None:
    """Dec 1 (owner: "this should be a standard function in the tables across the site"): for a table whose rows are
    already used for something else (Log ticks), a chooser under it that opens the chosen row's card ONCE and clears
    itself -- it never reopens on a later click (the Owner's card bug, Dec 1)."""
    import streamlit as st
    if not items:
        return
    now_key = f"_{key}_now"

    def _chosen():
        st.session_state[now_key] = st.session_state.get(key)
        st.session_state[key] = None

    st.selectbox(label, range(len(items)), index=None, format_func=lambda k: fmt(items[k]), key=key,
                 placeholder=placeholder, on_change=_chosen)
    i = st.session_state.pop(now_key, None)
    if i is not None and 0 <= i < len(items):
        try:
            open_fn(items[i])
        except Exception:                                       # noqa: BLE001 -- a card that can't open never breaks the page
            st.toast("That card couldn't open just now.")


def open_any(row) -> None:
    """Opens the card a picker entry names: {"_card": "game", "game", "sport"} -> its game card; otherwise the player's."""
    if row.get("_card") == "game":
        open_game()(row)
    else:
        open_player_named(row.get("sport"))(row)


def card_entries(rows: Iterable[Dict]) -> List[Dict]:
    """Picker entries for rows naming a player and a game: each player once, then each game once (sorted by time)."""
    out, seen_p, seen_g = [], set(), set()
    rows = list(rows or [])
    for r in rows:
        name = r.get("player") or r.get("Player")
        if name and (r.get("sport"), name) not in seen_p:
            seen_p.add((r.get("sport"), name))
            out.append(dict(r, _card="player", _label=f"👤 {name} · {r.get('sport') or ''}"))
    for r in sorted(rows, key=lambda x: str(x.get("time") or "")):
        g = r.get("game") or r.get("Game")
        if g and (r.get("sport"), g) not in seen_g:
            seen_g.add((r.get("sport"), g))
            out.append({"_card": "game", "game": g, "sport": r.get("sport"), "time": r.get("time"),
                        "_label": f"🃏 {g} · {r.get('time') or ''} · {r.get('sport') or ''}"})
    return out


def list_picker(rows: Iterable[Dict], key: str, label: str = "Open a card", open_fn: Optional[Callable] = None) -> None:
    """Dec 11 (owner: "I cannot click the CTO pick and open the player card"): a pick list written as text lines
    (not a table) gets a chooser under it -- each named player, then each game, opens its card. Rows need "sport"."""
    entries = [e for e in card_entries(r for r in rows or [] if r) if e.get("sport")]
    card_picker(entries, key, open_fn or open_any, lambda e: e["_label"], label=label)


CARD_COLS = ("Player", "player", "Fighter", "Game", "game")


def _sport_for(row, sport):
    """The row's own sport, else the page's, else the sport picked in the sidebar."""
    sp = row.get("Sport") or row.get("sport") or sport
    if not sp:
        try:
            import streamlit as st
            sp = st.session_state.get("sport")
        except Exception:                                       # noqa: BLE001
            sp = None
    return sp


PLAYER_CARD_SPORTS = ("NBA", "NFL", "NCAAF", "NHL", "NCAAMB")     # sports whose props the model reads (player cards)


def _game_card_sports():
    try:
        import intl_hoops as H
        import todays_best as TB
        return set(TB.WINNER_LEAGUES) | set(H.LEAGUES) | {"SOCCER"}
    except Exception:                                           # noqa: BLE001
        return {"NCAAMB", "NBA", "NHL", "NCAAF", "TENNIS", "NFL", "SOCCER"}


def _name(row):
    n = row.get("Player") or row.get("player") or row.get("Fighter")
    return n if n and str(n).strip() not in ("", "—", "nan", "None") else None


def linkable(row, sport) -> bool:
    """A card exists for this row: a player card for a props sport, or a game card for a game-board sport."""
    sp = str(_sport_for(row, sport) or "").upper()
    if _name(row) and sp in PLAYER_CARD_SPORTS:
        return True
    return bool(row.get("Game") or row.get("game")) and sp in _game_card_sports()


def _open_row(row, sport):
    import streamlit as st
    sp = _sport_for(row, sport)
    if not sp:
        st.toast("Pick a sport to open cards from this table.")
        return
    name = _name(row)
    if name and str(sp).upper() in PLAYER_CARD_SPORTS:
        open_player_named(sp)(dict(row, Player=name))
    else:
        open_game(lambda r: sp)(row)


def _records(data):
    """(DataFrame, rows as small card dicts) -- rows only when the table names a player, fighter or game."""
    df = getattr(data, "data", data)                            # a Styler keeps its DataFrame in .data
    cols = [c for c in getattr(df, "columns", []) if c in _CARD_FIELDS]
    if not ({"Player", "player", "Game", "game", "Fighter"} & set(cols)):
        return df, []
    try:
        recs = df[cols].to_dict("records")                      # only the columns a card needs, never the whole table
    except Exception:                                           # noqa: BLE001
        return df, []
    return df, [{k: v for k, v in r.items() if v is not None and str(v) != "nan"} for r in recs]


def auto_table(data, key: Optional[str] = None, sport: Optional[str] = None,
               caption: Optional[str] = "Tick the box at the left of a row to open its card.", **kwargs):
    """Dec 1 (owner: "this should be a standard function in the tables across the site"): st.dataframe for any table
    whose rows are players or games -- a tap opens that row's player card (a "Player" column) or game card (a "Game"
    column and no player). Any other table is drawn exactly as st.dataframe draws it. `sport`: the page's sport; a
    "Sport" column on the row wins, then the sidebar's sport. Dec 2: every table on the site goes through here
    (test_card_links_coverage keeps it that way)."""
    import streamlit as st
    df, items = _records(data)
    if items and not any(linkable(r, sport) for r in items[:50]):
        items = []                                              # no card for this sport (MLB, UFC ...): a plain table
    if not items or kwargs.get("on_select") is not None:
        return st.dataframe(data, **({"key": key} if key else {}), **kwargs)
    if key is None:
        # named from where it's drawn and what it shows -- NOT from its contents (a stale copy per refresh, Dec 1)
        import hashlib
        import sys
        f = sys._getframe(1)
        first = str(next(iter(items[0].values()), ""))[:40]
        sig = repr((f.f_code.co_filename.rsplit("/", 1)[-1], f.f_lineno, sorted(map(str, df.columns)), first))
        key = _unique("at_" + hashlib.md5(sig.encode()).hexdigest()[:12])
    try:
        _light_table(data, key, items, lambda row: _open_row(row, sport), caption, **kwargs)
    except Exception as exc:                                    # noqa: BLE001 -- inside a form (no callbacks allowed)
        if "form" not in str(exc).lower():
            raise
        return st.dataframe(data, **kwargs)
    return None


def _unique(key: str) -> str:
    """The same table drawn twice in one run (a loop) gets key, key_2, key_3 ..."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        ctx = get_script_run_ctx()
        used = getattr(getattr(ctx, "shared", ctx), "widget_user_keys_this_run")
    except Exception:                                           # noqa: BLE001
        return key
    k, n = key, 1
    while k in used:
        n += 1
        k = f"{key}_{n}"
    return k


def picker_for(data, key: str, sport: Optional[str] = None, label: str = "Open a card") -> None:
    """Dec 2: under a table whose rows are used for ticks or edits (so a tap can't be the card link), a chooser that
    opens a listed player's or game's card -- each player once, then each game once."""
    df, items = _records(data)
    if not items:
        return
    for r in items:
        r.setdefault("sport", _sport_for(r, sport))
    items = [r for r in items if linkable(r, sport)]
    if not items:
        return
    entries = card_entries([dict(r, player=r.get("Player") or r.get("player") or r.get("Fighter"),
                                 game=r.get("Game") or r.get("game")) for r in items])
    try:
        card_picker(entries, key, open_any, lambda e: e.get("_label") or "", label=label)
    except Exception as exc:                                    # noqa: BLE001 -- inside a form: no chooser there
        if "form" not in str(exc).lower():
            raise


_CARD_FIELDS = ("Player", "player", "Fighter", "Market", "market", "Game", "game", "Sport", "sport", "Team", "Opp",
                "Line", "Side", "time", "Time", "date", "slate_date")
_SHOWN_KEY = "_at_shown"
_SHOWN_MAX = 30


def _light_table(data, key: str, items: Sequence, open_fn: Callable, caption: Optional[str] = None, **kwargs) -> None:
    """card_links.table for auto_table: no fragment (a tap redraws the page -- a fragment kept every table's data per
    visitor), and the rows on screen are kept for at most _SHOWN_MAX tables per visitor, small dicts only."""
    import streamlit as st
    flag = f"{key}__open"
    shown = st.session_state.setdefault(_SHOWN_KEY, {})

    def _picked():
        it = resolve_tap(st.session_state.get(key), shown.get(key) or [])
        if it is not None:
            st.session_state[flag] = it
    st.dataframe(data, key=key, on_select=_picked, selection_mode="single-row", **kwargs)
    shown.pop(key, None)
    shown[key] = list(items)
    while len(shown) > _SHOWN_MAX:
        shown.pop(next(iter(shown)))
    if caption:
        st.caption(caption)
    it = st.session_state.pop(flag, None)
    if it is not None:
        st.session_state.pop("_pc_from_row", None)
        try:
            open_fn(it)
        except Exception:                                       # noqa: BLE001 -- a card that can't open never breaks the page
            st.toast("That card couldn't open just now.")
