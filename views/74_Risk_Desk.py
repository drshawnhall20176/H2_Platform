"""
Risk Desk (Dec 1, owner: industry item 3) -- where tonight's action is stacked: H2's published picks, your open tickets
and what members played. Owner Office only. Rules: risk_desk.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
import risk_desk as RD

C.base_css()
C.page_header("🛡️", "Risk desk", "Where tonight's action is stacked — the bookmaker's view of the room")
ET = pytz.timezone("US/Eastern")
_day = datetime.now(ET).date().isoformat()


@st.cache_data(ttl=300, show_spinner=False)
def _pub(d):
    return RD.published(d)


pub = _pub(_day)
stacks = [g for g in pub if g["stack"]]
st.markdown("#### 📣 What H2 has published tonight")
st.caption(f"Every pick the boards have shown today (💰 props, the strongest list, 💰 game lines), by game. A **stack** is "
           f"{RD.STACK_N}+ picks on one game leaning the same way — one blowout, a slow pace or an early injury sinks "
           "them together. Members who tail the whole board carry that risk; size those games down.")
if not pub:
    st.info("Nothing published yet today.")
else:
    C.kpi_row([{"icon": "🎯", "value": str(sum(g["picks"] for g in pub)), "label": "Picks published"},
               {"icon": "🏟️", "value": str(len(pub)), "label": "Games"},
               {"icon": "⚠️", "value": str(len(stacks)), "label": "Stacked games"}])
    _cl.auto_table(pd.DataFrame([{"Game": g["game"], "Sport": g["sports"], "Picks": g["picks"], "Overs": g["overs"],
                                "Unders": g["unders"], "Stack": f"⚠️ {g['stack']}s" if g["stack"] else "",
                                "Picks list": " · ".join(g["items"])} for g in pub]),
                 hide_index=True, width="stretch")

st.markdown("#### 🎟️ Your open tickets")
try:
    import betlog as B
    ob = RD.open_bets(B.list_bets())
except Exception:                                               # noqa: BLE001
    ob = {"n": 0, "risk": 0.0, "to_win": 0.0, "by_game": []}
if not ob["n"]:
    st.caption("No open bets in the Bet Log.")
else:
    C.kpi_row([{"icon": "🎟️", "value": str(ob["n"]), "label": "Open bets"},
               {"icon": "💸", "value": f"${ob['risk']:,.2f}", "label": "At risk"},
               {"icon": "💰", "value": f"${ob['to_win']:,.2f}", "label": "To win"}])
    _cl.auto_table(pd.DataFrame([{"Game": g["game"], "Sport": g["sport"], "Bets": g["n"], "At risk": g["risk"],
                                "To win": g["to_win"]} for g in ob["by_game"]]), hide_index=True, width="stretch",
                 column_config={"At risk": st.column_config.NumberColumn(format="$%.2f"),
                                "To win": st.column_config.NumberColumn(format="$%.2f")})

st.markdown("#### 👥 What members played")
st.caption("Members don't log bets on the site yet. Until they do, tally them from Discord (reactions or replies) "
           "against tonight's published picks — it shows which picks the room actually follows, and later which ones "
           "built trust or burned it.")
if pub:
    items = [p for g in pub for p in g["items"] if p]
    have = {r.get("pick"): r.get("members") for r in RD.members(_day)}
    df = pd.DataFrame([{"Pick": p, "Members on it": int(have.get(p) or 0)} for p in items])
    ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["Pick"], key="rd_members",
                        column_config={"Members on it": st.column_config.NumberColumn(min_value=0, step=1)})
    if st.button("Save the tally", key="rd_save"):
        import model_store as MS
        ok = MS.save_setting(RD.MEMBER_KEY.format(day=_day),
                             {"rows": [{"pick": r["Pick"], "members": int(r["Members on it"] or 0)}
                                       for r in ed.to_dict("records") if r["Members on it"]]})
        if ok:
            st.success("Saved.")
        else:
            st.error("Couldn't save (database not reachable).")
