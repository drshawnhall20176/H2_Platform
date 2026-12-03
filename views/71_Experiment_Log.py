"""
Experiment Log (Dec 1, owner: industry item 6) -- every model and rule change, dated, and the record before and after
it. Owner Office only. Rules: experiments.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import components as C
import experiments as EX

C.base_css()
C.page_header("🧪", "Experiment log", "Every change to the model and its rules — and what happened after")
st.caption("Rule versions, approved tunings and calibrations, switch-offs, your pauses and your own notes, newest first. "
           f"Pick one to compare the shown picks' record in the {EX.DAYS} days before and after it (its sport, and its "
           "market when it names one; one unit a pick at the shown price, and the close). The ledgers start Nov 21, so "
           "older changes have no 'before'.")
ET = pytz.timezone("US/Eastern")
_today = datetime.now(ET).date()

with st.expander("✍️ Log a change by hand"):
    c1, c2, c3 = st.columns([1, 1, 1])
    d = c1.date_input("Day", value=_today, key="ex_day")
    sp = c2.selectbox("Sport", ["", "NBA", "NHL", "NFL", "NCAAF", "NCAAMB", "TENNIS", "SOCCER"], key="ex_sport")
    mk = c3.text_input("Market (optional)", key="ex_mkt", placeholder="e.g. Rebounds")
    what = st.text_input("What changed", key="ex_what", placeholder="e.g. Raised the NBA Rebounds bar to 55%")
    if st.button("Add to the log", key="ex_add", type="primary"):
        if EX.add_note(d.isoformat(), what, sp, mk.strip()):
            st.success("Logged.")
            st.cache_data.clear()
        else:
            st.error("Write what changed (and check the database is reachable).")


@st.cache_data(ttl=1800, show_spinner=False)
def _entries():
    return EX.entries()


rows = _entries()
if not rows:
    st.info("No changes recorded yet.")
    st.stop()
src = sorted({e["source"] for e in rows})
pick = st.pills("Show", ["All"] + src, default="All", key="ex_src") or "All"
show = [e for e in rows if pick == "All" or e["source"] == pick]
_cl.auto_table(pd.DataFrame([{"Day": e["day"], "Source": e["source"], "Sport": e["sport"] or "All",
                            "Market": e["market"] or "All", "What": e["what"]} for e in show]),
             hide_index=True, width="stretch")

st.markdown("#### Before and after")
labels = [f"{e['day']} · {e['source']} · {e['sport'] or 'All'} {e['market'] or ''} — {e['what'][:70]}" for e in show]
if labels:
    i = st.selectbox("Change", range(len(labels)), format_func=lambda k: labels[k], key="ex_pick")

    @st.cache_data(ttl=3600, show_spinner="Reading the shown picks' records…")
    def _rows(d):
        import market_guide as MG
        return MG._rows(date.fromisoformat(d), 90, None)

    if st.button("Compare", key="ex_go"):
        import lanes as LA
        imp = EX.impact(show[i], _rows(_today.isoformat()))
        a, b = st.columns(2)
        a.markdown(f"**{EX.DAYS} days before**  \n{LA.record_text(imp['before'])}")
        b.markdown(f"**{EX.DAYS} days after (so far)**  \n{LA.record_text(imp['after'])}")
        st.caption("Small samples swing hard — read the closing-line rate before the win–loss.")
