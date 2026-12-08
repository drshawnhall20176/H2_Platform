"""
59_Promotions.py -- the sportsbooks' promotions: what's on today, the tool that plays it, and the full schedule
(Nov 17). Data and rules live in promos.py; the owner adds one-offs and new recurring promos at the bottom.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
from datetime import date as _dd
import promos as PR
import sports

ET = pytz.timezone("US/Eastern")
C.base_css()
try:
    _owner = st.secrets.get("AUDIENCE", "owner") == "owner"
except Exception:                                               # noqa: BLE001
    _owner = True

today = datetime.now(ET).date()
C.page_header("🎁", f"Promotions · {today:%A, %B %-d}",          # Dec 8 (owner audit): the same header and
              "Today's sportsbook and pick'em promotions, what each is worth, and the model's play where it has one.")
st.caption("The books' recurring promotions show up here on the days they run, and as a banner on Today. Rules "
           "change: always confirm the details in the book's app before you bet.")

custom = PR.custom_promos()
playing = [s.key for s in sports.enabled_sports() if sports.in_season(s.key)]
on = PR.on_today(today, playing, custom)

st.markdown("#### On today")
if not on:
    st.caption("No scheduled promotion today.")
for p in on:
    with st.container(border=True):
        st.markdown(f"**{p['name']}** · {p['book']} · {', '.join(p.get('sports') or [])}")
        st.write(p["rules"])
        if p.get("tool") == "kotc":
            st.markdown("**The model's play:** the 👑 King of the Court table ranks tonight's players by their chance "
                        "of posting the slate's top PRA (20,000 simulated nights, the model's PRA projections, "
                        "blowout minutes taken off).")
            if st.button("Open King of the Court →", key=f"promo_tool_{p['id']}", type="primary"):
                st.session_state["sport"] = "NBA"
                st.session_state["_goto_page"] = "hot_hand_engine"
                st.rerun()
        else:
            st.caption("No model for this promotion yet: the rules are here so you don't miss it, not as an edge.")
        st.caption(f"Checked {p.get('checked', '—')}" + (f" · [source]({p['source']})" if p.get("source") else ""))

# Nov 30 (owner: capper item 6): what a boost or a bonus bet is worth, worked out instead of guessed
import promo_calc as PCALC
st.markdown("#### 🧮 What's this promo worth?")
_t1, _t2, _t3 = st.tabs(["Profit boost", "Bonus bet", "Pick'em boost"])
with _t1:
    a, b, c = st.columns(3)
    _pr = a.number_input("Price before the boost", value=150, step=5, key="pc_b_price")
    _bo = b.number_input("Boost on winnings (%)", value=30, step=5, key="pc_b_boost") / 100
    _fp = c.number_input("Fair chance (%) — blank uses the price", value=0.0, step=0.5, key="pc_b_p",
                         help="The books' no-vig chance (Best prices shows it), or the card's earned chance. 0 = "
                              "estimate it from the price with a typical 4.5% hold.") / 100
    _p = _fp or PCALC.fair_chance(_pr)
    _ev, _np = PCALC.boost_ev(_p, _pr, _bo), PCALC.boosted_price(_pr, _bo)
    if _ev is not None:
        _ex = (_pr, round(_bo * 100), _fp) == (150, 30, 0.0)    # Dec 2 scrub: untouched inputs are an example, not a verdict
        st.markdown(("*Example with the starting numbers — enter your own price and boost.* " if _ex else "")
                    + f"Boosted price **{_np:+d}** · at a {_p:.1%} chance the bet is worth **{_ev:+.1%} per $1** "
                    f"({'a +EV bet — size it like a price edge' if _ev > 0 else 'still a losing bet — skip it'}).")
with _t2:
    a, b, c = st.columns(3)
    _stake = a.number_input("Bonus bet ($)", value=2.0, step=1.0, key="pc_bb_stake")
    _pr2 = b.number_input("Price you'd use it on", value=400, step=25, key="pc_bb_price")
    _fp2 = c.number_input("Fair chance (%) — blank uses the price", value=0.0, step=0.5, key="pc_bb_p") / 100
    _p2 = _fp2 or PCALC.fair_chance(_pr2)
    _v = PCALC.bonus_value(_p2, _pr2, _stake)
    if _v is not None:
        _ex2 = (_stake, _pr2, _fp2) == (2.0, 400, 0.0)
        st.markdown(("*Example with the starting numbers — enter your own.* " if _ex2 else "")
                    + f"Worth about **${_v:.2f}** of your ${_stake:g} ({_v / _stake:.0%} kept). The stake never comes "
                    "back, so longer prices keep more of it — a plus-money parlay (+400 to +1000) of fair-priced "
                    "legs from different games usually keeps 80–90%; a −110 single keeps under 50%.")
        st.caption(" · ".join(f"{o:+d}: {PCALC.bonus_value(PCALC.fair_chance(o), o, 1):.0%} kept"
                              for o in (-110, 150, 300, 600, 1000)))
with _t3:
    a, b, c = st.columns(3)
    _mult = a.number_input("Entry pays (x, perfect card)", value=5.0, step=0.5, key="pc_pk_mult")
    _n = int(b.number_input("Picks", value=3, step=1, min_value=1, max_value=10, key="pc_pk_n"))
    _bo3 = c.number_input("Boost on winnings (%)", value=30, step=5, key="pc_pk_boost") / 100
    _need0, _need = PCALC.pickem_needed(_mult, _n), PCALC.pickem_needed(_mult, _n, _bo3)
    if _need:
        st.markdown(f"Each pick needs **{_need:.1%}** to break even with the boost (**{_need0:.1%}** without). "
                    "Compare it with the Pick'em board's chances — pooled contests like Pick6 can pay less than "
                    "the listed multiple.")

st.markdown("#### Every promotion we track")
rows = [{"Book": p["book"], "Promotion": p["name"], "Sports": ", ".join(p.get("sports") or []),
         "When": PR.schedule_text(p), "Season": " – ".join(f"{_dd.fromisoformat(str(x)[:10]):%b} {_dd.fromisoformat(str(x)[:10]).day}"
                             for x in p["window"]) if p.get("window") else "—",   # Dec 8 (QC): Oct 20 – Apr 15
         "Model": "yes" if p.get("tool") else "—", "Added by": "you" if p.get("custom") else "platform"}
        for p in PR.all_promos(custom)]
_cl.auto_table(pd.DataFrame(rows), hide_index=True, width="stretch")

if _owner:
    with st.expander("➕ Add a promotion (shows on its days from then on)"):
        books = ["DraftKings", "FanDuel", "BetMGM", "Caesars", "BetRivers", "Fanatics", "Hard Rock Bet", "Bet365",
                 "DK Pick6", "PrizePicks", "Underdog"]
        with st.form("add_promo", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Name", placeholder="e.g. NBA Tuesday profit boost")
            book = c2.selectbox("Book", books)
            sp = st.multiselect("Sports", [s.key for s in sports.enabled_sports()])
            kind = st.radio("When", ["Every week on…", "One day only"], horizontal=True)
            days = st.multiselect("Weekdays", list(PR.WEEKDAYS))
            one = st.date_input("Date (one day only)", value=today)
            c3, c4 = st.columns(2)
            start = c3.date_input("Season start", value=today)
            end = c4.date_input("Season end", value=date(today.year + 1, 6, 30))
            rules = st.text_area("Rules in plain words")
            link = st.text_input("Link (optional)")
            if st.form_submit_button("Save promotion", type="primary"):
                if not name or not rules:
                    st.error("A name and the rules are needed.")
                else:
                    new = {"id": f"custom_{len(custom) + 1}_{int(datetime.now().timestamp())}", "book": book,
                           "name": name, "sports": sp, "banner": True, "tool": None, "rules": rules,
                           "days": [PR.WEEKDAYS.index(x) for x in days] if kind.startswith("Every") else [],
                           "dates": [one.isoformat()] if kind.startswith("One") else [],
                           "window": [start.isoformat(), end.isoformat()] if kind.startswith("Every") else None,
                           "checked": f"added {today:%b %-d, %Y}", "source": link or None}
                    if PR.save_custom(custom + [new]):
                        st.success("Saved. It will show on its days.")
                        st.rerun()
                    else:
                        st.error("Couldn't save (database not reachable).")
        if custom:
            drop = st.selectbox("Remove one of yours", ["—"] + [p["name"] for p in custom])
            if drop != "—" and st.button("Remove"):
                PR.save_custom([p for p in custom if p["name"] != drop])
                st.rerun()
