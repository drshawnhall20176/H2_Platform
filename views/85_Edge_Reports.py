"""
Edge reports -- every 💲 price-edge and 🚑 ruled-out alert, as it was found (alerts.py saves each batch to the day's
feed). Dec 3 (owner): these used to post to Discord every half hour; they live here now, and Discord gets one daily
card and a Tuesday weekly recap (discord_plan.py).
"""
from datetime import datetime, timedelta

import pytz
import streamlit as st

import alerts as AL
import components as C

C.base_css()
C.page_header("📡", "Edge reports",
              "Every price edge and every newly ruled-out player the bot found, in the order it found them. Checked "
              "every half hour from 11 AM to 2 AM ET.")
ET = pytz.timezone("US/Eastern")
DAYS = 14


@st.cache_data(ttl=120, show_spinner=False)
def _feed(day):
    return AL.feed(day)


today = datetime.now(ET).date()
days = [(today - timedelta(days=i)).isoformat() for i in range(DAYS)]
day = st.selectbox("Day", days, index=0, format_func=lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%A, %b %-d")
                   + ("  (today)" if d == today.isoformat() else ""))
feed = list(reversed(_feed(day)))
if not feed:
    st.info("No edge reports for this day yet. A price edge shows up when a major sportsbook pays at least "
            f"{AL.ALERT_EV:.0%} more than the other books' fair price; a ruled-out player when ESPN newly lists him "
            "out and he has props posted.")
    st.stop()
e = sum(int(x.get("edges") or 0) for x in feed)
o = sum(int(x.get("outs") or 0) for x in feed)
c1, c2, c3 = st.columns(3)
c1.metric("Reports", len(feed))
c2.metric("💲 Price edges", e)
c3.metric("🚑 Ruled out", o)
st.caption("Newest first. Prices move fast: an edge is the price when it was found, so check yours before betting.")
for x in feed:
    try:
        when = datetime.fromisoformat(x["ts"]).astimezone(ET).strftime("%-I:%M %p ET")
    except (KeyError, ValueError):
        when = ""
    with st.container(border=True):
        st.markdown(f"**{when}**")
        st.markdown(x.get("text") or "")
