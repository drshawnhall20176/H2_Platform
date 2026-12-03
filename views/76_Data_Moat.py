"""
Data Moat (Dec 1, owner: industry item 7) -- what H2 owns that can't be rebuilt, and the files it could license.
Owner Office only. Rules: data_moat.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import components as C
import data_moat as DM

C.base_css()
C.page_header("🏰", "Data moat", "What H2 owns that nobody can rebuild — and what it could sell")
st.caption("Timestamped data can't be recreated after the fact: a line from 2 PM last Tuesday is gone unless someone "
           "kept it. That's why the data companies sell access, not picks. These are H2's sets, counted, and the two "
           "files a buyer (a media company, a capper, a book's trading desk) would ask for first.")
ET = pytz.timezone("US/Eastern")
_today = datetime.now(ET).date()

if st.button("📊 Count the sets", key="dm_count", help="Counts every table — a few seconds."):
    st.session_state["dm_go"] = True
if st.session_state.get("dm_go"):
    @st.cache_data(ttl=6 * 3600, show_spinner="Counting…")
    def _inv(d):
        return DM.inventory()

    inv = _inv(_today.isoformat())
    if not inv:
        st.info("The store isn't reachable from here.")
    else:
        df = pd.DataFrame(inv)
        tot = df.groupby("set").agg(rows=("rows", "sum"), first=("first", "min"), last=("last", "max")).reset_index()
        tot["what"] = tot["set"].map(lambda s: DM.DESCRIBE.get(s, "Each pick as first shown, graded, against the close"))
        C.kpi_row([{"icon": "🗄️", "value": f"{int(df['rows'].sum()):,}", "label": "Rows kept"},
                   {"icon": "📚", "value": str(len(tot)), "label": "Data sets"},
                   {"icon": "📅", "value": str(min(x for x in df["first"] if x) if any(df["first"]) else "—"),
                    "label": "Oldest"}])
        _cl.auto_table(tot[["set", "what", "rows", "first", "last"]].rename(columns=str.title), hide_index=True,
                     width="stretch")
        with st.expander("By sport"):
            _cl.auto_table(df[["set", "sport", "rows", "first", "last"]].rename(columns=str.title), hide_index=True,
                         width="stretch")

st.markdown("#### 📦 Licensable files")
a, b = st.columns(2)
start = a.date_input("From", value=_today - timedelta(days=30), key="dm_from")
end = b.date_input("To", value=_today - timedelta(days=1), key="dm_to")
c1, c2 = st.columns(2)
if c1.button("Build: shown picks vs the close", key="dm_b1"):
    rows = DM.shown_picks(start, end)
    st.session_state["dm_f1"] = pd.DataFrame(rows).to_csv(index=False) if rows else None
if st.session_state.get("dm_f1"):
    c1.download_button("⬇️ shown_picks.csv", st.session_state["dm_f1"], file_name="h2_shown_picks.csv",
                       mime="text/csv", key="dm_d1")
c1.caption("Every pick as first shown, with the time, price, result and the close. The file that proves (or "
           "disproves) a record — what a serious buyer audits first.")
if c2.button("Build: H2's numbers", key="dm_b2"):
    rows = DM.h2_numbers(start, end)
    st.session_state["dm_f2"] = pd.DataFrame(rows).to_csv(index=False) if rows else None
if st.session_state.get("dm_f2"):
    c2.download_button("⬇️ h2_numbers.csv", st.session_state["dm_f2"], file_name="h2_numbers.csv", mime="text/csv",
                       key="dm_d2")
c2.caption("H2's own line on each prop, timestamped, and whether the market moved to it. Starts Dec 1, 2026.")
st.caption("Both files are built from the saved ledgers only (no odds credits). Neither includes anything from your "
           "Bet Log.")
