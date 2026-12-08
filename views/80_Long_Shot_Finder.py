"""
80_Long_Shot_Finder.py -- the long-shot finder (Dec 1): side-bet singles and same-game parlays scoured from every
player's alt ladder. Owner Office only. Rules: pocket_sgp.py.
"""
from datetime import datetime, timezone

import pandas as pd
import pytz
import streamlit as st

import components as C
import pocket_sgp as PS

ET = pytz.timezone("US/Eastern")
C.base_css()
C.page_header("🎰", "Long-shot finder",
              "Side bets from every player's alt ladder — singles and same-game parlays — at pocket stakes")


@st.cache_data(ttl=3600, show_spinner=False)
def _hist(d):
    return PS.history(datetime.fromisoformat(d).date(), days=C.since_days(d))   # Dec 8 (QC): total


def _ls_sum(boards):
    r = PS.record(boards)
    return {"w": r["s_w"] + r["p_won"], "l": (r["s_n"] - r["s_w"]) + (r["p_n"] - r["p_won"]),
            "units": r["s_units"] + r.get("p_units", 0.0)}


try:                                                            # Dec 5 (owner): the total record and yesterday's
    _ls_day = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
    _ls_h = _hist(_ls_day)
    _ls_y = C.yesterday_et()
    C.record_pair(_ls_sum(_ls_h), _ls_sum([b for b in _ls_h if str(b.get("_key", "")).endswith(_ls_y)]),
                  total_label=f"Record ({C.since_label()})",
                  total_help="Board singles and parlays, one unit each at the price shown")
except Exception:                                               # noqa: BLE001
    pass
st.caption("The bot reads the full alt ladders (the same rungs and honest chances the player cards show), not only the "
           "+400 list. **Singles:** rungs worth more than their price. **Same-game parlays:** one or two value long "
           "shots as anchors, plus the likeliest pieces of the same game script. Side bets only — most of these lose, "
           "so the stakes stay small.")
_now = datetime.now(ET)
day = _now.date().isoformat()


@st.cache_data(ttl=600, show_spinner="Reading tonight's ladders…", max_entries=4)
def _ladders(d):
    return {sp: PS.ladder(sp, d) for sp in PS.SPORTS}


def _open(r) -> bool:
    import pick_ledger as PL
    try:
        return not PL.started(day, {"time": r.get("time")}, datetime.now(timezone.utc))
    except Exception:                                           # noqa: BLE001
        return True


lad = {sp: [r for r in rows if _open(r)] for sp, rows in _ladders(day).items()}
have = [sp for sp, rows in lad.items() if rows]
if not have:
    st.info("No ladders yet for games still to start — the long-shot scan prices them every few hours once the books "
            "post alternate lines.")
sp = st.pills("Sport", have, default=have[0] if have else None, key="lsf_sport") if have else None
import my_books as MB
import todays_best as TB
book = MB.book()

tab_p, tab_s, tab_r = st.tabs(["🎟️ Same-game parlays", "🎯 Singles", "📒 How they've done"])
b = PS.board(lad.get(sp) or []) if sp else {"singles": [], "parlays": []}

with tab_p:
    if sp and not b["parlays"]:
        st.info("No game has a value long shot to build around right now.")
    for k, t in enumerate(b["parlays"]):
        with st.container(border=True):
            st.markdown(f"**{t.get('time') or ''} · {t.get('game')}** · {len(t['legs'])} legs")
            import card_links as CL
            CL.table(pd.DataFrame([{"": "🎯 Anchor" if x["role"] == "anchor" else "🧱 Support",
                                    "Leg": x.get("pick"), "Team": x.get("Team") or "",
                                    "Price": f"{float(x['Price']):+.0f}",
                                    "Honest chance": f"{float(x['Honest chance']):.0%}"} for x in t["legs"]]),
                     key=f"lsf_legs_{k}", items=[dict(x, sport=x.get("sport") or sp) for x in t["legs"]],
                     open_fn=lambda it: CL.open_player_named(it["sport"])(it),
                     caption="Tap a leg to open the player's card.", hide_index=True, width="stretch")
            if st.button("🃏 Game card", key=f"lsf_gc_{k}"):
                CL.open_any({"_card": "game", "game": t.get("game"), "sport": t.get("sport") or sp})
            one_in = PS._lt().one_in(t["model_p"])
            st.markdown(f"Legs multiplied: **{t['american']:+d}** · the model: {one_in} · worth it if your book's "
                        f"same-game price is **{t['fair_american']:+d} or more**")
            st.caption(t["story"] + " Priced as if the legs were independent; books pay less on a same-game parlay, "
                                    "so check the slip's price against the line above.")
            c1, c2, c3 = st.columns([1, 1, 1])
            price = c1.number_input("Your slip's price", value=int(t["american"] or 100), step=50,
                                    key=f"lsf_pp_{k}")
            stake = c2.number_input("Stake $", min_value=0.5, value=2.0, step=0.5, key=f"lsf_ps_{k}")
            if t["fair_american"] and price < t["fair_american"]:
                st.warning(f"At {price:+d} this ticket isn't worth it at the model's numbers (needs "
                           f"{t['fair_american']:+d}+). Fine as a fun $2 — just know it.")
            if c3.button("📝 Log parlay", key=f"lsf_plog_{k}"):
                items = [it for it in (PS.log_item(x, book) for x in t["legs"]) if it]
                try:
                    res = TB.log_selection(items, "Parlay", 0.0, float(stake), int(price), True, "long-shot-finder",
                                           day, ticket=f"SGP {t.get('game')} {day}", book=book)
                    st.success("Logged." if res.get("ticket") else "Nothing logged (a leg had no line).")
                except Exception as exc:                        # noqa: BLE001
                    st.error(f"Couldn't log it ({type(exc).__name__}: {str(exc)[:140]}).")

with tab_s:
    if sp and not b["singles"]:
        st.info("No rung is worth its price right now.")
    elif b["singles"]:
        df = pd.DataFrame([{"Log": False, "Time": r.get("time") or "", "Pick": r.get("pick"),
                            "Price": f"{float(r['Price']):+.0f}", "Honest chance": f"{float(r['Honest chance']):.0%}",
                            "Book says": f"{float(r.get('Book says') or 0):.0%}",
                            "Value per $1": f"{float(r['EV per $1']):+.2f}",
                            "Tested": "✅" if r.get("tested") else ""} for r in b["singles"]])
        ed = st.data_editor(df, hide_index=True, width="stretch", key="lsf_singles",
                            disabled=[c for c in df.columns if c != "Log"])
        s1, s2 = st.columns([1, 2])
        stake = s1.number_input("Stake per single $", min_value=0.5, value=5.0, step=0.5, key="lsf_ss")
        import card_links as CL                                 # Dec 1 (owner): every player and game, one tap
        CL.card_picker(CL.card_entries([dict(r, sport=r.get("sport") or sp) for r in b["singles"]]),
                       key="lsf_cards", open_fn=CL.open_any, fmt=lambda e: e["_label"],
                       label="🃏 Open a player or game card", placeholder="Choose a player or a game")
        pick = [b["singles"][i] for i in range(len(b["singles"])) if bool(ed.iloc[i]["Log"])]
        st.caption("Honest chance = the model's chance after the tail correction and the long shots' own record. ✅ "
                   "Tested = a market whose long shots have made money in testing.")
        if s2.button(f"📝 Log {len(pick)} single(s)", disabled=not pick, key="lsf_slog"):
            items = [it for it in (PS.log_item(r, book) for r in pick) if it]
            try:
                res = TB.log_selection(items, "Singles", float(stake), 0.0, None, True, "long-shot-finder", day,
                                       book=book)
                st.success(f"Logged {len(res.get('singles') or [])}"
                           + (f"; {res['skipped']} already logged." if res.get("skipped") else "."))
            except Exception as exc:                            # noqa: BLE001
                st.error(f"Couldn't log them ({type(exc).__name__}: {str(exc)[:140]}).")

with tab_r:
    rec = PS.record(_hist(day))
    if not (rec["s_n"] or rec["p_n"]):
        st.info("No graded boards yet — the first ones are graded the morning after their games.")
    else:
        C.kpi_row([{"icon": "🎯", "value": f"{rec['s_w']}–{rec['s_n'] - rec['s_w']}", "label": "Singles"},
                   {"icon": "💵", "value": f"{rec['s_units']:+.1f} u", "label": "Singles, 1 u each"},
                   {"icon": "🎟️", "value": f"{rec['p_won']}–{rec['p_n'] - rec['p_won']}", "label": "Parlays"},
                   {"icon": "😬", "value": str(rec["p_near"]), "label": "One leg short"}])
        if rec["legs"]:
            st.caption(f"Parlay legs: {rec['legs_hit']} of {rec['legs']} hit; the honest chances expected "
                       f"{rec['legs_expected']:.1f}. Every board pick counts the first time it was shown, one unit "
                       "each at its price. Long shots swing hard — judge after 100+ singles.")
