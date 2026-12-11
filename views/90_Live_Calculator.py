"""
Live Calculator (Dec 11, owner: "the issue still remains how to check leagues that are not supported ... lets do it").
Owner Office only. The Live Games page's in-game math (live_model.project) on numbers typed in, for leagues with no
data feed: the pre-game spread and total, the score, period and clock, and the books' live lines. Tracking only --
these leagues aren't backtested; logged bets are tagged "live-calc" so their record can be judged first.
Dec 11 (owner: "at least 5 games ... preload the game data"): five game tabs; each game's pre-game half is saved as
it's typed (live_calc.save_slot), so a slate loaded before tip-off survives a reload. Logic and tests: live_calc.py.
"""
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
import live_calc as LC

C.base_css()
C.page_header("🧮", "Live Calculator",
              "For live games the platform has no feed for: type in the pre-game line and the score, get the projected "
              "final, the fair live spread and total, and the edge on each live line.")
st.info("**Tracking only.** Same math as the Live Games page — the pre-game line plus the score so far, with the rest "
        "of the game played at the pre-game rate — but these leagues haven't been backtested. Bets you log here are "
        "tagged *live-calc* so their record can be judged before members see this. **Settle them yourself** in the "
        "Bet Log after the game (there's no feed to grade them).")

DAY = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
SAVED = LC.load_slots(DAY)


def _k(i: int, name: str) -> str:
    return f"lc{i}_{name}"


for _i in range(LC.SLOTS):                                      # today's saved pre-game halves, once per session
    for _f in LC.PRE_FIELDS:
        _v = (SAVED.get(str(_i)) or {}).get(_f)
        if _k(_i, _f) not in st.session_state and _v not in (None, ""):
            st.session_state[_k(_i, _f)] = _v


def _save(i: int) -> None:
    LC.save_slot(DAY, i, {f: st.session_state.get(_k(i, f)) for f in LC.PRE_FIELDS})


def _clear(i: int) -> None:
    for key in [k for k in st.session_state if str(k).startswith(f"lc{i}_")]:
        del st.session_state[key]
    LC.save_slot(DAY, i, None)


def game(i: int) -> None:
    k = lambda n: _k(i, n)                                      # noqa: E731
    on = dict(on_change=_save, args=(i,))
    fmt = st.radio("Game format", list(LC.FORMATS), horizontal=True, key=k("fmt"), **on)
    c1, c2 = st.columns(2)
    away = c1.text_input("Away team", key=k("away"), placeholder="e.g. Besiktas", **on)
    home = c2.text_input("Home team", key=k("home"), placeholder="e.g. BC Dubai", **on)

    st.markdown("**Pre-game line** — the model's starting point. Note it before tip-off; once a game is live most "
                "books stop showing it. Saved as you type.")
    p1, p2 = st.columns(2)
    pre_spread = p1.number_input("Pre-game spread (home side)", value=None, step=0.5, format="%g",
                                 key=k("pre_spread"), placeholder="-7.5", **on,
                                 help="The home team's line before tip-off: minus = home favored (−7.5), plus = home "
                                      "the underdog (+3.5).")
    pre_total = p2.number_input("Pre-game total", value=None, step=0.5, format="%g", key=k("pre_total"),
                                placeholder="171.5", **on)

    st.markdown("**Right now**")
    s1, s2, s3, s4 = st.columns(4)
    away_score = s1.number_input("Away score", value=None, min_value=0, step=1, key=k("away_score"),
                                 placeholder="22")
    home_score = s2.number_input("Home score", value=None, min_value=0, step=1, key=k("home_score"),
                                 placeholder="34")
    period = s3.number_input("Quarter / half", value=None, min_value=1, max_value=8, step=1, key=k("period"),
                             placeholder="2", help="Overtime: the next number (5 = first OT in a 4-quarter game).")
    clock = s4.text_input("Clock left (mm:ss)", key=k("clock"), placeholder="6:22")

    with st.expander("📈 The books' live lines (optional — for the edge on each bet)", expanded=True):
        l1, l2, l3 = st.columns(3)
        live_spread = l1.number_input("Live spread (home side)", value=None, step=0.5, format="%g", key=k("ls"),
                                      placeholder="-13.5")
        hs_price = l2.number_input("Home spread price", value=None, step=5, key=k("hsp"), placeholder="-120")
        as_price = l3.number_input("Away spread price", value=None, step=5, key=k("asp"), placeholder="-110")
        t1, t2, t3 = st.columns(3)
        live_total = t1.number_input("Live total", value=None, step=0.5, format="%g", key=k("lt"),
                                     placeholder="170.5")
        o_price = t2.number_input("Over price", value=None, step=5, key=k("op"), placeholder="-111")
        u_price = t3.number_input("Under price", value=None, step=5, key=k("up"), placeholder="-120")
        m1, m2, _m3 = st.columns(3)
        h_ml = m1.number_input("Home moneyline", value=None, step=5, key=k("hml"), placeholder="-1300")
        a_ml = m2.number_input("Away moneyline", value=None, step=5, key=k("aml"), placeholder="700")
    st.button("🗑️ Clear this game", key=k("clear"), on_click=_clear, args=(i,),
              help="Empties this tab and its saved pre-game line, ready for the next game.")

    clock_left = LC.clock_minutes(clock)
    need = [n for n, v in (("home and away teams", home and away), ("pre-game spread", pre_spread is not None),
                           ("pre-game total", pre_total is not None), ("both scores", away_score is not None
                                                                      and home_score is not None),
                           ("quarter / half", period is not None), ("clock (mm:ss)", clock_left is not None)) if not v]
    if need:
        st.caption("Fill in: " + ", ".join(need) + ".")
        return

    rd = LC.read(fmt, pre_spread, pre_total, away_score, home_score, period, clock_left)
    h = LC.headline(rd, home, away)
    lead, other = (home, away) if h["home_final"] >= h["away_final"] else (away, home)
    fav = home if h["fair_spread"] <= 0 else away
    C.kpi_row([
        {"icon": "🏁", "value": f"{max(h['home_final'], h['away_final']):.0f}–{min(h['home_final'], h['away_final']):.0f}",
         "label": f"PROJECTED FINAL · {lead} over {other}"},
        {"icon": "📐", "value": f"{-abs(h['fair_spread']):g}", "label": f"FAIR LIVE SPREAD · {fav}"
         + ("" if live_spread is None else f" · book {home if live_spread <= 0 else away} {-abs(live_spread):g}")},
        {"icon": "🔢", "value": f"{h['fair_total']:g}", "label": "FAIR LIVE TOTAL"
         + ("" if live_total is None else f" · book {live_total:g}")},
        {"icon": "⚖️", "value": f"{max(h['win_home'], 1 - h['win_home']):.0%}",
         "label": f"WIN CHANCE · {h['leader']}"},
    ])
    st.caption(f"Pre-game: {home} {pre_spread:+g}, total {pre_total:g} · {h['minutes_left']:.1f} min left.")
    warn = LC.gap_warning(h, live_spread, live_total)
    if warn:
        st.warning(warn)

    rows = LC.bets(rd, home, away, live_spread, hs_price, as_price, live_total, o_price, u_price, h_ml, a_ml)
    if not rows:
        st.caption("Type the books' live lines and prices above to see the edge on each bet.")
        return
    st.markdown("**The live lines, checked**")
    df = pd.DataFrame([{"Log": False, "Signal": b["signal"], "Bet": b["bet"], "Price": b["price"],
                        "Model chance": b["chance"], "Edge per $1": b["edge"]} for b in rows])
    ed = st.data_editor(df, hide_index=True, width="stretch", key=k("table"),
                        disabled=["Signal", "Bet", "Price", "Model chance", "Edge per $1"],
                        column_config={"Log": st.column_config.CheckboxColumn("Log", help="Tick to log this bet"),
                                       "Price": st.column_config.NumberColumn(format="%+d"),
                                       "Model chance": st.column_config.NumberColumn(format="percent"),
                                       "Edge per $1": st.column_config.NumberColumn(format="%+.2f")})
    st.caption("Edge per $1 = the model's chance × the payout − 1. 🟢 Worth a look clears the Live Games page's bar. "
               "Live prices move in seconds — log the price you actually got.")

    picked = [rows[j] for j, v in enumerate(ed["Log"].tolist()) if v]
    if not picked:
        return
    st.markdown(f"**📝 Log {len(picked)} bet{'s' if len(picked) != 1 else ''}**")
    f1, f2, f3, f4 = st.columns(4)
    stake = f1.number_input("Stake ($)", value=1.0, min_value=0.0, step=0.5, key=k("stake"))
    got = {j: f2.number_input(f"Price you got · {b['bet']}", value=int(b["price"]), step=5, key=k(f"got_{b['bet']}"))
           for j, b in enumerate(picked)}
    from odds_api import ALL_BOOKS as US_BOOKS   # the Bet Log's own list (incl. Bet365, pick'em apps)
    keys = list(US_BOOKS)
    book = f3.selectbox("Book", keys, index=keys.index("draftkings") if "draftkings" in keys else 0,
                        format_func=lambda x: US_BOOKS.get(x, x), key=k("book"))
    real = f4.toggle("Real money", value=True, key=k("real"))
    if st.button("📝 Log to Bet Log", type="primary", key=k("go")):
        import betlog as B
        state = f"{away} {away_score}–{home} {home_score}, P{period} {clock} · pre {pre_spread:+g}/{pre_total:g}"
        ids = []
        for j, b in enumerate(picked):
            try:
                ids.append(B.add_bet(**LC.bet_fields(dict(b, price=got[j]), home, away, DAY, stake, real, book, fmt,
                                                     state)))
            except Exception as exc:                            # noqa: BLE001
                st.error(f"Couldn't log {b['bet']}: {type(exc).__name__}: {exc}")
        if ids:
            st.success(f"Logged {len(ids)} bet{'s' if len(ids) != 1 else ''} under INTL, tagged live-calc. Settle "
                       "them in the Bet Log after the game.")


labels = [LC.tab_label(i, st.session_state.get(_k(i, "away")), st.session_state.get(_k(i, "home")))
          for i in range(LC.SLOTS)]
st.caption("Load up to five games before tip-off — teams and pre-game lines save as you type. Each tab is its own "
           "calculator; clear a tab when its game is over.")
for _i, _tab in enumerate(st.tabs(labels)):
    with _tab:
        game(_i)
