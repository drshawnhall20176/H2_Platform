"""
H2 Line (Dec 1, owner: industry item 2) -- H2's own number on every prop it has a view on, timestamped, and how often
the market moved to it. Owner Office only. Rules: h2_line.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import components as C
import h2_line as HL
import pick_ledger as PL

C.base_css()
C.page_header("📐", "H2's number", "Our line before the market settles — and whether the market moves to it")
st.caption("The first time a board build sees a prop, H2's number (the model's projection) is kept with the book's "
           "line and the time. After the game the morning job checks the last pre-game line: ➡️ **toward** = the market "
           "moved in the direction of H2's number, ⬅️ **away** = the other way, ⏸ **held**. **Beat the move** is "
           "toward ÷ (toward + away): 50% is a coin; holding 55%+ over hundreds of props is what originators are paid "
           f"for. Props where H2's number is within {HL.MIN_GAP:g} of the line are left out (no view on direction).")
ET = pytz.timezone("US/Eastern")
_today = datetime.now(ET).date()

tab1, tab2 = st.tabs(["📋 Today's sheet", "📈 Beat the move"])
with tab1:
    sp = st.pills("Sport", list(HL.SPORTS), default="NBA", key="h2l_sport") or "NBA"

    @st.cache_data(ttl=300, show_spinner=False)
    def _sheet(s, d):
        return PL.rows(HL.KIND, s, d)

    rows = _sheet(sp, _today.isoformat())
    if not rows:
        st.info("No numbers kept yet today for this sport — they're saved when the day's board is first built "
                "(usually once the books post lines).")
    else:
        df = pd.DataFrame([{"Player": r.get("player"), "Market": r.get("market"), "Book line": r.get("line"),
                            "H2's number": r.get("projection"),
                            "Gap": round(float(r["projection"]) - float(r["line"]), 1),
                            "H2 says": r.get("side"), "Game": r.get("game"), "Time": r.get("time"),
                            "Kept at (UTC)": str(r.get("first_seen") or "")[11:16]} for r in rows])
        df = df.reindex(df["Gap"].abs().sort_values(ascending=False).index)
        _cl.auto_table(df, hide_index=True, width="stretch", column_config={
            "Gap": st.column_config.NumberColumn(format="%+.1f", help="H2's number minus the book's line")})
        st.caption(f"{len(rows)} props with a view. The biggest gaps are where H2 disagrees most with the book — "
                   "the ones to watch move.")
with tab2:
    days = st.select_slider("Window", options=[7, 14, 30, 60], value=30, key="h2l_days",
                            format_func=lambda d: f"last {d} days")

    @st.cache_data(ttl=3600, show_spinner="Reading the kept numbers…")
    def _graded(d, n):
        end = date.fromisoformat(d) - timedelta(days=1)
        return HL.rows_between(end - timedelta(days=n - 1), end)

    g = _graded(_today.isoformat(), days)
    sc = HL.score(g)
    if not sc["toward"] + sc["away"]:
        st.info("No graded numbers yet — the first day's are checked against the close the next morning.")
    else:
        C.kpi_row([{"icon": "🎯", "value": f"{sc['beat']:.1%}", "label": "Beat the move"},
                   {"icon": "➡️", "value": f"{sc['toward']:,}", "label": "Moved toward H2"},
                   {"icon": "⬅️", "value": f"{sc['away']:,}", "label": "Moved away"},
                   {"icon": "📏", "value": f"{sc['closed']:.0%}" if sc["closed"] is not None else "—",
                    "label": "Gap closed (moved lines)"}])
        bm = HL.by_market(g)
        _cl.auto_table(pd.DataFrame([{"Sport": r["sport"], "Market": r["market"], "Toward": r["toward"],
                                    "Away": r["away"], "Held": r["held"], "Beat the move": r["beat"],
                                    "Gap closed": r["closed"]} for r in bm]), hide_index=True, width="stretch",
                     column_config={"Beat the move": st.column_config.NumberColumn(format="percent"),
                                    "Gap closed": st.column_config.NumberColumn(format="percent")})
        st.caption("A market where the line keeps moving toward H2's number is one where H2 is early and right — the "
                   "proof that compounds. One that moves away is where the books know something the model doesn't.")
