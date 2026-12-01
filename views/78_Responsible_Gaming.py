"""
Responsible Gaming & Compliance (Dec 1, owner: industry item 9). Owner Office only. Rules: rg.py.
"""
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
import rg as RG

C.base_css()
C.page_header("🤝", "Responsible gaming", "What a sportsbook, an affiliate or an investor checks before anything else")
st.caption("A checklist of what's in place, the members' footer switch and the helpline every page quotes. Items the "
           "site can check for itself are ticked automatically; tick the rest when they're done and note how. This "
           "isn't legal advice — have a lawyer review terms and state rules before you take payments or partner "
           "with a book.")
s = RG.settings()

st.markdown("#### 📋 Checklist")
rows = RG.checklist(s)
done = sum(r["done"] for r in rows)
st.progress(done / len(rows), text=f"{done} of {len(rows)} in place")
df = pd.DataFrame([{"Done": r["done"], "Item": r["item"], "How / note": r["note"],
                    "Checked by": "the site" if r["auto"] else "you", "_key": r["key"], "_auto": r["auto"]} for r in rows])
ed = st.data_editor(df, hide_index=True, width="stretch", key="rg_ed", disabled=["Item", "Checked by"],
                    column_order=["Done", "Item", "How / note", "Checked by"])

st.markdown("#### 🦶 Members' footer")
footer = st.toggle("Show the responsible-gaming line at the bottom of every members' page",
                   value=bool(s.get("footer_on")), key="rg_footer")
hl = st.text_input("Helpline", value=RG.helpline(s), key="rg_hl",
                   help="NCPG's National Problem Gambling Helpline is 1-800-MY-RESET (1-800-697-3738); "
                        "1-800-522-4700 also stays active.")
st.caption("Preview: " + RG.line(dict(s, helpline=hl)))

if st.button("💾 Save", key="rg_save", type="primary"):
    new = dict(s, footer_on=bool(footer), helpline=hl.strip() or RG.HELPLINE,
               marks={r["_key"]: bool(r["Done"]) for r in ed.to_dict("records") if not r["_auto"]},
               notes={r["_key"]: r["How / note"] for r in ed.to_dict("records") if r["How / note"]},
               updated=datetime.now(pytz.utc).isoformat(timespec="seconds"))
    import model_store as MS
    if MS.save_setting(RG.KEY, new):
        st.success("Saved. The footer change shows on the members' site within 10 minutes.")
    else:
        st.error("Couldn't save (database not reachable).")

st.markdown("#### 🔗 Sources")
st.markdown("- [NCPG: 1-800-MY-RESET, the National Problem Gambling Helpline]"
            "(https://www.ncpgambling.org/1-800-my-reset-national-problem-gambling-helpline-faq/)\n"
            "- [NCPG: help and treatment](https://ncpgambling.org/help-treatment/national-helpline-1-800-522-4700/)")
