"""
H2 DMV Daily -- the daily desk report on the Ravens, Commanders, Capitals and Wizards (dmv_daily.py), and its archive.
Public on both builds (the publication record for media credentials); drafting and publishing on the owner's build only.
"""
from datetime import datetime

import pytz
import streamlit as st

import components as C
import dmv_daily as DMV

C.base_css()
C.page_header("📰", "H2 DMV Daily",
              "The day in DMV pro sports: Ravens, Commanders, Capitals and Wizards. Results, schedules, the injury "
              "report and the stories that matter, from the H2 Sports desk.")

_today = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")


@st.cache_data(ttl=900, show_spinner="Building this morning's draft from ESPN…")
def _draft(day):
    d = DMV.draft(day)
    return {"title": d["title"], "body": d["body"]}


def _show(ed):
    st.markdown(f"## {ed['title']}")
    stamp = ed.get("updated") or ed.get("published") or ""
    try:
        stamp = datetime.fromisoformat(stamp).astimezone(pytz.timezone("US/Eastern")).strftime("%b %-d, %-I:%M %p ET")
    except ValueError:
        pass
    st.caption(f"By **{ed['byline']}** · H2 Sports · {'updated' if ed.get('updated') else 'published'} {stamp}")
    st.markdown(ed["body"])
    st.download_button("⬇️ Download this edition (text)", DMV.plain_text(ed), file_name=f"H2_DMV_Daily_{ed['day']}.txt",
                       key=f"dl_{ed['day']}")


if C.is_owner():                                                # the desk: draft, edit, publish (owner build only)
    with st.expander("✍️ The desk: today's draft (only you see this)", expanded=DMV.edition(_today) is None):
        have = DMV.edition(_today)
        if have:
            st.success("Today's edition is published. Editing below and publishing again replaces it (marked updated).")
        if st.button("🔄 Rebuild the draft from ESPN", help="Pulls the latest results, lines and injury report"):
            _draft.clear()
        d = _draft(_today)
        title = st.text_input("Headline", value=(have or {}).get("title") or d["title"])
        body = st.text_area("Edition (Markdown). Replace each '_(writer: add yours here)_' with your own take, or "
                            "delete the line.", value=(have or {}).get("body") or d["body"], height=520)
        byline = st.text_input("Byline", value=(have or {}).get("byline") or DMV._store()[0](DMV.BYLINE_KEY, "") or "",
                               placeholder="The writer's name, e.g. Dr. Shawn Hall")
        st.caption("News, not picks: keep H2's picks, chances and betting advice out of the edition. A credentials "
                   "office reads this as journalism.")
        left = body.count("(writer: add yours here)")
        if left:
            st.warning(f"{left} team{'s' if left > 1 else ''} still without your take. You can publish anyway; the "
                       "placeholder lines are removed when you do.")
        if st.button("📣 Publish today's edition", type="primary", disabled=not byline.strip()):
            clean = "\n".join(ln for ln in body.splitlines() if "(writer: add yours here)" not in ln)
            DMV.publish(_today, title, clean, byline)
            st.success("Published. It's live on both sites' DMV Daily page and in the archive.")
            st.rerun()
        with st.popover("👀 Preview"):
            st.markdown(f"## {title}")
            st.caption(f"By **{byline or '…'}** · H2 Sports")
            st.markdown(body)

days = DMV.editions()
if not days:
    st.info("The first edition is coming soon.")
    st.stop()

pick = st.selectbox("Edition", days, index=0,
                    format_func=lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%A, %B %-d, %Y")
                    + ("  (today)" if d == _today else ""))
ed = DMV.edition(pick)
if ed:
    _show(ed)
st.divider()
st.caption(f"{len(days)} edition{'s' if len(days) != 1 else ''} published since "
           f"{datetime.strptime(days[-1], '%Y-%m-%d'):%B %-d, %Y}. Facts from ESPN's schedules, injury reports and "
           "news feed; lines as listed by ESPN's odds provider.")
