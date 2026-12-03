"""
Market Guide (Dec 1, owner: industry item 4) -- play / watch / pass by sport and market. Rules: market_guide.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
import market_guide as MG

C.base_css()
C.page_header("🧭", "Play / watch / pass", "Which markets have earned a bet — sport by sport, from what the boards showed")
st.caption(f"Every pick the boards showed in the last {MG.WINDOW} days, at the price it first showed, one unit each, "
           f"and whether it beat the closing price. **{MG.PLAY}**: {MG.PLAY_N}+ picks, a winning return and the close "
           f"beaten {MG.PLAY_CLV:.0%}+ of the times it moved. **{MG.PASS}**: {MG.PASS_N}+ picks at {MG.PASS_ROI:.0%} or "
           f"worse, {MG.SEVERE_N}+ at {MG.SEVERE_ROI:.0%} or worse, or switched off by its record. **{MG.WATCH}**: not enough picks yet, or a record that hasn't "
           "settled. Long shots have their own tiers on Long shots.")
_today = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()


@st.cache_data(ttl=3600, show_spinner="Reading the boards' records…")
def _guide(d):
    def _off(sp, mk):
        import shutoff as SO
        return SO.is_off(sp, mk, "money")
    return MG.guide(date.fromisoformat(d), is_off=_off)


rows = _guide(_today)
if not rows:
    st.info("No graded picks in the window yet.")
    st.stop()
sports = sorted({r["sport"] for r in rows})
pick = st.pills("Sport", ["All"] + sports, default="All", key="mg_sport") or "All"
show = [r for r in rows if pick == "All" or r["sport"] == pick]
_cl.auto_table(pd.DataFrame([{
    "Status": r["status"], "Sport": r["sport"], "Market": r["market"], "Record": f"{r['w']}–{r['l']}",
    "Units": round(r["units"], 1), "Return": r["roi"],
    "Beat the close": (r["beat"] / r["moved"]) if r["moved"] else None, "Picks": r["n"]} for r in show]),
    hide_index=True, width="stretch", column_config={
        "Return": st.column_config.NumberColumn(format="percent"),
        "Beat the close": st.column_config.NumberColumn(format="percent", help="Of the picks whose price or line "
                                                        "moved before the game, how many moved our way")})
st.caption("**Beat the close** here is measured from the price the board first showed — often a soft opening price "
           "the books fix within hours. A high rate means the model spots soft openers, not that the pick wins — a "
           "market can beat it 90% of the time and still lose. Judge a market by its record first; beating the close "
           "only counts if you got the early price.")   # Dec 2 scrub MG1
