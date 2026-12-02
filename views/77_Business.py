"""
Business Dashboard (Dec 1, owner: industry item 8) -- members, usage, what the data costs and what it earns. Owner
Office only. Usage counts: usage.py; the month-by-month numbers are the owner's own entries.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import components as C
import usage as US

C.base_css()
C.page_header("📊", "Business", "Members, usage and unit economics — the numbers an investor asks for after the record")
ET = pytz.timezone("US/Eastern")
_today = datetime.now(ET).date()
KEY = "biz:months"

# ---------------- usage (counted by the site)
st.markdown("#### 👀 Who's using what (last 14 days)")
days = [(_today - timedelta(days=k)).isoformat() for k in range(13, -1, -1)]


@st.cache_data(ttl=600, show_spinner=False)
def _usage(d):
    return US.days(days)


try:
    US.flush()
except Exception:                                               # noqa: BLE001
    pass
u = _usage(_today.isoformat())
sess = [{"Day": d, **{f"{a} sessions": int(((u.get(d) or {}).get("sessions") or {}).get(a, 0))
                      for a in ("public", "owner")}} for d in days]
if not any(r["public sessions"] or r["owner sessions"] for r in sess):
    st.info("Counting started Dec 1 — the first day's numbers show here as people open the sites.")
else:
    df = pd.DataFrame(sess).set_index("Day")
    st.bar_chart(df[["public sessions"]], height=200)
    pages = {}
    for d in days:
        for k, v in ((u.get(d) or {}).get("pages") or {}).items():
            aud, slug = k.split("|", 1)
            if aud == "public":
                pages[slug] = pages.get(slug, 0) + int(v)
    if pages:
        _cl.auto_table(pd.DataFrame(sorted(pages.items(), key=lambda kv: -kv[1]), columns=["Page", "Views (members)"]),
                     hide_index=True, width="stretch", height=260)
    st.caption("Sessions = browser sessions per day (counts only; no names or addresses kept). The members' page list "
               "is what they actually use — build more of what's at the top.")

# ---------------- data costs (counted by the jobs)
st.markdown("#### 💳 Odds data")
try:
    import model_store as MS
    used = MS.odds_usage((_today - timedelta(days=30)).isoformat())
    left = MS.odds_remaining()
except Exception:                                               # noqa: BLE001
    used, left = [], None
cr = sum(r["credits"] for r in used)
C.kpi_row([{"icon": "💳", "value": f"{cr:,}", "label": "Credits used, 30 days"},
           {"icon": "🏦", "value": f"{left['remaining']:,}" if left else "—", "label": "Credits left"}])
if used:
    by = {}
    for r in used:
        by[r["job"]] = by.get(r["job"], 0) + r["credits"]
    _cl.auto_table(pd.DataFrame(sorted(by.items(), key=lambda kv: -kv[1]), columns=["Job", "Credits (30 days)"]),
                 hide_index=True, width="stretch", height=220)

# ---------------- the owner's numbers
st.markdown("#### 📒 Month by month (your numbers)")
st.caption("Enter each month's members, paying members, revenue and costs. Revenue per member, cost per member and "
           "margin are worked out for you.")
try:
    import model_store as MS
    months = list(MS.get_setting(KEY, None) or [])
except Exception:                                               # noqa: BLE001
    months = []
cols = ["Month", "Members", "Paying", "Revenue", "Odds data cost", "Hosting & tools", "Other costs"]
df = pd.DataFrame(months or [{"Month": _today.strftime("%Y-%m")}], columns=cols)
ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="biz_ed", column_config={
    "Month": st.column_config.TextColumn(help="YYYY-MM"),
    **{c: st.column_config.NumberColumn(format="$%.2f", min_value=0) for c in
       ("Revenue", "Odds data cost", "Hosting & tools", "Other costs")},
    "Members": st.column_config.NumberColumn(min_value=0, step=1),
    "Paying": st.column_config.NumberColumn(min_value=0, step=1)})
if st.button("💾 Save months", key="biz_save", type="primary"):
    rec = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in ed.to_dict("records") if r.get("Month")]
    import model_store as MS
    if MS.save_setting(KEY, rec):
        st.success("Saved.")
    else:
        st.error("Couldn't save (database not reachable).")
calc = []
for r in months:
    pay = float(r.get("Paying") or 0)
    mem = float(r.get("Members") or 0)
    rev = float(r.get("Revenue") or 0)
    cost = sum(float(r.get(c) or 0) for c in ("Odds data cost", "Hosting & tools", "Other costs"))
    calc.append({"Month": r.get("Month"), "Revenue / paying member": rev / pay if pay else None,
                 "Cost / member": cost / mem if mem else None, "Paying share": pay / mem if mem else None,
                 "Margin": (rev - cost) / rev if rev else None, "Profit": rev - cost})
if calc:
    _cl.auto_table(pd.DataFrame(calc), hide_index=True, width="stretch", column_config={
        "Revenue / paying member": st.column_config.NumberColumn(format="$%.2f"),
        "Cost / member": st.column_config.NumberColumn(format="$%.2f"),
        "Paying share": st.column_config.NumberColumn(format="percent"),
        "Margin": st.column_config.NumberColumn(format="percent"),
        "Profit": st.column_config.NumberColumn(format="$%.2f")})
