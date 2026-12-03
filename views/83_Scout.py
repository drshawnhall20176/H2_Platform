"""
Scout -- the always-on spider's hunting grounds (scout.py, Dec 2). Owner Office only: paper, never picks.
"""
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import card_links as _cl
import components as C
import model_store as MS
import scout as SC

C.base_css()
C.page_header("🕷️", "Scout",
              "Every 20 minutes the scout prices tonight's props at the sportsbooks, the exchanges and the pick'em apps "
              "and logs every entry point as paper. Each morning it grades them and ranks where the soft corners are.")

_day = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
rep = MS.get_setting(SC.REPORT_KEY, None) or {}
st.markdown("#### Hunting grounds (last 14 days, graded)")
if rep.get("grounds"):
    _cl.auto_table(pd.DataFrame([{"Ground": g["ground"], "Graded": g["n"], "W–L": f"{g['w']}–{g['l']}",
                                  "Hit": g["hit"], "ROI": g["roi"]} for g in rep["grounds"]]),
                   hide_index=True, width="stretch",
                   column_config={"Hit": st.column_config.NumberColumn(format="percent"),
                                  "ROI": st.column_config.NumberColumn(format="percent")})
    st.caption(f"Ranked {str(rep.get('at', ''))[:16].replace('T', ' ')} UTC. Grounds with 20+ graded entries lead. "
               "A ground that holds a positive ROI over 150+ entries is a candidate for the Official record.")
else:
    st.info("No graded entry points yet — the first ranking lands the morning after the scout's first full day.")

st.markdown("#### Today's entry points so far")
rows = []
for sp in SC.SPORTS:
    rows += list(((MS.get_setting(SC.KEY.format(sport=sp, day=_day), None) or {}).get("rows") or {}).values())
if rows:
    rows.sort(key=lambda r: r.get("seen") or "", reverse=True)
    _cl.auto_table(pd.DataFrame([{
        "Seen (UTC)": str(r.get("seen", ""))[11:16], "Sport": r.get("sport"), "Kind": r.get("kind"),
        "Venue": r.get("venue"), "Player": r.get("player"), "Market": r.get("market"),
        "Pick": f"{r.get('side')} {r.get('line')}", "Price": r.get("price"), "Edge": r.get("edge"),
        "Mins to start": r.get("mins_to_start")} for r in rows[:300]]), hide_index=True, width="stretch")
    st.caption("Edge: points of implied chance better than the anchor (the exchanges' or the other books' no-vig "
               "price); for a pick'em line, how many points easier its line is than the sportsbooks'.")
else:
    st.caption("Nothing logged yet today.")
