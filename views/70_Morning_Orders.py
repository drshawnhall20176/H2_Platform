"""
Morning Orders (Dec 1, owner: "direct the orchestra") -- the day's decisions, drafted by the platform, approved or
overridden by the owner. Owner Office only. Rules: orders.py.
"""
from datetime import date, datetime, timezone

import pandas as pd
import pytz
import streamlit as st

import components as C
import market_guide as MG
import orders as OR
import shutoff as SO

C.base_css()
C.page_header("🎼", "Morning orders", "What to publish, pause, test and bet today — your call on each")
st.caption("Drafted from the market guide's last 45 days (every pick the boards showed, one unit each, and the close), "
           "tonight's Core lane and the proven pocket plays. **Approve** a ⏸ Pause and that market leaves 💰, 🔒 and "
           "the strongest list from today; approve a ▶️ Resume and it comes back. Every decision is kept, dated, with "
           "your note — the Experiment log shows what happened after.")
ET = pytz.timezone("US/Eastern")
_day = datetime.now(ET).date().isoformat()
_now = datetime.now(timezone.utc)


@st.cache_data(ttl=3600, show_spinner="Reading the boards' records…")
def _guide(d):
    return MG.guide(date.fromisoformat(d), is_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))


@st.cache_data(ttl=600, show_spinner=False)
def _bets(d):
    import lanes as LA
    import long_shots_scan as LSS
    import pick_ledger as PL
    import pocket as PK
    import todays_best as TB
    rows = []
    for sp in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB"):
        try:
            rows += TB.load_all_props(sp, d)
        except Exception:                                       # noqa: BLE001
            pass
    now = datetime.now(timezone.utc)
    core = LA.core_picks(rows, started=lambda r: PL.started(d, r, now))
    saved = {}
    for sp in LSS.SPORTS:
        try:
            saved[sp] = LSS.load(sp, d)
        except Exception:                                       # noqa: BLE001
            saved[sp] = None
    pocket = [r for r in PK.plays(saved, started=lambda r: PL.started(d, {"time": r.get("time")}, now))
              if r["tier"] == PK.PROVEN]
    return core, pocket


guide = _guide(_day)
paused = SO.owner_paused()
mkt = OR.market_orders(guide, paused, auto_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))
core, pocket = _bets(_day)
bets = OR.bet_orders(core, pocket)
done = OR.load(_day)

order_rank = {"pause": 0, "resume": 1, "publish": 2, "bet": 3, "test": 4}
allo = sorted(mkt + bets, key=lambda o: (order_rank[o["kind"]], o.get("sport") or "", o.get("market") or ""))
open_ = [o for o in allo if o["id"] not in done]
C.kpi_row([{"icon": "⏸", "value": str(sum(o["kind"] == "pause" for o in allo)), "label": "Pause"},
           {"icon": "📣", "value": str(sum(o["kind"] in ("publish", "resume") for o in allo)), "label": "Publish / resume"},
           {"icon": "💵", "value": str(len(bets)), "label": "Bets"},
           {"icon": "✅", "value": f"{len(allo) - len(open_)}/{len(allo)}", "label": "Decided today"}])

DEC = {"approve": "✅ Approve", "override": "✋ Override", "skip": "⏭ Skip"}


def _order_box(o, i):
    with st.container(border=True):
        head = OR.KINDS[o["kind"]] + f" · **{o.get('sport') or ''}**"
        head += f" · {o['pick']}" if o.get("pick") else f" · {o.get('market') or ''}"
        if o.get("price") is not None:
            head += f" {float(o['price']):+.0f}"
        if o.get("stake"):
            head += f" · stake **{o['stake']}**"
        st.markdown(head)
        st.caption(o.get("why") or "")
        if o["id"] in done:
            d = done[o["id"]]
            st.caption(f"Decided: {DEC.get(d['decision'], d['decision'])} at {d['at'][11:16]} UTC"
                       + (f" — {d['note']}" if d.get("note") else ""))
            return
        c1, c2 = st.columns([3, 2])
        note = c1.text_input("Note (optional)", key=f"ord_note_{i}", label_visibility="collapsed",
                             placeholder="Note (optional) — why")
        choice = c2.segmented_control("Decision", list(DEC), format_func=DEC.get, key=f"ord_dec_{i}",
                                      label_visibility="collapsed")
        if choice and st.button("Save decision", key=f"ord_save_{i}", type="primary"):
            if OR.decide(_day, o, choice, note):
                st.cache_data.clear()
                st.rerun()
            st.error("Couldn't save (database not reachable).")


if not allo:
    st.info("No orders this morning — the guide has no graded markets yet and nothing clears a bet.")
for kind, title in (("pause", "⏸ Pause"), ("resume", "▶️ Resume"), ("publish", "📣 Publish"), ("bet", "💵 Bet tonight"),
                    ("test", "🧪 Keep testing")):
    grp = [o for o in allo if o["kind"] == kind]
    if not grp:
        continue
    with st.expander(f"{title} — {len(grp)}", expanded=kind in ("pause", "resume", "bet")):
        for o in grp:
            _order_box(o, allo.index(o))

if paused:
    with st.expander(f"⏸ Markets you've paused — {len(paused)}"):
        st.dataframe(pd.DataFrame([{"Sport": k.split("|")[0], "Market": k.split("|", 1)[1], "Since": v["since"],
                                    "Why": v.get("why")} for k, v in paused.items()]), hide_index=True, width="stretch")

with st.expander("🗂 Decision history"):
    h = OR.history()
    if not h:
        st.caption("No decisions yet.")
    else:
        st.dataframe(pd.DataFrame([{"Day": x.get("day"), "Order": OR.KINDS.get(x.get("kind"), x.get("kind")),
                                    "Sport": x.get("sport"), "Market / pick": x.get("pick") or x.get("market"),
                                    "Decision": DEC.get(x.get("decision"), x.get("decision")), "Note": x.get("note"),
                                    "At (UTC)": str(x.get("at") or "")[:16].replace("T", " ")} for x in h[:200]]),
                     hide_index=True, width="stretch")
