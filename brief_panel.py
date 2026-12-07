"""
brief_panel.py -- the owner's morning brief and afternoon picks note, on the page (Nov 26).

morning_brief.py saves each note ("brief:<date>:<kind>"); without a private Discord webhook this panel is the only
place to read it. Owner deployment only -- the notes carry the owner's bets.
"""
from __future__ import annotations
import card_links as _cl  # Dec 2: every table opens its player / game card


def render(day=None) -> bool:
    """The day's notes, newest open. Returns True when one was shown."""
    import streamlit as st
    try:
        if st.secrets.get("AUDIENCE", "owner") != "owner":
            return False
    except Exception:                                           # noqa: BLE001 -- no secrets file: a local owner run
        pass
    try:
        from datetime import datetime
        import pandas as pd
        import pytz
        import components as C
        import model_store as MS
        day = day or datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
        try:                                                    # Dec 7 (owner): know when the CTO's picks are in
            import cto_picks as _CTO
            _subs = _CTO.submissions(day)
            if _subs:
                _at = datetime.fromisoformat(_subs[-1]["at"]).astimezone(pytz.timezone("US/Eastern"))
                _c1, _c2 = st.columns([5, 1])
                _c1.success(f"🔔 **CTO picks are in** — submitted {_at:%-I:%M %p} ET: {_subs[-1]['singles']} single(s)"
                            + (f", {_subs[-1]['entries']} pick'em entr{'y' if _subs[-1]['entries'] == 1 else 'ies'}"
                               if _subs[-1].get("entries") else "") + ".")
                _c2.page_link("views/89_CTO_Picks.py", label="See them →")
        except Exception:                                       # noqa: BLE001 -- a banner never breaks the page
            pass
        briefs = [(k, t, MS.get_setting(f"brief:{day}:{k}")) for k, t in
                  (("picks", "🎯 This afternoon's picks"), ("morning", "☀️ Morning brief"))]
        briefs = [(k, t, b) for k, t, b in briefs if isinstance(b, dict) and b.get("text")]
        for i, (_kind, title, b) in enumerate(briefs):
            with st.expander(title + " (only you see this)", expanded=i == 0):
                lines = b["text"].split("\n")[1:]               # the first line is the note's own title
                if b.get("table"):
                    head = [l for l in lines if l.strip() and not l.startswith("•")]
                    foot = [l for l in head if l.startswith("Singles only")]
                    for ln in [l for l in head if l not in foot]:
                        st.markdown(C.money_md(ln))
                    tdf = pd.DataFrame(b["table"])
                    if "Price" in tdf:
                        tdf["Price"] = tdf["Price"].fillna("—")
                    _cl.auto_table(tdf, hide_index=True, width="stretch")
                    for ln in foot:
                        st.caption(C.money_md(ln))
                else:
                    st.markdown(C.money_md("  \n".join(lines)))
        moved = _moves(MS, day)
        return bool(briefs) or moved
    except Exception:                                           # noqa: BLE001 -- the brief is a bonus
        return False


def _moves(MS, day) -> bool:
    """Nov 30 (owner): "your pick's line moved" -- today's open bets whose books' line moved a full step."""
    import streamlit as st
    import line_moves as LM
    items = (MS.get_setting(LM.MOVES_KEY.format(day=day)) or {}).get("items") or []
    if not items:
        return False
    against = sum(1 for m in items if not m.get("your_way"))
    title = f"📈 Your picks' lines moved — {len(items)}" + (f" ({against} against you)" if against else "")
    with st.expander(title + " (only you see this)", expanded=bool(against)):
        for m in sorted(items, key=lambda m: (m.get("your_way"), m.get("player") or "")):
            st.markdown(LM.line(m))
        st.caption("Checked every few minutes from the saved prices until each game starts. Your way = you beat the "
                   "close; against you = the market disagrees — worth a look before tip.")
    return True
