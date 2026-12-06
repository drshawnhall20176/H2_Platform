"""
college_lines.py — the game-line plays at the top of Best Bets for college sports (Nov 24).

Owner: "if you take a look through NCAAMB we have an interesting issue because most times Best Bets is empty. I think
the problem is that sportsbooks are not posting player props." Measured Nov 24 (research/ncaamb_props_supply.py): on
Nov 16-24 the sportsbooks priced college basketball props on 0-5 games a day out of 22-85 (FanDuel only); everything
else was PrizePicks / Underdog pick'em lines, which have tested as coin flips (51-52%), so the props board filters
them out and the page reads empty. College basketball is a game-line sport for us, so Best Bets now leads with the
day's game-line plays — 💰 Money picks (tested) and the ✅ close-gap games (tracked forward) — and says how many games
the books priced props on.
"""
from __future__ import annotations
import card_links as _cl  # Dec 2: every table opens its player / game card

from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

COLLEGE = ("NCAAMB", "NCAAF")


def prop_supply(plays: Sequence[Dict], n_games: int) -> str:
    """'Sportsbooks priced props on 2 of 44 games today (FanDuel); the rest are pick'em-app lines.'"""
    import odds_api as O
    priced = [p for p in plays or [] if p.get("PriceSource") == "book" and not p.get("Pickem")]
    games = {p.get("Game") for p in priced if p.get("Game")}
    books = sorted({O.book_label(p.get("RealPriceBook")) for p in priced if p.get("RealPriceBook")})
    return (f"Sportsbooks priced player props on **{len(games)} of {n_games}** games today"
            + (f" ({', '.join(books)})" if books else "")
            + ". The rest are pick'em-app lines (PrizePicks, Underdog), which have tested as coin flips — so the "
              "edge in this sport is on the game lines below.")


GL_MARKETS = ("📏 Spread", "📏 Total", "📏 Moneyline")      # Best Bets' Markets filter: the game lines


def _icon(use) -> str:
    """'🎯 Single only' -> '🎯'; '⚪ No edge' / '' -> ''."""
    u = str(use or "").strip()
    return "" if not u or u.startswith("⚪") else u.split()[0]


def _agree(league: str, r: Dict) -> str:
    if league == "SOCCER":
        return "—"
    try:
        import game_previews as GP
        return GP.agreement(r.get("_full") or {}, league) if r.get("_full") else "—"
    except Exception:                                           # noqa: BLE001
        return "—"


def _close_gap(league: str, day: str, recs: Optional[List[Dict]]) -> Dict[str, Dict]:
    """{game: candidate pick} for the NCAAMB close-gap rule (every game of the day, started or not)."""
    if league != "NCAAMB":
        return {}
    try:
        import candidate_rules as CR
        if recs is None:
            import model_store as MS
            try:                                                # Nov 30: only the day's games (picks() reads no more)
                since, until = MS.day_window(day)
                recs = MS.load_game_picks(league, since=since, until=until)
            except TypeError:
                recs = MS.load_game_picks(league)
        start = datetime.fromisoformat(day + "T05:00:00+00:00")
        return {c["game"]: c for c in CR.picks(recs, day, now=start)}
    except Exception:                                           # noqa: BLE001
        return {}


# Nov 24 (owner: "the Pick ... is what the model is suggesting based on a model and market reconciliation correct?
# This is different than Pick in the Game Lab"): three kinds of pick share the table, so each row says which it is.
MONEY = "Money pick (model + market)"     # Money Score: the books' no-vig chance plus the model's EARNED disagreement
LINE = "Line pick (model vs market)"      # the side of the spread / total the model's own number favors
CLOSE = "Close-gap pick"                  # NCAAMB: model and market within 2 points, the model's side (tracked)
WINNER = "Winner (model's favorite)"      # the team the model alone has winning; its chance is the model's


def board_rows(league: str, day: str, rows: Sequence[Dict], recs: Optional[List[Dict]] = None) -> List[Dict]:
    """Every game's bets as rows — the Line pick, the Money pick and the Winner (one row per distinct bet) — with the
    icons the boards use on the LEFT: 💰 Money pick (tested) · 🔒 / 🎟️ / 🎯 the line pick's Use tag · ✅ the model
    and the market agree (NCAAMB: the tracked close-gap pick). Sorted by start time."""
    import game_previews as GP
    cand = _close_gap(league, day, recs)
    out: List[Dict] = []
    for r in rows:
        full = r.get("_full") or {}
        agree = _agree(league, r)
        try:
            blow = GP.blowout(league, full) if full else "—"
        except Exception:                                       # noqa: BLE001 — a league the simulator doesn't know
            blow = "—"
        try:
            last = GP._last(league, full) if full else "—"
        except Exception:                                       # noqa: BLE001
            last = "—"
        cg = cand.get(r.get("game"))
        try:
            gap = GP.gap_text(full, league) if full else "—"
        except Exception:                                       # noqa: BLE001
            gap = "—"
        import todays_best as TB
        move = TB.move_cell(r)                                  # Nov 25 (owner): a short arrow, the detail further right
        seen = set()

        def add(market, pick, price, chance, icons, kind):
            key = str(pick).replace(" ML", "").replace(" moneyline", "").strip()
            if not pick or key in seen:
                return
            seen.add(key)
            ic = list(dict.fromkeys(i for i in icons if i))
            tested = any(i in ic for i in ("💰", "🔒", "🎟️", "🎯"))
            out.append({"League": r.get("league") or league, "Time": r.get("time") or "", "Game": r.get("game"),
                        "Bet?": GP.bet_label(r.get("league") or league) if tested else GP.BET_TRACK if kind == CLOSE or (
                            league == "NCAAMB" and "✅" in ic and kind != WINNER) else GP.BET_INFO,
                        GP.AGREE: agree, "Blowout risk": blow, GP.GAP: gap, "Spread move": move,
                        "Use": " ".join(ic), "Pick type": kind,
                        "Market": market, "Pick": pick, "Price": price, "Chance": chance,
                        "Last meetings": last, "Line move": TB.move_detail(r),
                        "_kick": (r.get("_rec") or {}).get("kickoff"), "_tested": tested})

        money_same = r.get("money_pick") and r.get("best") and r.get("money_pick") == r.get("best")
        if r.get("money") and r.get("money_pick") and not money_same:
            add(r.get("money_market") or "", r["money_pick"], r.get("money_price"), r.get("money_chance"), ["💰"],
                MONEY)
        import pick_gate as _PG                                 # Dec 2: no line pick under 1 pt or on a paused market
        if r.get("best") and (r.get("money") or _PG.line_pick_ok(r)):
            m = r.get("bet_market") or "Spread"
            add(m, r["best"], r.get("best_price"), r.get("best_chance"),
                [("💰" if r.get("money") and money_same else ""), ("🔒" if r.get("lock") else ""), _icon(r.get("use")),
                 ("✅" if m in ("Spread", "Moneyline") and agree.startswith("✅") else "")],
                MONEY if r.get("money") and money_same else LINE)
        if cg and cg["pick"] not in seen and not _PG.paused(league, "Spread"):
            add("Spread", cg["pick"], cg.get("price"), None, ["✅"], CLOSE)
        if r.get("winner"):
            add("Moneyline", f"{r['winner']} ML", r.get("price"), r.get("chance"),
                ["✅" if agree.startswith("✅") else ""], WINNER)
    import components as C
    return C.by_kickoff(out, lambda x: x.get("_kick") or x.get("Time"))


def plays(league: str, day: str, rows: Sequence[Dict], recs: Optional[List[Dict]] = None) -> List[Dict]:
    """The top section: only the rows carrying 💰, ✅ or a Use tag (🔒 / 🎟️ / 🎯), by start time."""
    keep = [r for r in board_rows(league, day, rows, recs)
            if any(i in r["Use"] for i in ("💰", "✅", "🔒", "🎟️", "🎯"))]
    # one ✅ per game: the spread pick, not also the moneyline
    out, games_ok = [], set()
    for r in keep:
        if r["Use"] == "✅" and r["Market"] == "Moneyline" and r["Game"] in games_ok:
            continue
        if "✅" in r["Use"]:
            games_ok.add(r["Game"])
        out.append(r)
    return out


def same_game(a: str, b: str) -> bool:
    """'Boston Celtics @ New York Knicks' vs 'BOS @ NYK' / 'Celtics @ Knicks': both teams' last words appear."""
    import re
    if not a or not b:
        return False
    a2, b2 = a.lower(), b.lower()
    if a2 == b2:
        return True
    teams = [t.strip() for t in re.split(r" @ | vs ", a2) if t.strip()]
    return len(teams) == 2 and all((t.split() or [""])[-1] in b2 for t in teams)


def gl_board(league: str, day: str, markets: Sequence[str], slot: str, game: str, slot_of=None) -> List[Dict]:
    """Best Bets' full board: the game-line rows for the selected 📏 markets, time slot and game."""
    import game_lines_table as GLT
    import pytz
    import sports
    want = {m.replace("📏 ", "") for m in markets if m in GL_MARKETS}
    if not want:
        return []
    today = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
    rows = [dict(r) for r in GLT._rows(league, day, day < today)]
    out = [r for r in board_rows(league, day, rows) if r["Market"] in want]
    if slot and slot != "All slate":
        so = slot_of or sports.slot_of
        out = [r for r in out if so(sports.game_dt(r.get("_kick"))) == slot]
    if game and not game.startswith("All games"):
        out = [r for r in out if same_game(r["Game"], game)]
    return out


ICON_KEY = ("🃏 Bet = a tested tag · 🧪 Tracking = the close-gap rule being tested forward · Info only = no tested "
            "edge.  \n**Pick type:** Money pick = the model's chance reconciled with the market (the books' chance plus only "
            "the part of the model's disagreement its record has earned) at a price that pays · Line pick = the side "
            "of the spread or total the model's own number favors against the market (the Game Lab's Pick) · Winner = "
            "the team the model alone has winning, at the model's own chance · Close-gap pick = the model's side when "
            "model and market are within 2 points. **Chance** follows the pick type.  \n**Use:** 💰 Money pick — the game-line rule that has returned money in testing (1 unit each) · 🔒 / 🎟️ / 🎯 "
            "a tested Use tag on the line pick · ✅ the model and the market agree (college basketball: the close-gap "
            "rule being tracked forward — information until it earns its tag).")


def coach_item(r: Dict) -> Dict:
    """A game-lines table row as the coach's game-line item (coach.ticket_check: a "_rec" marks a game line; its
    chance counts only for a tested pick)."""
    import game_previews as GP
    return {"sport": r.get("League"), "market": r.get("Market"), "bet_market": r.get("Market"), "pick": r.get("Pick"),
            "price": r.get("Price"), "best_chance": r.get("Chance"), "best_tested": bool(r.get("_tested")) or r.get("Bet?") == GP.BET_YES,
            "use": r.get("Use") or "", "_rec": {"kickoff": r.get("_kick")}}


def show_table(rows: Sequence[Dict], key: Optional[str] = None, day: Optional[str] = None) -> None:
    """The game-lines table. Nov 29 (owner: "there is no way to get to the game card from here"): with a `key`, tapping
    a row opens that game's card."""
    import pandas as pd
    import streamlit as st
    df = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in rows])
    try:                                                        # Nov 29 (owner): My Coach's call on each game line
        import log_ui as LU
        from datetime import datetime as _dt
        import pytz as _pz
        g = LU.coach_grader(day or _dt.now(_pz.timezone("US/Eastern")).strftime("%Y-%m-%d"))
        if g and len(df) and "Bet?" in df.columns:
            df.insert(list(df.columns).index("Bet?") + 1, "Coach", [g(coach_item(r)) for r in rows])
    except Exception:                                           # noqa: BLE001
        pass
    cfg = {"Price": st.column_config.NumberColumn(format="%+d"),
           "Chance": st.column_config.NumberColumn(format="percent")}
    if key:
        try:
            import card_links as CL
            items = [dict(r, date=day or r.get("date")) for r in rows]
            CL.table(df, key, items, CL.open_game(lambda r: r.get("League") or r.get("sport")),
                     caption="Tick the box at the left of a row to open its game card.", hide_index=True, width="stretch", column_config=cfg)
            return
        except Exception:                                       # noqa: BLE001 -- the plain table below
            pass
    _cl.auto_table(df, hide_index=True, width="stretch", column_config=cfg)


def render(league: str, date_str: str, board_plays: Sequence[Dict]) -> None:
    """The section at the top of Best Bets for a college sport."""
    import pandas as pd
    import pytz
    import streamlit as st
    import components as C
    import game_lines_table as GLT
    if league not in COLLEGE:
        return
    today = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
    try:
        rows = [dict(r) for r in GLT._rows(league, date_str, date_str < today)]
    except Exception:                                           # noqa: BLE001
        rows = []
    C.section_header("📏", "Game-line plays — where the college edge is")
    st.caption(prop_supply(board_plays, len(rows)))
    _up, _gone = GLT.started_section(rows, f"cl_{league}", date_str < today)   # Nov 24 (owner): started set aside
    pl = plays(league, date_str, _up)
    if pl:
        import game_previews as _GPc
        _ck = _GPc.bet_filter(f"cl_bet_{league}")               # Nov 24 (owner): filter buttons
        pl = [r for r in pl if r["Bet?"] in _ck]
    if pl:
        show_table(pl, key=f"cl_tbl_{league}", day=date_str)
        cand = ""
        if league == "NCAAMB":
            try:
                import candidate_rules as CR
                cand = CR.status_line(league, date_str)
            except Exception:                                   # noqa: BLE001
                cand = ""
        st.caption(ICON_KEY + ("  \n" + cand if cand else ""))
    else:
        st.caption("No 💰 or ✅ game lines for this date yet — the full board below has every game.")
    GLT.show_started(_gone)
    with st.expander(f"🧾 Full game board ({len(rows)} games) — tick any line to log it", expanded=False):
        GLT.render(rows, f"bb_glt_{league}", date_str, past=date_str < today)
    st.divider()


# ---------------------------------------------------------------------------------------------------------------------
# Nov 24 (owner): "NCAAMB, NCAA Football, Soccer, and International hoops should reflect game lines on the Today page
# since player props are not readily available and are not what I typically bet on for these game types."
LINE_SPORTS_TODAY = ("NCAAMB", "NCAAF", "SOCCER", "INTL")
_RANK = {"🃏 Bet": 0, "🧪 Tracking": 1}


def _soccer(day: str, rows=None, flags=None) -> List[Dict]:
    import game_previews as GP
    import todays_best as TB
    if rows is None:
        try:
            rows = TB.soccer_rows(day)
        except Exception:                                       # noqa: BLE001
            rows = []
    if flags is None:
        try:
            flags = TB.soccer_flags(day)
        except Exception:                                       # noqa: BLE001
            flags = []
    out = []
    for f in flags:
        out.append({"League": f.get("league"), "Time": f.get("time") or "", "Game": f.get("game"), "Bet?": GP.BET_TRACK,
                    "Use": "📈", "Pick type": "Price above the sharp line", "Market": f.get("market") or "",
                    "Pick": f.get("pick"), "Price": f.get("price"), "Chance": f.get("chance"),
                    "_ev": f.get("ev"), "_kick": (f.get("_rec") or {}).get("kickoff")})
    for r in rows:
        out.append({"League": r.get("league"), "Time": r.get("time") or "", "Game": r.get("game"), "Bet?": GP.BET_INFO,
                    "Use": "",
                    "Pick type": "Model's most likely result", "Market": "Moneyline (3-way)",
                    "Pick": r.get("winner"), "Price": r.get("price"), "Chance": r.get("chance"),
                    "_ev": None, "_kick": (r.get("_rec") or {}).get("kickoff")})
    import components as C
    return C.by_kickoff(out, lambda x: x.get("_kick") or x.get("Time"))


def today_rows(sport: str, day: str, win_rows: Sequence[Dict]) -> List[Dict]:
    """Every game line for one of the game-line sports, with Bet? / Use / Pick type, by start time."""
    if sport == "SOCCER":
        return _soccer(day)
    rows = [r for r in win_rows or [] if r.get("sport") == sport]
    out = board_rows(sport, day, rows)
    moving = {r.get("game"): r.get("spread_move_why") for r in rows if r.get("spread_move") == "📈 our way"}
    for o in out:
        if moving.get(o["Game"]) and o["Market"] == "Spread":
            o["Use"] = (o["Use"] + " 📈").strip()
            o["_move"] = moving[o["Game"]]
    return out


def today_cards(rows: Sequence[Dict], n: int = 4, now=None) -> List[Dict]:
    """The sport's row on the Today page: 🃏 Bet first, then 🧪 Tracking, then spreads moving our way, then the
    strongest Info-only reads -- one card per game, in the Today page's card shape. `now` (Nov 30, pro-desk test: soccer
    cards from matches already under way): games that have started are left out of the cards."""
    if now is not None:
        import components as C
        def _started(r):
            k = C._kick_dt(r.get("_kick") or r.get("Time"))
            return k is not None and k <= now
        rows = [r for r in rows if not _started(r)]
    def rank(r):                                                # info-only: a line pick before a favorite's moneyline
        return (_RANK.get(r["Bet?"], 2 if r.get("_move") else 3), r.get("Pick type") == WINNER,
                -(r.get("Chance") or 0))
    out, games = [], set()
    for r in sorted(rows, key=rank):
        if r["Game"] in games:
            continue
        games.add(r["Game"])
        pr = r.get("Price")
        try:
            price = f"{float(pr):+.0f}" if pr is not None else "—"
        except (TypeError, ValueError):
            price = str(pr)
        basis = " · ".join(x for x in (r.get("Pick type"), r.get("Use"),
                                       ("spread " + r["_move"]) if r.get("_move") else "") if x)
        out.append({"pick": r["Pick"], "chance": r.get("Chance"), "lock": "🔒" in (r.get("Use") or ""),
                    "money": "💰" in (r.get("Use") or ""), "move": "", "price": price, "game": r["Game"] or "",
                    "time": r.get("Time") or "", "record": "", "basis": basis, "bet": r["Bet?"], "kind": "Line"})
        if len(out) >= n:
            break
    return out
