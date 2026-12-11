"""
today_visual.py — the clickable Today page (Nov 25, commercial preview only).

Owner, Nov 24: "One thing that I like on the H2 site is the today page ... we are missing some good functionality like
the ability to click a card and have it jump to a game or prop." The customer Today page (views/57_Today.py) gets a
Cards view, in H2's own look (h2_brand.py):

  * one bordered row per sport playing today: its strongest picks as cards (player picks from pick types with a
    winning 30-day record; game lines for the game-line sports, each saying 🃏 Bet / 🧪 Tracking / Info only), each
    with an "Open" button -> the player card (player_card.py) or the game card (game_card.py) in a pop-up;
  * under it, a strip of that sport's games, by start time, each opening its game card.

It is shown only in the commercial layout (a commercial deployment, or the owner previewing it); the tables stay one
click away (the page's Cards | Table switch). It reads only what the boards already saved.
"""
from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional, Sequence

import h2_brand as HB

STRIP_MAX = 8
CARDS_PER_SPORT = 4


# --------------------------------------------------------------------------- data (no Streamlit)
def _norm(s) -> str:
    return re.sub(r"[^a-z0-9 ]", "", str(s or "").lower()).strip()


def _nick(team) -> str:
    w = _norm(team).split()
    return w[-1] if w else ""


def _full_names(game) -> str:
    """Nov 25: the NFL boards label games by abbreviation ("NYJ @ MIA"); the game boards by name. Abbreviations become
    names so a game card finds its players."""
    txt = str(game or "")
    if " @ " not in txt:
        return txt
    try:
        import position_lines as PL
        a, h = txt.split(" @ ", 1)
        return f"{PL.NFL_TEAMS.get(a.strip(), a.strip())} @ {PL.NFL_TEAMS.get(h.strip(), h.strip())}"
    except Exception:                                           # noqa: BLE001
        return txt


def same_game(prop_game, home, away) -> bool:
    """A prop row's game string against a board game's teams: exact, or both teams' last names in it."""
    g = _norm(_full_names(prop_game))
    if not g:
        return False
    if g == _norm(f"{away} @ {home}"):
        return True
    h, a = _nick(home), _nick(away)
    return bool(h and a) and h in g.split() and a in g.split()


def props_in_game(rows: Sequence[Dict], w: Dict) -> List[Dict]:
    rec = w.get("_rec") or {}
    home, away = rec.get("home"), rec.get("away")
    sp = w.get("sport")
    return [r for r in rows or [] if r.get("kind") == "Prop" and r.get("sport") == sp
            and same_game(r.get("game"), home, away)]


def kickoff_key(w: Dict) -> str:
    return str((w.get("_rec") or {}).get("kickoff") or (w.get("_full") or {}).get("kickoff") or "9999")


def games_for(winners: Sequence[Dict], sport: str) -> List[Dict]:
    """A sport's games, earliest first; games already started go last."""
    import game_lines_table as GLT
    ws = [w for w in winners or [] if w.get("sport") == sport]

    def started(w):
        try:
            return GLT.started(w)
        except Exception:                                       # noqa: BLE001
            return False
    return sorted(ws, key=lambda w: (started(w), kickoff_key(w)))


def prop_row_for(rows: Sequence[Dict], card: Dict) -> Optional[Dict]:
    return next((r for r in rows or [] if r.get("kind") == "Prop" and r.get("sport") == card.get("sport")
                 and r.get("pick") == card.get("pick")), None)


def sport_cards(sport: str, rows: Sequence[Dict], winners: Sequence[Dict], day: str,
                records_for: Optional[Callable] = None, line_rows: Optional[Callable] = None) -> List[Dict]:
    """Up to four cards for one sport: game-line sports show their game lines (Bet? first); the others their player
    picks from winning pick types, topped up with playable game lines."""
    import college_lines as CLT
    import customer_today as CT
    if sport in CLT.LINE_SPORTS_TODAY:
        lr = (line_rows or (lambda s: CLT.today_rows(s, day, winners)))(sport)
        now = None
        try:                                                    # Nov 30: today's cards skip games under way
            from datetime import datetime, timezone
            if day == _today_et():
                now = datetime.now(timezone.utc)
        except Exception:                                       # noqa: BLE001
            now = None
        return [dict(c, kind="Line") for c in CLT.today_cards(lr, n=CARDS_PER_SPORT, now=now)]
    out = []
    if sport in CT.PROPS_SPORTS:
        for c in CT.top_cards([r for r in rows or [] if r.get("sport") == sport], records_for=records_for,
                              n=CARDS_PER_SPORT):
            out.append(dict(c, kind="Prop"))
    if len(out) < CARDS_PER_SPORT:
        for ln in CT.line_picks([w for w in winners or [] if w.get("sport") == sport]):
            out.append({"sport": sport, "pick": ln["Pick"], "chance": ln.get("Chance"), "price": ln.get("Best price"),
                        "game": ln.get("Game") or "", "time": ln.get("Time") or "", "record": ln.get("Record (30 days)"),
                        "basis": ln.get("Basis"), "kind": "Line", "lock": False, "money": False})
            if len(out) >= CARDS_PER_SPORT:
                break
    return out


# --------------------------------------------------------------------------- drawing
import streamlit as _st


# The two pop-ups, at module level so a click inside one (a player picker in the game card) reruns just the pop-up.
FAV_KEY = "h2_favs"


def favorites() -> List[str]:
    """Nov 25: the viewer's ⭐ players. Kept for the session and in the page's web address (?fav=...), so a bookmark
    of the page brings them back; nothing is saved on the server."""
    if FAV_KEY not in _st.session_state:
        try:
            raw = _st.query_params.get("fav") or ""
        except Exception:                                       # noqa: BLE001
            raw = ""
        _st.session_state[FAV_KEY] = [x for x in str(raw).split("|") if x]
    return list(_st.session_state[FAV_KEY])


def set_favorite(name: str, on: bool) -> List[str]:
    favs = [f for f in favorites() if f != name] + ([name] if on else [])
    _st.session_state[FAV_KEY] = favs
    try:
        if favs:
            _st.query_params["fav"] = "|".join(favs)
        elif "fav" in _st.query_params:
            del _st.query_params["fav"]
    except Exception:                                           # noqa: BLE001
        pass
    return favs


def player_of(row: Dict) -> str:
    return str(row.get("player") or row.get("Player") or "")


@_st.dialog("Player card", width="large")
def _player_dialog(row: Dict, sport: str, siblings: Optional[List[Dict]] = None):
    import live_profile as _LP                                  # Nov 30: owner + ?profile=1 shows where the card's
    with _LP.section("player card"):                            # time went
        _player_dialog_body(row, sport, siblings)


def _player_dialog_body(row: Dict, sport: str, siblings: Optional[List[Dict]] = None):
    name = player_of(row)
    if name:
        on = _st.toggle("⭐ Favorite", value=name in favorites(), key=f"fav_{_norm(name).replace(' ', '_')}",
                        help="Your favorites show first on Today. Bookmark the page to keep them.")
        if on != (name in favorites()):
            set_favorite(name, on)
    player_view(row, sport, siblings if siblings is not None else all_props(sport), key="pd")


def market_label(r: Dict) -> str:
    """'Points · Over 24.5' -- one chip per prop the player has tonight."""
    ln = r.get("line") if r.get("line") is not None else r.get("Line")
    side = r.get("side") or r.get("Side") or ""
    mk = r.get("market") or r.get("Market") or "?"
    try:
        return f"{mk} · {side} {float(ln):g}".strip()
    except (TypeError, ValueError):
        return str(mk)


SPLITS = {"L5": 5, "L10": 10, "L20": 20}

# Dec 6 (owner: members strongly asked for TDs, double-doubles and triple-doubles on the player cards): his scoring
# milestones over his recent games, from the game-by-game values his props already carry. Information, not a pick.
BASKETBALL = ("NBA", "WNBA", "NCAAMB", "NCAAWB", "INTL")
MILESTONE_N = 10


def _vals(rows: Sequence[Dict], market: str) -> Optional[List[float]]:
    for r in rows:
        if (r.get("market") or r.get("Market")) == market:
            v = [x for x in (r.get("values") or r.get("_values") or []) if x is not None]
            if v:
                return [float(x) for x in v]
    return None


def milestones(rows: Sequence[Dict], sport: str, n: int = MILESTONE_N) -> List[str]:
    """['Double-double in 6 of his last 10', ...] from the per-game values of his props tonight (each read keeps his
    recent games, newest first, in the same order across markets). [] when the values aren't there."""
    out: List[str] = []
    if sport in BASKETBALL:
        pts, reb, ast = _vals(rows, "Points"), _vals(rows, "Rebounds"), _vals(rows, "Assists")
        if pts and reb and ast:
            stl, blk = _vals(rows, "Steals"), _vals(rows, "Blocks")
            cols = [pts, reb, ast] + [c for c in (stl, blk) if c and len(c) >= min(len(pts), len(reb), len(ast))]
            k = min(n, *(len(c) for c in cols))
            if k:
                tens = [sum(1 for c in cols if c[i] >= 10) for i in range(k)]
                out.append(f"Double-double in {sum(t >= 2 for t in tens)} of his last {k}")
                out.append(f"triple-double in {sum(t >= 3 for t in tens)}")
    elif sport in ("NFL", "NCAAF"):
        td = _vals(rows, "Anytime TD")
        if td:
            k = min(n, len(td))
            out.append(f"A touchdown in {sum(v >= 1 for v in td[:k])} of his last {k}")
            if any(v >= 2 for v in td[:k]):
                out.append(f"2+ in {sum(v >= 2 for v in td[:k])}")
    elif sport == "NHL":
        g = _vals(rows, "Goals")
        if g:
            k = min(n, len(g))
            out.append(f"A goal in {sum(v >= 1 for v in g[:k])} of his last {k}")
    return out


def milestone_line(rows: Sequence[Dict], sport: str) -> Optional[str]:
    m = milestones(rows, sport)
    if not m:
        return None
    return "🏅 **Scoring milestones** — " + " · ".join(m) + " · *his history, not a pick*"


def player_view(row: Dict, sport: str, siblings: Optional[Sequence[Dict]] = None, key: str = "pv") -> None:
    """Nov 25 (members, through the owner: PropSeason's player card "is driven by a lot of clickable filters"): the
    player card with a chip per prop he has tonight and an L5 / L10 / L20 split over his game-by-game bars."""
    import game_previews as GP
    import player_card as PC
    name = player_of(row)
    mine = [r for r in siblings or [] if _norm(player_of(r)) == _norm(name)] or [row]
    by = {}
    for r in mine:
        by.setdefault(market_label(r), r)
    here = market_label(row) if market_label(row) in by else next(iter(by))
    _pk = f"{key}_mk_{_norm(name).replace(' ', '_')}"
    try:                                                        # Nov 29 (owner): a long-shot chip switches the props
        _ctx = _st.session_state.setdefault("_pc_props_ctx", {})
        _labels = {}
        for lbl, r_ in by.items():
            _labels.setdefault(r_.get("market") or r_.get("Market"), lbl)
        _ctx[_norm(name)] = {"key": _pk if len(by) > 1 else None, "labels": _labels}
    except Exception:                                           # noqa: BLE001
        pass
    if len(by) > 1:
        pick = _st.pills("His props tonight", list(by), default=here, key=_pk,
                         help="Tap a prop to switch the card to it.") or here
        row = by.get(pick, row)
    try:                                                        # Dec 6: TDs / double-doubles / anytime goals
        _ml = milestone_line(mine, sport)
        if _ml:
            _st.markdown(_ml)
    except Exception:                                           # noqa: BLE001
        pass
    c = PC.from_row(row)
    n_vals = len([v for v in c.get("_values") or [] if v is not None])
    opts = [k for k, n in SPLITS.items() if n <= 10 or n_vals > 10]          # L20 only when he has more than 10
    split = _st.pills("Games shown", opts, default="L10" if "L10" in opts else opts[-1],
                      key=f"{key}_split_{_norm(name).replace(' ', '_')}",
                      help="How many of his recent games the bars show (and the minutes under them).") or "L10"
    PC.render(c, sport, bet=GP.prop_bet(sport, str(c.get("Use") or ""), c), window=SPLITS.get(split, 10))
    try:                                                        # Nov 29: his lines on your pick'em app + Add to entry
        import pickem_slip as PS
        PS.render_card_lines(name, sport, key=f"{key}_{_norm(name).replace(' ', '_')}")
    except Exception:                                           # noqa: BLE001
        pass


def all_props(sport: str, day: Optional[str] = None) -> List[Dict]:
    """Every prop the model read for the sport today (todays_best.KEY_READS; the playable picks before the first save),
    cached 10 minutes -- the game card's players and the player card's prop chips."""
    try:
        return list(_all_props_cached(sport, day or _today_et()))
    except Exception:                                           # noqa: BLE001
        return []


@_st.dialog("Game card", width="large")
def _game_dialog(w: Dict, props: List[Dict]):
    import live_profile as _LP                                  # Nov 30: owner + ?profile=1 (see _player_dialog)
    with _LP.section("game card"):
        _game_dialog_body(w, props)


def _scroll_dialog_top(tag: str) -> None:
    """Dec 3 (owner: "when a player is selected, the player card opens at the bottom of the card instead of at the
    top"): a player tapped in the game card's Players & props list (at its foot) swaps the dialog to his card, but the
    dialog keeps its scroll, so the card opened at its bottom. This scrolls the open dialog back to its top once per
    player shown (`tag` changes -> the snippet runs again). Never raises."""
    try:
        import json
        import streamlit.components.v1 as _cv1
        _cv1.html("<script>/*" + json.dumps(str(tag)).replace("*/", "").replace("<", "") + "*/"
                  "(function(){try{var d=window.parent.document;var g=d.querySelector('[role=dialog]');"
                  "if(!g)return;var n=g;while(n){if(n.scrollTop)n.scrollTop=0;n=n.parentElement;}"
                  "g.querySelectorAll('*').forEach(function(e){if(e.scrollTop)e.scrollTop=0;});"
                  "}catch(e){}})();</script>", height=0)
    except Exception:                                           # noqa: BLE001
        pass


def _game_dialog_body(w: Dict, props: List[Dict]):
    import game_card as GC
    if w.get("sport") == "SOCCER":                              # Nov 25: soccer's own card (three results)
        GC.render_soccer(GC.build_soccer(w, props))
        return
    if w.get("sport") == "UFC":                                 # Nov 25: a fight card (market only)
        GC.render_fight(GC.build_fight(w))
        return
    if w.get("sport") == "TENNIS":                              # Nov 25: a match card, not a basketball box
        GC.render_tennis(GC.build_tennis(w))
        return
    k = f"gcd_{_norm(w.get('game')).replace(' ', '_')}"
    game_props = players_in_game(all_props(w.get("sport") or ""), w) or list(props or [])
    who = _st.session_state.get(f"{k}_player")
    if who:                                                     # Nov 25: a player opened from this game card
        _scroll_dialog_top(f"{who}|{_st.session_state.get(f'{k}_player_mk')}")
        if _st.button("← Back to the game", key=f"{k}_back"):
            _st.session_state.pop(f"{k}_player", None)
            _st.session_state.pop(f"{k}_player_mk", None)
            _st.rerun(scope="fragment")
        _mk = _st.session_state.get(f"{k}_player_mk")
        row = next((r for r in game_props if _norm(player_of(r)) == _norm(who) and market_label(r) == _mk), None) \
            or next((r for r in game_props if _norm(player_of(r)) == _norm(who)), None)
        if row is not None:
            player_view(row, w.get("sport") or "", game_props, key=f"{k}_pv")
        else:                                                   # a name from Who's out / the rotation, no prop tonight
            no_prop_card(who, w)
        return
    g = GC.build(w)
    GC.render(g, props, key=k, day=_today_et(), w=w)
    try:                                                        # Nov 25: pace, form, team strength, log boxes
        late = hasattr(GC, "render_soft_spots")                 # an older loaded game_card draws it itself
        if late:
            GC.render_extras(g, w, _today_et(), k, soft_spots=False)
        else:
            GC.render_extras(g, w, _today_et(), k)
    except Exception:                                           # noqa: BLE001 -- the card never breaks on an extra
        late = False
    try:
        _players_section(w, game_props, k)
    except Exception:                                           # noqa: BLE001
        pass
    if late:                                                    # Nov 26 (speed): slow first read -- after the players
        try:
            GC.render_soft_spots(g, w, _today_et())
        except Exception:                                       # noqa: BLE001
            pass


STAT_LABEL = {"pts": "Points", "reb": "Rebounds", "ast": "Assists", "pra": "Pts+Reb+Ast", "fg3m": "Threes",
              "stl": "Steals", "blk": "Blocks", "tov": "Turnovers", "min": "Minutes",
              "pass_yds": "Pass yards", "pass_td": "Pass TDs", "pass_cmp": "Completions", "pass_att": "Pass attempts",
              "pass_int": "Interceptions", "rush_yds": "Rush yards", "rush_att": "Carries", "rush_td": "Rush TDs",
              "rec": "Receptions", "rec_yds": "Receiving yards", "tgt": "Targets", "rec_td": "Receiving TDs",
              "g": "Goals", "goals": "Goals", "a": "Assists", "assists": "Assists", "points": "Points",
              "sog": "Shots on goal", "shots": "Shots on goal", "toi": "Time on ice", "saves": "Saves"}


def his_games(pgames: Sequence[Dict], name: str) -> List[Dict]:
    """His box-score lines, newest first (matched on the full name, else the last name + first initial)."""
    want = _norm(name)
    mine = [p for p in pgames or [] if _norm(p.get("name")) == want]
    if not mine and want:
        parts = want.split()
        last, first = parts[-1], parts[0][:1]
        mine = [p for p in pgames or [] if _norm(p.get("name")).split()[-1:] == [last]
                and _norm(p.get("name"))[:1] == first]
    return sorted(mine, key=lambda p: str(p.get("order") or ""), reverse=True)


def stat_series(games: Sequence[Dict]) -> Dict[str, List[float]]:
    """{stat: values newest first} for every stat he has numbers in (Pts+Reb+Ast added for basketball)."""
    out: Dict[str, List[float]] = {}
    for g in games:
        st = dict(g.get("stats") or {})
        if all(k in st for k in ("pts", "reb", "ast")):
            try:
                st["pra"] = float(st["pts"] or 0) + float(st["reb"] or 0) + float(st["ast"] or 0)
            except (TypeError, ValueError):
                pass
        for k, v in st.items():
            try:
                out.setdefault(k, []).append(float(v))
            except (TypeError, ValueError):
                continue
    order = [k for k in STAT_LABEL if k in out] + [k for k in out if k not in STAT_LABEL]
    return {k: out[k] for k in order if any(out[k])}


def no_prop_card(name: str, w: Dict) -> None:
    """Nov 25 (owner: "the player card should be shown even if there is no prop"): a player with no line on tonight's
    board still gets his card -- the injury report and his recent games from the box scores, stat by stat, with the
    same L5 / L10 / L20 split. No line, so no chance and no pick: it says so."""
    import player_card as PC
    sport = w.get("sport") or ""
    full = w.get("_full") or {}
    home, away = full.get("home") or w.get("home"), full.get("away") or w.get("away")
    head = (f'<div style="background:linear-gradient(110deg,{HB.NAVY},{HB.SLATE});border:1px solid {HB.EDGE};'
            f'border-radius:14px;padding:16px 20px;margin:4px 0 10px;"><div style="color:{HB.INK};font-size:22px;'
            f'font-weight:800;">{name}</div><div style="color:{HB.INK_SOFT};font-size:13.5px;margin-top:3px;">'
            f'{sport} · {w.get("game") or ""}</div><div style="margin-top:8px;">{HB.chip("No prop tonight", HB.GRAY)}'
            f'</div></div>')
    _st.markdown(head, unsafe_allow_html=True)
    note = PC.injury_note({"Player": name}, sport)
    if note:
        (_st.error if note.startswith("🚑") else _st.info if note.startswith("ℹ️") else _st.warning)(note)
    try:                                                        # Nov 26 (owner): the day's news, on every player card
        import news as NW
        NW.render_player(sport, name)
    except Exception:                                           # noqa: BLE001
        pass
    games = []
    try:
        import game_card as GC
        _x, pg, _props = GC._rotation_data(sport, _today_et(), away or "", home or "")
        games = his_games(pg, name)
    except Exception:                                           # noqa: BLE001
        games = []
    series = stat_series(games)
    if not series:
        _st.info("No line on him on tonight's board, and no recent box scores on file for him yet.")
        return
    k = _norm(name).replace(" ", "_")
    stat = _st.pills("Stat", list(series), default=next(iter(series)), key=f"np_stat_{k}",
                     format_func=lambda s: STAT_LABEL.get(s, s.replace("_", " ").title())) or next(iter(series))
    vals = series[stat]
    opts = [o for o, n in SPLITS.items() if n <= 10 or len(vals) > 10]
    split = _st.pills("Games shown", opts, default="L10", key=f"np_split_{k}") or "L10"
    n = SPLITS.get(split, 10)
    win = vals[:n]
    avg = sum(win) / len(win) if win else None
    import components as C
    C.kpi_row([{"icon": "📊", "value": "—" if avg is None else f"{avg:.1f}", "label": f"Average · last {len(win)}"},
               {"icon": "⏮️", "value": f"{vals[0]:g}", "label": "Last game"},
               {"icon": "⬆️", "value": f"{max(win):g}", "label": "High"},
               {"icon": "⬇️", "value": f"{min(win):g}", "label": "Low"}])
    label = STAT_LABEL.get(stat, stat)
    ch = PC.bar_chart(PC.bars(vals, None, "Over", n), None, avg, label, proj_label="His average")
    if ch is not None:
        _st.altair_chart(ch, width="stretch", key=f"np_ch_{k}_{stat}_{n}")
    _st.caption(f"His {label.lower()} in his last {len(win)} games (box scores), oldest left. **Light-blue dotted** = "
                f"his average over them. No book line on him tonight, so there's no chance or pick — his card fills in "
                f"the moment the books post one.")


def players_in_game(rows: Sequence[Dict], w: Dict) -> List[Dict]:
    """Every saved pick in this game (any player), playable ones only -- the board's own list."""
    import game_card as GC
    full = w.get("_full") or {}
    home, away = full.get("home") or w.get("home"), full.get("away") or w.get("away")
    if not (home and away) and " @ " in str(w.get("game") or ""):
        away, home = str(w["game"]).split(" @ ", 1)
    return [r for r in rows or [] if r.get("game") and same_game(r.get("game"), home, away)]


MAIN_MARKETS = ("points", "pts+reb+ast", "pra", "passing yards", "pass yards", "rushing yards", "rush yards",
                "receiving yards", "receptions", "shots on goal", "goals", "rebounds", "assists", "threes made", "threes")


def _main(r: Dict) -> int:
    m = str(r.get("market") or r.get("Market") or "").lower()
    return MAIN_MARKETS.index(m) if m in MAIN_MARKETS else len(MAIN_MARKETS)


def _rank(r: Dict):
    """Playable picks (a tested tag, 🔒, 💰) first; otherwise his main stat (points, yards, shots...) rather than a
    side market that happens to carry a big Under chance; then the higher chance."""
    import todays_best as TB
    playable = bool(r.get("lock") or r.get("money") or r.get("use") in TB.PLAYABLE)
    return (not playable, 0 if playable else _main(r), -(r.get("chance") or 0))


def team_groups(rows: Sequence[Dict]) -> Dict[str, List[Dict]]:
    """{team: [one row per player, his highest-chance pick]} -- the game card's player list."""
    best: Dict[str, Dict] = {}
    for r in rows or []:
        name = player_of(r)
        if not name:
            continue
        cur = best.get(name)
        if cur is None or _rank(r) < _rank(cur):
            best[name] = r
    out: Dict[str, List[Dict]] = {}
    for r in sorted(best.values(), key=_rank):
        out.setdefault(str(r.get("team") or "—"), []).append(r)
    return out


@_st.cache_data(ttl=900, show_spinner=False, max_entries=16)
def _long_shots_cached(sport: str, day: str) -> List[Dict]:
    try:
        import long_shots_scan as LSS
        return LSS.value_rows(LSS.load(sport, day)) or []
    except Exception:                                           # noqa: BLE001
        return []


def long_shots_for(sport: str, name: str, day: Optional[str] = None) -> List[Dict]:
    """Nov 25 (owner): his value long shots tonight -- the long-shot scan's rungs (+400 or longer, worth more than the
    price at the honest chance), most probable first."""
    if not name:
        return []
    k = _norm(name)
    return [r for r in _long_shots_cached(sport, day or _today_et()) if _norm(r.get("Player")) == k]


def ls_mark(sport: str, name: str) -> str:
    return "💎 " if long_shots_for(sport, name) else ""


def _bet_mark(r: Dict) -> str:
    """🃏 / 🧪 in front of a player whose best pick is a bet or a tracked pick; nothing for info only."""
    try:
        import game_previews as GP
        use = ("💰 " if r.get("money") else "") + ("🔒 " if r.get("lock") else "") + str(r.get("use") or "")
        b = GP.prop_bet(r.get("sport") or "", use, r)
        return "🃏 " if b.startswith("🃏") else "🧪 " if b.startswith("🧪") else ""
    except Exception:                                           # noqa: BLE001
        return ""


def _pos_tag(r: Dict) -> str:
    """Nov 30 (owner): his position beside his name in the game card ("(G)", "(LW)"); "" when unknown."""
    import player_card as PC
    p = PC.pos_short(r.get("slot") or r.get("_slot"))
    return f" ({p})" if p else ""


def _players_section(w: Dict, rows: Sequence[Dict], k: str) -> None:
    """Nov 25 (members: PropSeason's game card scrolls down to the players and their props): each team's players with
    a pick tonight; tap one for his card, right here in the game card."""
    groups = team_groups(rows)
    _st.markdown("**Players & props**")
    if not groups:
        _st.caption("No player props on tonight's board for this game yet — they're added as the books post lines.")
        return
    cols = _st.columns(min(2, len(groups)))
    for (team, lst), col in zip(groups.items(), cols * 2):
        with col:
            _st.markdown(f"<div style='color:{HB.INK_SOFT};font-size:12px;letter-spacing:.05em;'>{team.upper()}</div>",
                         unsafe_allow_html=True)
            for i, r in enumerate(lst[:15]):
                n_props = sum(1 for x in rows if _norm(player_of(x)) == _norm(player_of(r)))
                ch = _chance(r.get("earned") if r.get("earned") is not None else r.get("chance"))
                label = (f"{_bet_mark(r)}{ls_mark(r.get('sport') or w.get('sport') or '', player_of(r))}"
                         f"{player_of(r)}{_pos_tag(r)} — {market_label(r)} · "
                         f"{ch}{'' if r.get('earned') is not None else ' model'}"
                         + (f" (+{n_props - 1} more)" if n_props > 1 else ""))
                # Nov 25 (owner): a pick that passes the board's checks is highlighted, not a gate on who's listed
                if _st.button(label, key=f"{k}_pl_{_norm(team)}_{i}", width="stretch",
                              type="primary" if _bet_mark(r).startswith("🃏") else "secondary"):
                    _st.session_state[f"{k}_player"] = player_of(r)
                    _st.session_state[f"{k}_player_mk"] = market_label(r)    # Nov 27: open on the prop listed here
                    _st.rerun(scope="fragment")
    _st.caption("💎 has a value long shot tonight (an alternate line at +400 or longer) · "
                "🃏 a bet (highlighted) · 🧪 tracking · no mark = the model's read only. Each player shows a bet if he has "
                "one, else his main stat. The % is the earned chance (how picks like it have actually done); \"model\" "
                "marks the model's own chance where there's no earned one yet. Tap a player for his card and every "
                "prop he has tonight; anyone without a prop opens from Who's out or the rotation above.")


@_st.dialog("Pick", width="large")
def _basic_dialog(c: Dict):
    import game_card as GC
    GC.render_basic(c)


@_st.cache_data(ttl=600, show_spinner=False, max_entries=16)
def _all_props_cached(sport: str, day: str) -> List[Dict]:
    import todays_best as TB
    rows = TB.load_reads(sport, day) or TB.load_all_props(sport, day)   # every read when saved, else the playable
    try:
        import injury_check as IC                               # players ruled out drop off here too
        if IC.live_for(day):
            rows = IC.screen(rows, lambda r: sport, player_of)
    except Exception:                                           # noqa: BLE001
        pass
    return rows


@_st.cache_data(ttl=600, show_spinner=False, max_entries=8)
def _soccer_rows_cached(day: str, past: bool) -> List[Dict]:
    import todays_best as TB
    return TB.soccer_rows(day, past=past)


@_st.cache_data(ttl=600, show_spinner=False, max_entries=8)
def _soccer_flags_cached(day: str) -> List[Dict]:
    import todays_best as TB
    return TB.soccer_flags(day)


def _today_et() -> str:
    import pytz
    from datetime import datetime as _dt
    return _dt.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")


def soccer_games(day: str, loader: Optional[Callable] = None) -> List[Dict]:
    """Nov 25 (owner: soccer cards said "isn't on the saved board yet"): the day's soccer games, earliest first."""
    try:
        if loader is None:
            import todays_best as TB
            from datetime import datetime as _dt
            import pytz
            past = day < _dt.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
            rows = _soccer_rows_cached(day, past)              # Nov 25: cached -- reading every league is slow
        else:
            rows = loader(day)
    except Exception:                                           # noqa: BLE001
        rows = []
    return sorted(rows, key=kickoff_key)


@_st.cache_data(ttl=600, show_spinner=False, max_entries=4)
def _ufc_card_cached(day: str) -> List[Dict]:
    import customer_today as CT
    import ufc_engine as UE
    k = CT.odds_key()
    return UE.main_card_only(UE.get_card(k, day)) if k else []


def ufc_bouts(day: str, loader: Optional[Callable] = None) -> List[Dict]:
    """Nov 25 (owner: "how do we handle UFC that one seems like an outlier"): the day's main-card bouts (one odds
    request, cached 10 minutes), each as a game-strip row."""
    try:
        card = loader(day) if loader is not None else _ufc_card_cached(day)
    except Exception:                                           # noqa: BLE001
        card = []
    out = []
    for b in card or []:
        out.append(dict(b, sport="UFC", game=f"{b.get('a')} vs {b.get('b')}", _rec={"kickoff": b.get("commence")}))
    return sorted(out, key=kickoff_key)


def soccer_flags(day: str) -> List[Dict]:
    try:
        return _soccer_flags_cached(day)
    except Exception:                                           # noqa: BLE001
        return []


def _chance(x) -> str:
    try:
        return f"{float(x):.0%}"
    except (TypeError, ValueError):
        return "—"


def coach_for_card(c: Dict, grade) -> str:
    """Nov 29: My Coach's call on a pick card (a prop with a player, side, line and price), or ""."""
    if not grade or c.get("kind") not in (None, "Prop"):
        return ""
    try:
        price = float(str(c.get("price") or "").replace("+", "").split()[0])
    except (TypeError, ValueError, IndexError):
        return ""
    side, line = c.get("side"), c.get("line")
    if side not in ("Over", "Under") or line is None or not c.get("player"):
        return ""
    ch = c.get("earned") if c.get("earned") is not None else c.get("chance")
    return grade({"sport": c.get("sport"), "kind": "Prop", "player": c.get("player"), "market": c.get("market"),
                  "side": side, "line": line, "price": price, "chance": None if ch is None else float(ch),
                  "pick": c.get("pick")})


# --------------------------------------------------------------------------- past days: how each card did
def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@_st.cache_data(ttl=1800, show_spinner=False, max_entries=64)
def _graded_props(day: str, legs: tuple) -> Dict[tuple, Dict]:
    """{leg: {"hit", "actual"}} for (sport, game, player, market, side, line) legs, from the final box scores."""
    import pickem_slip as PKS
    lines = [{"sport": sp, "game": g, "player": pl, "market": mk, "side": "More" if sd == "Over" else "Less",
              "app_line": ln, "_k": (sp, g, pl, mk, sd, ln)} for sp, g, pl, mk, sd, ln in legs]
    return {x["_k"]: {"hit": bool(x["hit"]), "actual": x.get("actual")} for x in PKS.grade_lines(lines, day)}


@_st.cache_data(ttl=1800, show_spinner=False, max_entries=64)
def _ledger_results(sport: str, day: str) -> Dict[str, Dict]:
    """{pick text: {"result": win / loss / push / None, "clv_mark", "clv_pct"}} from the day's ledgers (the game lines
    it kept, and the shown props). Nov 30 (owner, capper item 1): the close too -- did the pick beat the closing price."""
    import pick_ledger as PL
    out = {}
    for kind, sp in (("games", sport), ("cand", sport), ("money", sport), ("strong", "ALL"), ("hot", "ALL")):
        try:
            for r in PL.rows(kind, sp, day):
                if r.get("pick") and (sp != "ALL" or r.get("sport") == sport):
                    out.setdefault(str(r["pick"]), {"result": r.get("result"), "clv_mark": r.get("clv_mark"),
                                                    "clv_pct": r.get("clv_pct")})
        except Exception:                                       # noqa: BLE001
            continue
    return out


def past_results(sport: str, day: str, cards: Sequence[Dict], rows: Sequence[Dict], graded=None,
                 ledger=None) -> List[Optional[str]]:
    """Nov 30 (pro-desk decision 4: a past day's Today showed its cards with no results): each card's result mark --
    "✅ Won", "❌ Lost", "➖ Push" (with the stat for a player pick) -- or None while it isn't graded. Player picks are
    graded from the box score at the card's own line; game lines from the day's graded ledgers."""
    legs, keyed = [], []
    for c in cards:
        r = prop_row_for(rows, c) if c.get("kind") == "Prop" else None
        k = None
        if r is not None and _num(r.get("line")) is not None and r.get("side") in ("Over", "Under") and r.get("game"):
            k = (sport, r["game"], r.get("player"), r.get("market"), r["side"], _num(r["line"]))
            legs.append(k)
        keyed.append(k)
    try:
        g = (graded or _graded_props)(day, tuple(dict.fromkeys(legs))) if legs else {}
    except Exception:                                           # noqa: BLE001
        g = {}
    try:
        led = ledger if ledger is not None else _ledger_results(sport, day)
    except Exception:                                           # noqa: BLE001
        led = {}
    out = []
    for c, k in zip(cards, keyed):
        hit = g.get(k) if k else None
        entry = led.get(str(c.get("pick") or ""))
        if isinstance(entry, str):
            entry = {"result": entry}
        entry = entry or {}
        if hit is not None:
            act = hit.get("actual")
            stat = f" ({act:g})" if isinstance(act, (int, float)) else ""
            mark = ("✅ Won" if hit["hit"] else "❌ Lost") + stat
        else:
            mark = {"win": "✅ Won", "loss": "❌ Lost", "push": "➖ Push"}.get(entry.get("result"))
        out.append(mark + clv_text(entry.get("clv_mark"), entry.get("clv_pct")) if mark else None)
    return out


def clv_text(mark: Optional[str], pct=None) -> str:
    """" · beat the close (+3.1%)" -- did the pick's price or line beat where the market closed; "" when unknown."""
    if mark == "beat":
        return " · beat the close" + (f" ({float(pct):+.1f}%)" if pct is not None else "")
    if mark == "lost":
        return " · lost to the close" + (f" ({float(pct):+.1f}%)" if pct is not None else "")
    if mark == "same":
        return " · matched the close"
    return ""


def pick_card_html(c: Dict) -> str:
    if c.get("_result"):                                        # Nov 30: a past day's card shows how it did
        tone = HB.WIN if c["_result"].startswith("✅") else (HB.LOSS if c["_result"].startswith("❌") else HB.INK_SOFT)
        return _card_html(c, f'<span style="color:{tone};font-size:13px;font-weight:800;">{c["_result"]}</span>')
    return _card_html(c, None)


def _record_mark(sport) -> str:
    """Dec 6 (owner): a record earns its ✅ only where H2's Official record in that sport has earned a bet."""
    try:
        import game_previews as GP
        return "✅ " if GP.lane_earned(sport or "") else "🧪 Tracking · "
    except Exception:                                           # noqa: BLE001
        return "🧪 Tracking · "


def _card_html(c: Dict, result_tag: Optional[str]) -> str:
    tag = c.get("bet") or (c.get("record") and f"{_record_mark(c.get('sport'))}{c['record']}") or ""
    top = result_tag if result_tag else HB.bet_chip(c["bet"]) if c.get("bet") else (
        f'<span style="color:{HB.INK_SOFT};font-size:12px;">{tag}</span>' if tag else "")
    icons = ("💰 " if c.get("money") else "") + ("🔒 " if c.get("lock") else "")
    price = c.get("price") if c.get("price") not in (None, "", "—") else ""
    ch = _chance(c.get("chance"))
    # Nov 25: an untested line pick shows no chance on the boards -- say what it is instead of a bare dash
    big = (f'<div style="color:{HB.BLUE};font-size:24px;font-weight:800;margin-top:4px;">{ch}'
           f'<span style="color:{HB.GOLD};font-size:13px;font-weight:700;"> {price}</span></div>' if ch != "—" else
           f'<div style="color:{HB.INK_SOFT};font-size:13px;margin-top:6px;">{c.get("basis") or "No chance shown"}'
           + (f'<span style="color:{HB.GOLD};font-weight:700;"> · {price}</span>' if price else "") + '</div>')
    coach = ""
    if c.get("_coach") and c["_coach"] != "—":                  # Nov 29 (owner): My Coach's call, owner build
        coach = (f'<div style="color:{HB.INK_SOFT};font-size:12px;margin-top:3px;">🧑‍🏫 Coach: '
                 f'<b style="color:{HB.INK};">{c["_coach"]}</b></div>')
    inj = coach
    if c.get("_inj"):                                           # Nov 25: tonight's injury report says questionable
        import injury_check as IC
        inj += (f'<div style="color:{HB.GOLD};font-size:12px;font-weight:700;margin-top:3px;">'
                f'{IC.chip(c["_inj"])} — check news before betting</div>')
    return (f'<div class="h2-card" style="min-height:132px;">{top}'
            f'<div style="color:{HB.INK};font-weight:800;font-size:15.5px;margin-top:7px;line-height:1.25;">'
            f'{icons}{c.get("pick") or ""}</div>' + inj + big +
            f'<div style="color:{HB.INK_SOFT};font-size:12px;margin-top:2px;">{c.get("game") or ""}'
            f'{" · " + c["time"] if c.get("time") else ""}</div></div>')


def _win_txt(w: Dict) -> str:
    """Nov 25 (tennis): the model's pick to win, when a game has no spread or total."""
    try:
        return f"{w['winner']} {float(w['chance']):.0%} to win" if w.get("winner") else "—"
    except (TypeError, ValueError):
        return "—"


def fight_tile_html(w: Dict) -> str:
    import game_card as GC
    g = GC.build_fight(w)
    a, b = g["fighters"]

    def px(x):
        v = GC._num(x.get("price"))
        return "—" if v is None else f"{v:+.0f}"
    fav = max(g["fighters"], key=lambda x: x.get("market") or 0)
    return (f'<div class="h2-card" style="min-height:108px;"><div style="color:{HB.INK_SOFT};font-size:11.5px;letter-spacing:.05em;">'
            f'{g.get("time") or ""}</div><div style="color:{HB.INK};font-weight:800;font-size:14px;margin-top:3px;'
            f'line-height:1.25;">{g["game"]}</div><div style="color:{HB.GOLD};font-size:12.5px;margin-top:4px;">'
            f'{last_name(a["name"])} {px(a)} · {last_name(b["name"])} {px(b)}</div>'
            f'<div style="color:{HB.INK_SOFT};font-size:12px;">Market: {fav["name"]} '
            + ("—" if fav.get("market") is None else f'{fav["market"]:.0%}') + '</div>'
            f'<div style="margin-top:6px;">{HB.bet_chip("Info only")}</div></div>')


MKT_SHORT = {"points": "Pts", "rebounds": "Reb", "assists": "Ast", "threes made": "3PM", "pts+reb+ast": "PRA",
             "pra": "PRA", "passing yards": "Pass Yds", "pass yards": "Pass Yds", "rushing yards": "Rush Yds",
             "rush yards": "Rush Yds", "receiving yards": "Rec Yds", "receptions": "Rec", "shots on goal": "SOG",
             "goals": "Goals", "passing tds": "Pass TDs", "rush attempts": "Carries"}


_SUFFIX = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}


def last_name(name) -> str:
    """Dec 2 (scrub: "Jr. PRA U 14.5"): the surname, skipping Jr./Sr./II/III."""
    parts = str(name or "").split()
    while len(parts) > 1 and parts[-1].lower() in _SUFFIX:
        parts = parts[:-1]
    return parts[-1] if parts else ""


def standouts(props: Sequence[Dict], n_sides: int = 2) -> List[Dict]:
    """Nov 26 (PropSeason pass 3): each side's top read on the board -- the playable prop with the best earned chance
    per team (a 'No edge' read never counts). [{team, player, text, chance}], at most one per team."""
    best: Dict[str, Dict] = {}
    for r in props or []:
        if r.get("kind") not in (None, "Prop") or not r.get("player") or not r.get("team"):
            continue
        if str(r.get("use") or "").startswith("⚪"):
            continue
        import pick_gate as _PG                                 # Dec 2: one rule for a lean, every page
        if not _PG.lean_ok(r):
            continue
        ch = r.get("earned") if r.get("earned") is not None else r.get("chance")
        try:
            ch = float(ch)
        except (TypeError, ValueError):
            continue
        t = str(r["team"])
        if t not in best or ch > best[t]["chance"]:
            mk = str(r.get("market") or "")
            side = str(r.get("side") or "")[:1].upper()
            line = r.get("line")
            txt = (f"{last_name(r['player'])} {MKT_SHORT.get(mk.lower(), mk)} "
                   + (f"{side} {float(line):g}" if line is not None and side else str(r.get("pick") or "")[:24]))
            best[t] = {"team": t, "player": r["player"], "text": txt.strip(), "chance": ch}
    return sorted(best.values(), key=lambda x: -x["chance"])[:n_sides]


def standouts_html(props: Sequence[Dict]) -> str:
    got = standouts(props)
    if not got:
        return ""
    return ('<div style="color:{c};font-size:11.5px;margin-top:3px;line-height:1.35;">⭐ '.format(c=HB.INK_SOFT)
            + " · ".join(f'{x["team"]}: <b style="color:{HB.INK};">{x["text"]}</b> {x["chance"]:.0%}' for x in got)
            + "</div>")


def game_tile_html(w: Dict, props: Optional[Sequence[Dict]] = None) -> str:
    if w.get("sport") == "UFC":
        return fight_tile_html(w)
    import game_lines_table as GLT
    try:
        bet = GLT.bet(w)
    except Exception:                                           # noqa: BLE001
        bet = ""
    try:
        gone = GLT.started(w)
    except Exception:                                           # noqa: BLE001
        gone = False
    lines = " · ".join(x for x in (w.get("spread_txt") or "", f"O/U {w['total_txt']}" if w.get("total_txt") else "")
                       if x) or (str(w.get("lean_detail") or "").replace("market: ", "Market: ")
                                 or (f"{w['winner']} {float(w['price']):+.0f}" if w.get("winner")
                                     and isinstance(w.get("price"), (int, float)) else "No line yet"))
    return (f'<div class="h2-card" style="min-height:108px;{"opacity:.55;" if gone else ""}">'
            f'<div style="color:{HB.INK_SOFT};font-size:11.5px;letter-spacing:.05em;">'
            f'{w.get("time") or ""}{" · started" if gone else ""}</div>'
            f'<div style="color:{HB.INK};font-weight:800;font-size:14px;margin-top:3px;line-height:1.25;">'
            f'{w.get("game") or ""}</div>'
            f'<div style="color:{HB.GOLD};font-size:12.5px;margin-top:4px;">{lines}</div>'
            f'<div style="color:{HB.BLUE_SOFT};font-size:12px;">Model: {w.get("model_txt") or w.get("best") or _win_txt(w)}</div>'
            + (f'<div style="color:{HB.INK};font-size:12px;margin-top:3px;">📏 Model leans: <b>{w["best"]}</b></div>'
               if w.get("best") and w.get("sport") not in ("SOCCER", "UFC", "TENNIS")
               and __import__("pick_gate").line_pick_ok(w) else "")
            + (standouts_html(props) if props else "")
            + f'<div style="margin-top:6px;">{HB.bet_chip(bet) if bet else ""}</div></div>')


def render(live: Sequence, rows: Sequence[Dict], winners: Sequence[Dict], day: str,
           records_for: Optional[Callable] = None, line_rows: Optional[Callable] = None,
           search_rows: Optional[Sequence[Dict]] = None) -> None:
    """The Cards view: one row per sport (busiest first), its pick cards, then its game strip."""
    import streamlit as st
    import game_card as GC
    player_dlg, game_dlg = _player_dialog, _game_dialog
    import perf as _PF0
    sections = []
    for s in live:
        with _PF0.timed(f"Cards: {s.key} picks + games"):
            try:
                cards = sport_cards(s.key, rows, winners, day, records_for, line_rows)
            except Exception:                                   # noqa: BLE001 -- one sport never blanks the page
                cards = []
            games = (soccer_games(day) if s.key == "SOCCER" else ufc_bouts(day) if s.key == "UFC"
                     else games_for(winners, s.key))
        if cards or games:
            sections.append((s, cards, games))
    if not sections:
        st.info("No games or picks on today's boards yet. Boards fill in through the day as the books post lines.")
        return
    sections.sort(key=lambda x: (-len(x[1]), -len(x[2])))
    import perf as _PF
    try:
        with _PF.timed("Cards: search + favorites"):
            _search_and_favorites(list(rows or []) + list(search_rows or []), player_dlg)
    except Exception:                                           # noqa: BLE001 -- extras never blank the page
        pass
    keys = {s.key for s in live}
    try:                                                        # Nov 25 (second PropSeason pass): two strips
        with _PF.timed("Cards: game-line moves strip"):
            _moves_strip([w for w in winners or [] if w.get("sport") in keys], game_dlg, rows)
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 26: the prop market watch
        with _PF.timed("Cards: prop market watch"):
            _prop_moves_strip(sorted(keys), day)
    except Exception:                                           # noqa: BLE001
        pass
    try:
        with _PF.timed("Cards: streaks strip"):
            _streaks_strip([r for r in list(rows or []) + list(search_rows or []) if r.get("sport") in keys],
                           player_dlg)
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # Nov 29 (owner): the coach's call on each card
        import log_ui as _LUt
        _cgt = _LUt.coach_grader(_today_et())
    except Exception:                                           # noqa: BLE001
        _cgt = None

    @st.fragment
    def _cards():                                           # Nov 25: a tap reruns only the cards
        for s, cards, games in sections:
            with st.container(border=True):
                st.markdown(f"#### {s.icon} {s.key}  \n<span style='opacity:.7'>{len(games)} {'fight' if s.key == 'UFC' else 'game'}"
                            f"{'s' if len(games) != 1 else ''} today</span>", unsafe_allow_html=True)
                if cards:
                    _res = [None] * len(cards)
                    if day < _today_et():                       # Nov 30: a past day's cards show how they did
                        try:
                            with _PF.timed(f"Cards: {s.key} results"):
                                _res = past_results(s.key, day, cards, rows)
                        except Exception:                       # noqa: BLE001
                            pass
                    for i, (col, c) in enumerate(zip(st.columns(CARDS_PER_SPORT), cards)):
                        c = dict(c, _result=_res[i]) if _res[i] else c
                        with col.container(border=True):
                            st.markdown(pick_card_html(dict(c, _coach=coach_for_card(c, _cgt))),
                                        unsafe_allow_html=True)
                            if st.button("Open →", key=f"tv_card_{s.key}_{i}", width="stretch",
                                         help="Open this pick's player card" if c.get("kind") == "Prop"
                                         else "Open this game's card"):
                                if c.get("kind") == "Prop":
                                    row = prop_row_for(rows, c)
                                    if row is not None:
                                        player_dlg(row, s.key)
                                    else:
                                        st.toast("That player's card isn't on the saved board yet.")
                                else:
                                    w = GC.for_game(list(winners or []) + list(games if s.key == "SOCCER" else []),
                                                    c.get("game"))
                                    if w is not None and w.get("sport") == "SOCCER":
                                        game_dlg(w, soccer_flags(day))
                                    elif w is not None:
                                        game_dlg(w, props_in_game(rows, w))
                                    else:                           # Nov 25: never a dead end -- the pick's own facts
                                        _basic_dialog(dict(c, sport=s.key))
                else:
                    st.caption("H2 has no UFC model yet — tonight's card at market odds. Open a fight for the odds."
                               if s.key == "UFC" else "No pick clears the bar here yet. Open a game below for the model's "
                               "read.")
                if games:
                    st.markdown(f"<div style='color:{HB.INK_SOFT};font-size:12.5px;margin:6px 0 2px;letter-spacing:.05em;'>"
                                f"{'FIGHTS' if s.key == 'UFC' else 'GAMES'} · EARLIEST FIRST</div>", unsafe_allow_html=True)
                    shown = games[:STRIP_MAX]
                    for start in range(0, len(shown), 4):
                        cols = st.columns(4)
                        for j, w in enumerate(shown[start:start + 4]):
                            with cols[j].container(border=True):
                                st.markdown(game_tile_html(w, None if w.get("sport") == "SOCCER"
                                                           else props_in_game(rows, w)), unsafe_allow_html=True)
                                if st.button("Game card →", key=f"tv_game_{s.key}_{start + j}", width="stretch"):
                                    game_dlg(w, soccer_flags(day) if w.get("sport") == "SOCCER"
                                             else props_in_game(rows, w))
                    if len(games) > STRIP_MAX:
                        st.caption(f"{len(games) - STRIP_MAX} more {s.key} games under **Games** in the sidebar, or "
                                   "switch to **Table** above.")
    with _PF.timed("Cards: every sport's cards and game tiles"):
        _cards()


def pick_text(r: Dict) -> str:
    """The pick without the player's name in front ("Tre Jones Pts+Reb+Ast Under 22.5" -> "Pts+Reb+Ast Under 22.5")."""
    pick, name = str(r.get("pick") or ""), player_of(r)
    return pick[len(name):].strip() if name and pick.startswith(name) else pick


def search_options(rows: Sequence[Dict]) -> List[Dict]:
    """Every player pick on today's boards, one per player and market, A to Z by player."""
    seen, out = set(), []
    for r in rows or []:
        if r.get("kind") != "Prop" or not player_of(r):
            continue
        k = (r.get("sport"), player_of(r), r.get("market") or r.get("pick"))
        if k not in seen:
            seen.add(k)
            out.append(r)
    return sorted(out, key=lambda r: player_of(r).lower())


def _open_search():
    _st.session_state["tv_search_open"] = True


def _search_and_favorites(rows: Sequence[Dict], player_dlg) -> None:
    import streamlit as st
    opts = search_options(rows)
    if not opts:
        return
    c1, c2 = st.columns([3, 2])
    with c1:
        i = st.selectbox(f"🔎 Find a player tonight ({len(opts)} picks)", [None] + list(range(len(opts))),
                         key="tv_search", on_change=_open_search,
                         format_func=lambda i: "Type a name…" if i is None else
                         f"{player_of(opts[i])} — {pick_text(opts[i])} ({opts[i].get('sport')}, "
                         f"{opts[i].get('time') or ''})")
    if i is not None and st.session_state.pop("tv_search_open", False):
        player_dlg(opts[i], opts[i].get("sport") or "")
    favs = favorites()
    mine = [r for r in opts if player_of(r) in favs]
    with c2:
        st.caption(f"⭐ {len(favs)} favorite player{'s' if len(favs) != 1 else ''}"
                   + (f" · {len(mine)} pick{'s' if len(mine) != 1 else ''} tonight" if favs else
                      " — open any player card and tap ⭐ Favorite to pin him here."))
    if mine:
        with st.container(border=True):
            st.markdown("#### ⭐ Your players tonight")
            for start in range(0, min(len(mine), 8), 4):
                cols = st.columns(4)
                for j, r in enumerate(mine[start:start + 4]):
                    c = {"pick": r.get("pick"), "chance": r.get("chance"), "price": r.get("price"),
                         "game": r.get("game"), "time": r.get("time"), "money": r.get("money"), "lock": r.get("lock")}
                    with cols[j].container(border=True):
                        st.markdown(pick_card_html(c), unsafe_allow_html=True)
                        if st.button("Open →", key=f"tv_fav_{start + j}", width="stretch"):
                            player_dlg(r, r.get("sport") or "")



# --------------------------------------------------------------------------- line moves and streaks (Nov 25)
MOVE_MIN = 1.0


FIXED_SPREAD_SPORTS = ("NHL", "MLB")


def line_moves(winners: Sequence[Dict], n: int = 8) -> List[Dict]:
    """Today's biggest spread moves (open -> now, 1+ point), biggest first: {"w", "size", "text", "our_way"}."""
    out = []
    try:
        import game_lines_table as _GLT
        _gone = _GLT.started
    except Exception:                                           # noqa: BLE001
        _gone = lambda _w: False                                # noqa: E731
    for w in winners or []:
        try:
            if _gone(w):                                        # Dec 2 scrub: a finished game's move is history
                continue
        except Exception:                                       # noqa: BLE001
            pass
        p = w.get("_full") or {}
        try:
            o, l = float(p["open_line"]), float(p["line"])
        except (TypeError, ValueError, KeyError):
            continue
        if abs(l - o) < MOVE_MIN:
            continue
        # line = the market's expected home margin, so the home spread is its negative
        text = w.get("spread_move_why") or f"{p.get('home')} {-o:+g} → {-l:+g}"
        # Nov 30 (pro-desk test: "Utah Mammoth -1.5 → +1.5, moved 3 pts"): a puck line / run line is always 1.5 -- a
        # change there is the favorite switching sides, not a 3-point move
        flip = (w.get("sport") in FIXED_SPREAD_SPORTS) and abs(abs(o) - abs(l)) < 0.01 and o * l < 0
        if (w.get("sport") in FIXED_SPREAD_SPORTS) and not flip:
            continue
        out.append({"w": w, "size": 1.0 if flip else abs(l - o), "text": text, "flip": flip,
                    "our_way": None if not w.get("spread_move") else w["spread_move"].startswith("📈")})
    return sorted(out, key=lambda m: -m["size"])[:n]


def streak(values: Sequence[float], line, side: str) -> int:
    """How many games in a row, newest first, the player cleared tonight's line for the pick's side."""
    import player_card as PC
    try:
        ln = float(line)
    except (TypeError, ValueError):
        return 0
    k = 0
    for v in values or []:
        if v is None or not PC.cleared(float(v), ln, side):
            break
        k += 1
    return k


def hot_streaks(rows: Sequence[Dict], min_len: int = 5, n: int = 8) -> List[Dict]:
    """Players on a run against tonight's line (5+ straight), longest first, one per player and market."""
    seen, out = set(), []
    for r in rows or []:
        if r.get("kind") != "Prop" or r.get("side") not in ("Over", "Under") or r.get("line") is None:
            continue
        k = (r.get("sport"), player_of(r), r.get("market"), r.get("side"))
        if k in seen:
            continue
        seen.add(k)
        st_ = streak(r.get("values") or [], r.get("line"), r["side"])
        if st_ >= min_len:
            out.append(dict(r, _streak=st_, _of=len(r.get("values") or [])))
    return sorted(out, key=lambda r: (-r["_streak"], -(r.get("chance") or 0)))[:n]


def _prop_index(sport: str, day: str):
    import streamlit as st

    @st.cache_data(ttl=900, show_spinner=False, max_entries=16)
    def load(sp, d):
        import line_history as LH
        return LH.sport_index(sp, since=d)
    return load(sport, day)


def _prop_moves_strip(sports_: Sequence[str], day: str) -> None:
    """Nov 26 (PropSeason pass 3): the biggest pregame prop line moves today, two or more books agreeing."""
    import streamlit as st
    import prop_moves as PMV
    want = [s for s in sports_ if s in PMV.SPORTS]
    mv = PMV.saved(day, want)                                   # Nov 30: the hourly job's list (~1 s saved here)
    if mv is None:
        mv = PMV.for_sports(want, day, _prop_index)
    if not mv:
        return
    with st.expander(f"📊 Prop market watch — biggest line moves today ({len(mv)})", expanded=False):
        for m in mv:
            st.markdown(f"- **{m['sport']}** · {PMV.text(m)}" + (f" · {m['game']}" if m.get("game") else ""))
        st.caption("Each prop's line from today's first check to now, the books' median move (two or more books moving "
                   "the same way). Games that have started are left out. A move is the market adjusting — news, money "
                   "or both — not a pick on either side.")


def _moves_strip(winners: Sequence[Dict], game_dlg, rows) -> None:
    import streamlit as st
    mv = line_moves(winners)
    if not mv:
        return
    st.markdown(f"#### 📈 Biggest line moves today")
    st.caption("The spread from its opening number to now. 📈 = moving toward the side the model likes (books agreeing "
               "with it); 📉 = away from it. Context, not a pick — tap a game for the full read.")
    for start in range(0, min(len(mv), 8), 4):
        cols = st.columns(4)
        for j, m in enumerate(mv[start:start + 4]):
            w = m["w"]
            arrow = "" if m["our_way"] is None else ("📈 toward the model" if m["our_way"] else "📉 away from the model")
            with cols[j].container(border=True):
                st.markdown(f'<div class="h2-card" style="min-height:92px;"><div style="color:{HB.INK_SOFT};font-size:11.5px;">'
                            f'{w.get("sport")} · {w.get("time") or ""}</div><div style="color:{HB.INK};font-weight:800;'
                            f'font-size:13.5px;margin-top:2px;line-height:1.25;">{w.get("game")}</div>'
                            f'<div style="color:{HB.GOLD};font-size:13px;font-weight:700;margin-top:4px;">{m["text"]}'
                            f'</div><div style="color:{HB.INK_SOFT};font-size:12px;">'
                            + ("the favorite switched sides" if m.get("flip") else f'moved {m["size"]:g} pts')
                            + f'{" · " + arrow if arrow else ""}</div></div>', unsafe_allow_html=True)
                if st.button("Game card →", key=f"tv_move_{start + j}", width="stretch"):
                    game_dlg(w, props_in_game(rows, w))


def _streaks_strip(rows: Sequence[Dict], player_dlg) -> None:
    import streamlit as st
    import game_previews as GP
    hs = hot_streaks(rows)
    if not hs:
        return
    st.markdown("#### 🔥 Hot streaks against tonight's line")
    st.caption("Players who cleared tonight's exact line for this side in 5+ straight games. A streak is context, not a "
               "reason by itself: each card shows the model's earned chance and whether it's a bet.")
    for start in range(0, len(hs), 4):
        cols = st.columns(4)
        for j, r in enumerate(hs[start:start + 4]):
            use = ("💰 " if r.get("money") else "") + ("🔒 " if r.get("lock") else "") + str(r.get("use") or "")
            bet = GP.prop_bet(r.get("sport") or "", use, r)
            ch = r.get("chance")
            with cols[j].container(border=True):
                st.markdown(f'<div class="h2-card" style="min-height:118px;">{HB.bet_chip(bet)}<div style="color:{HB.INK};font-weight:800;'
                            f'font-size:14.5px;margin-top:6px;line-height:1.25;">{r.get("pick")}</div>'
                            f'<div style="color:{HB.GOLD};font-size:13px;font-weight:700;margin-top:3px;">🔥 '
                            f'{r["_streak"]} straight</div><div style="color:{HB.INK_SOFT};font-size:12px;">'
                            + ("" if ch is None else f"earned chance {float(ch):.0%} · ")
                            + f'{r.get("sport")} · {r.get("time") or ""}</div></div>', unsafe_allow_html=True)
                if st.button("Open →", key=f"tv_streak_{start + j}", width="stretch"):
                    player_dlg(r, r.get("sport") or "")
