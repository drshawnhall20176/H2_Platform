"""
Morning Orders (Dec 1, owner: "direct the orchestra") -- the day's decisions, drafted by the platform, approved or
overridden by the owner. Owner Office only. Rules: orders.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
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


@st.cache_data(ttl=600, show_spinner="Reading the boards' records…")
def _build(d):
    return OR.build(d)


# Dec 1 (owner: automate it, with the reasons, until he's used to deciding himself): the auto-conductor
auto = OR.auto_on()
c_a, c_b = st.columns([3, 2])
new_auto = c_b.toggle("🤖 Auto-conductor", value=auto, key="ord_auto",
                      help="On: the platform makes every call below each morning and tells you why. You can change "
                           "any of them. Off: every order waits for you.")
if new_auto != auto:
    OR.set_auto(new_auto)
    st.rerun()
c_a.caption("🤖 **On** — the platform decides each order the way a conductor would and writes down why. Read the "
            "reasons, change anything you disagree with, and switch it off when you're ready to make the calls "
            "yourself." if auto else "✋ **Off** — every order waits for your decision.")

allo, lane = _build(_day)
if auto and allo:
    try:
        OR.auto_decide(_day, allo, lane)
    except Exception:                                           # noqa: BLE001 -- the store is down: orders stay open
        pass
done = OR.load(_day)

order_rank = {"pause": 0, "resume": 1, "publish": 2, "bet": 3, "test": 4}
paused = SO.owner_paused()
allo = sorted(allo, key=lambda o: (order_rank[o["kind"]], o.get("sport") or "", o.get("market") or ""))
open_ = [o for o in allo if o["id"] not in done]
C.kpi_row([{"icon": "⏸", "value": str(sum(o["kind"] == "pause" for o in allo)), "label": "Pause"},
           {"icon": "📣", "value": str(sum(o["kind"] in ("publish", "resume") for o in allo)), "label": "Publish / resume"},
           {"icon": "💵", "value": str(sum(o["kind"] == "bet" for o in allo)), "label": "Bets"},
           {"icon": "✅", "value": f"{len(allo) - len(open_)}/{len(allo)}", "label": "Decided today"}])

DEC = {"approve": "✅ Approve", "override": "✋ Override", "skip": "⏭ Skip"}
# what a conductor watches in each kind of call -- shown while the auto-conductor is on, so the reasons teach the rule
LESSON = {
    "pause": "🎼 **How a conductor calls a pause:** 30+ picks losing 10% or more a pick is pulled — unless the line keeps "
             "moving our way (55%+ of the time), which points to bad luck rather than a bad read.",
    "resume": "🎼 **How a conductor calls a comeback:** a paused market returns when it earns ✅ Play or climbs back "
              "to break-even — not just because old losses aged out.",
    "publish": "🎼 **What keeps a market on stage:** a winning return *and* the close beaten 55%+ of the time, over 50+ "
               "picks.",
    "bet": "🎼 **How tonight's card is set:** Core picks only when the model's chance clears the price by 3+ points (up "
           "to 3 a night, staking-guide units); up to 3 proven pocket plays at $5. No Core bets while the lane is losing.",
    "test": "🎼 **Why most markets just keep testing:** under 50 picks, a record is mostly noise. Wait for the sample.",
}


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
            if d.get("by") == "auto":
                st.markdown(f"🤖 **{DEC.get(d['decision'], d['decision'])}** — {d.get('note') or ''}")
                if d.get("rule"):
                    st.caption(f"📏 The rule: {d['rule']} · decided {d['at'][11:16]} UTC")
                change = st.checkbox("Change this call", key=f"ord_chg_{i}")
                if not change:
                    return
            else:
                st.caption(f"Decided by you: {DEC.get(d['decision'], d['decision'])} at {d['at'][11:16]} UTC"
                           + (f" — {d['note']}" if d.get("note") else ""))
                return
        c1, c2 = st.columns([3, 2])
        note = c1.text_input("Note (optional)", key=f"ord_note_{i}", label_visibility="collapsed",
                             placeholder="Note (optional) — why")
        choice = c2.segmented_control("Decision", list(DEC), format_func=DEC.get, key=f"ord_dec_{i}",
                                      label_visibility="collapsed")
        if choice and st.button("Save decision", key=f"ord_save_{i}", type="primary"):
            if OR.decide(_day, o, choice, note, by="you"):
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
        if auto:
            st.caption(LESSON[kind])
        for o in grp:
            _order_box(o, allo.index(o))

if paused:
    with st.expander(f"⏸ Markets you've paused — {len(paused)}"):
        _cl.auto_table(pd.DataFrame([{"Sport": k.split("|")[0], "Market": k.split("|", 1)[1], "Since": v["since"],
                                    "Why": v.get("why")} for k, v in paused.items()]), hide_index=True, width="stretch")

with st.expander("🗂 Decision history"):
    h = OR.history()
    if not h:
        st.caption("No decisions yet.")
    else:
        _cl.auto_table(pd.DataFrame([{"Day": x.get("day"), "Order": OR.KINDS.get(x.get("kind"), x.get("kind")),
                                    "Sport": x.get("sport"), "Market / pick": x.get("pick") or x.get("market"),
                                    "Decision": DEC.get(x.get("decision"), x.get("decision")),
                                    "By": "🤖 auto" if x.get("by") == "auto" else "you", "Why": x.get("note"),
                                    "At (UTC)": str(x.get("at") or "")[:16].replace("T", " ")} for x in h[:200]]),
                     hide_index=True, width="stretch")
