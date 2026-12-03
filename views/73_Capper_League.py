"""
Capper League (Dec 1, owner: industry item 5) -- the people who pick for H2, scored the way the model is. Owner Office
only. Rules: league.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
import league as LG

C.base_css()
C.page_header("🏆", "Capper league", "Deezy, the analysts and the best members — scored the same way as the model")
st.caption("Enter a capper's pick from tonight's board before the game starts: the side and price he took. It's locked "
           "the moment it's saved (no edits, no late entries) and graded by the same morning job as the model's "
           "picks: one unit a pick at his price, and whether it **beat the closing line** — the ranking that sorts "
           "skill from luck fastest. H2's own lists sit in the table as the benchmark.")
ET = pytz.timezone("US/Eastern")
_now = datetime.now(ET)
_day = _now.date().isoformat()

tab1, tab2 = st.tabs(["📊 Standings", "✍️ Enter a pick"])
with tab1:
    days = st.select_slider("Window", options=[7, 14, 30, 60, 90], value=30, key="lg_days",
                            format_func=lambda d: f"last {d} days")

    @st.cache_data(ttl=1800, show_spinner="Scoring the league…")
    def _stand(d, n):
        return LG.standings(_now.date(), n)

    rows = _stand(_day, days)
    if not rows:
        st.info("No graded picks yet. Add a capper and his picks in the next tab; they're graded the morning after.")
    else:
        _cl.auto_table(pd.DataFrame([{"Capper": r["name"], "Who": r["kind"], "Record": f"{r['w']}–{r['l']}",
                                    "Units": round(r["units"], 1), "Return": r["roi"], "Beat the close": r["beat"],
                                    "Closes that moved": r["moved"]} for r in rows]), hide_index=True, width="stretch",
                     column_config={"Return": st.column_config.NumberColumn(format="percent"),
                                    "Beat the close": st.column_config.NumberColumn(format="percent")})
        st.caption("Sorted by beat-the-close, then units. Under ~100 picks, a record says little; a capper who beats "
                   "the close 55%+ over a real sample is the one to give a bigger chair.")
with tab2:
    names = LG.cappers()
    c1, c2 = st.columns([2, 1])
    new = c2.text_input("Add a capper", key="lg_new", placeholder="Name")
    if c2.button("Add", key="lg_add") and new.strip():
        if LG.add_capper(new):
            st.rerun()
        st.error("Couldn't save (database not reachable).")
    if not names:
        st.info("Add your first capper to start entering picks.")
        st.stop()
    who = c1.selectbox("Capper", names, key="lg_who")
    sport = st.pills("Sport", ["NBA", "NHL", "NFL", "NCAAF", "NCAAMB"], default="NBA", key="lg_sport") or "NBA"

    @st.cache_data(ttl=300, show_spinner=False)
    def _reads(s, d):
        import todays_best as TB
        return TB.load_reads(s, d)

    reads = [r for r in _reads(sport, _day) if r.get("player") and r.get("line") is not None]
    if not reads:
        st.info("No props on tonight's board for this sport yet.")
    else:
        labels = {f"{r['player']} · {r['market']} {r['line']:g} · {r.get('game') or ''} {r.get('time') or ''}": r
                  for r in reads}
        pick = st.selectbox("Prop", sorted(labels), key="lg_prop")
        a, b, c = st.columns(3)
        side = a.segmented_control("Side", ["Over", "Under"], default="Over", key="lg_side")
        line = b.number_input("Line he took", value=float(labels[pick]["line"]), step=0.5, key="lg_line")
        price = c.number_input("Price he took", value=-110, step=5, key="lg_price")
        if st.button("Lock this pick", key="lg_save", type="primary"):
            res = LG.add_pick(who, _day, labels[pick], side, price, line)
            msg = {"ok": ("success", "Locked."), "dupe": ("info", "He already has this pick today."),
                   "started": ("error", "That game has started — picks lock before kickoff."),
                   "bad": ("error", "Check the side and price (American odds, like -110 or +150).")}[res]
            getattr(st, msg[0])(msg[1])
    mine = LG.picks(who, _day)
    if mine:
        st.markdown(f"**{who}'s picks today**")
        _cl.auto_table(pd.DataFrame([{"Pick": r.get("pick"), "Price": r.get("price"), "Game": r.get("game"),
                                    "Locked (UTC)": str(r.get("first_seen") or "")[11:16]} for r in mine]),
                     hide_index=True, width="stretch")
