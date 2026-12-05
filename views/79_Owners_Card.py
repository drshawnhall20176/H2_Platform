"""
79_Owners_Card.py -- the Owner's card (Dec 1): every pick the tool suggests today with the conductor's call on it, and
one button to log the ones he takes. Owner Office only. Rules: owner_card.py.

Owner: "see all the suggested picks the tool is making labeled appropriately so I can make owner bets easily and
seamlessly based off what the conductor is stating ... executives do not have much time to do analysis."
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, datetime

import pandas as pd
import pytz
import streamlit as st

import components as C
import focus_list as FL
import owner_card as OC
import todays_best as TB

ET = pytz.timezone("US/Eastern")
C.base_css()
C.page_header("📋", "Owner's card",
              "Every pick the tool is suggesting today, with the conductor's call — bet, small test, paper or skip")
C.tracked_groups_pair("Card picks")                             # Dec 5 (owner): the total record and yesterday's
_now = datetime.now(ET)
day = _now.date().isoformat()


@st.cache_data(ttl=300, show_spinner="Reading today's boards…", max_entries=4)
def _boards(d):
    import customer_today as CT
    props = TB.collect(d, list(CT.PROPS_SPORTS)).get("rows") or []
    reads = []
    for sp in CT.PROPS_SPORTS:
        try:
            reads += [dict(r, sport=r.get("sport") or sp) for r in TB.load_reads(sp, d)]
        except Exception:                                       # noqa: BLE001
            pass
    props = FL.merge_props(reads, props)
    try:
        winners = TB.winner_rows(d)
    except Exception:                                           # noqa: BLE001
        winners = []
    return props, winners


@st.cache_data(ttl=3600, show_spinner="Reading each market's record…", max_entries=2)
def _guide(d):
    import market_guide as MG
    import shutoff as SO
    return MG.guide(date.fromisoformat(d), is_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))


@st.cache_data(ttl=600, show_spinner="Setting tonight's card…", max_entries=2)
def _orders(d):
    import orders as OR
    return OR.build(d)


def _decisions():
    """Today's conductor calls; with the auto-conductor on, any order still open is decided first."""
    import orders as OR
    try:
        if OR.auto_on():
            allo, lane = _orders(day)
            OR.auto_decide(day, allo, lane)
    except Exception:                                           # noqa: BLE001 -- the card never depends on it
        pass
    return OR.load(day)


try:
    props, winners = _boards(day)
except Exception as exc:                                        # noqa: BLE001
    st.warning(f"The boards couldn't be read just now ({type(exc).__name__}). Try again in a minute.")
    st.stop()
try:
    guide = _guide(day)
except Exception:                                               # noqa: BLE001
    guide = []
decisions = _decisions()
try:
    import shutoff as SO
    owner_paused = SO.owner_paused()
except Exception:                                               # noqa: BLE001
    owner_paused = {}

listed = FL.build(props, winners, kinds=FL.KINDS, parse_time=C._kick_dt)
# a paper rule its record promoted to Live test is a bet now (the Test list's rule, same source)
try:
    import rule_scoreboard as RS
    _rules = RS.by_key(RS.load())
    for r in listed:
        _rr = _rules.get(RS.row_rule_key(r) or "")
        if _rr and _rr.get("stage") in ("Live test", "Proven") and r["kind"] in (FL.GAP, FL.TRACK):
            r["kind"] = FL.BET
            r["what"] = f"{_rr.get('label') or 'Rule'} — moved to {_rr['stage']} by its record"
except Exception:                                               # noqa: BLE001
    pass


def _begun(r):
    k = C._kick_dt(r.get("time"))
    try:
        return k is not None and k <= _now
    except TypeError:
        return False


rows = OC.build([r for r in listed if not _begun(r)], guide, decisions, owner_paused)
extra = OC.extra_card_rows(decisions, rows)
paused = OC.paused_today(decisions, owner_paused)

n = {c: sum(1 for r in rows + extra if r["call"] == c) for c in OC.CALLS}
C.kpi_row([{"icon": "🟢", "value": str(n[OC.BET]), "label": "Bet"},
           {"icon": "🟡", "value": str(n[OC.TEST]), "label": "Small test"},
           {"icon": "📝", "value": str(n[OC.PAPER]), "label": "Paper"},
           {"icon": "⛔", "value": str(n[OC.SKIP]), "label": "Skip"}])
st.markdown("🎼 " + OC.headline(rows + extra, paused))

c1, c2 = st.columns([3, 1])
show = c1.pills("Show", list(OC.CALLS), selection_mode="multi", default=list(OC.DEFAULT_SHOW), key="oc_show",
                help="🟢 Bet: on tonight's card or a proven market — full stake. 🟡 Small test: a market still proving "
                     "itself — half stake. 📝 Paper: track only. ⛔ Skip: its market is paused or losing.") \
    or list(OC.DEFAULT_SHOW)


def _unit_default() -> float:
    try:
        import betlog as B
        import model_store as MS
        import progression as P
        s = dict(P.DEFAULTS, **(MS.get_setting(P.SETTINGS_KEY, {}) or {}))
        return float(P.plan(s, B.list_bets()).get("unit") or 10.0)
    except Exception:                                           # noqa: BLE001
        return 10.0


unit = c2.number_input("1 unit = $", min_value=0.5, value=round(_unit_default(), 2), step=0.5, key="oc_unit",
                       help="From your Progression plan (1% of the bankroll). Change it here for today if you like.")

view = [r for r in rows if r["call"] in show]
if not view and not (OC.BET in show and extra):
    st.info("Nothing to show for these calls right now. Boards rebuild every hour as the books post lines — and "
            "no pick is an answer too.")
else:
    df = pd.DataFrame([{"Log": r["call"] == OC.BET, "Time": r.get("time") or "", "Call": r["call"],
                        "Sport": r.get("sport"), "Pick": r.get("pick"),
                        "Price": "—" if r.get("price") is None else f"{r['price']:+.0f}",
                        "Stake $": OC.stake_dollars(r["units"], unit), "Why": r["why"]} for r in view])
    edited = st.data_editor(
        df, hide_index=True, width="stretch", key="oc_table", disabled=["Time", "Call", "Sport", "Pick", "Price", "Why"],
        column_config={"Log": st.column_config.CheckboxColumn("Log", help="Tick the bets you placed"),
                       "Stake $": st.column_config.NumberColumn("Stake $", min_value=0.0, step=0.5, format="$%.2f"),
                       "Why": st.column_config.TextColumn("Why (the conductor)", width="large")})
    st.caption("🟢 rows come pre-ticked at full stake. Place them at your book, untick anything you skipped, fix any "
               "stake, then log. Prices are the boards' — if your slip differs, fix it in the Bet Log.")

    picked = [(view[i], float(edited.iloc[i]["Stake $"] or 0)) for i in range(len(view)) if bool(edited.iloc[i]["Log"])]
    import my_books as MB
    book = MB.book()
    items = []
    for r, stake in picked:
        it = FL.log_item(r, book)
        if it and stake > 0:
            items.append((it, stake))
    if picked and len(items) < len(picked):
        st.warning(f"{len(picked) - len(items)} of the ticked picks have no line, price or stake to log — log those "
                   "in the Bet Log by hand.")
    blocked = False
    if items:                                                   # My Coach checks the ticket before it's logged
        try:
            import betlog as _B
            import coach as _CO
            import log_ui as _LU
            _chk = _CO.ticket_check([i for i, _ in items], "Singles", max(s for _, s in items), 0.0, None,
                                    _B.list_bets(), day, tag_records_for=_LU._tag_records)
            blocked = _LU.show_check(_chk, "oc_log")
        except Exception as _exc:                               # noqa: BLE001 -- the coach never blocks by failing
            st.caption(f"(Coach check unavailable: {type(_exc).__name__})")
    total = sum(s for _, s in items)
    if st.button(f"📝 Log {len(items)} bet(s) · ${total:,.2f}", type="primary", disabled=not items or blocked,
                 key="oc_log_go"):
        logged = skipped = 0
        try:
            by_stake = {}
            for it, s in items:
                by_stake.setdefault(s, []).append(it)
            for s, its in by_stake.items():
                res = TB.log_selection(its, "Singles", s, 0.0, None, True, "owners-card", day, book=book)
                logged += len(res.get("singles") or [])
                skipped += res.get("skipped") or 0
            st.success(f"Logged {logged} bet(s)" + (f"; {skipped} already in the Bet Log were skipped." if skipped
                                                    else ".") + " The nightly review settles them.")
        except Exception as exc:                                # noqa: BLE001
            st.error(f"Logged {logged} before an error ({type(exc).__name__}: {str(exc)[:160]}) — check the Bet Log.")

if extra and OC.BET in show:
    st.markdown("**Also on tonight's card**")
    _cl.auto_table(pd.DataFrame([{"Call": r["call"], "Sport": r["sport"], "Pick": r["pick"],
                                "Price": "—" if r.get("price") is None else f"{float(r['price']):+.0f}",
                                "Stake": r.get("stake_text") or "", "Why": r["why"]} for r in extra]),
                 hide_index=True, width="stretch")
    st.caption("Pocket plays and Core picks not on the boards' list — log them from Pocket Plays or the player card.")

# Dec 1 (owner): the long-shot finder's side bets, one glance -- they're logged on their own page
try:
    import pocket_sgp as PS
    import pick_ledger as _PL
    from datetime import timezone as _tz

    @st.cache_data(ttl=600, show_spinner=False, max_entries=2)
    def _side(d):
        rows = []
        for _sp in PS.SPORTS:
            rows += [r for r in PS.ladder(_sp, d)
                     if not _PL.started(d, {"time": r.get("time")}, datetime.now(_tz.utc))]
        by = {}
        for r in rows:
            by.setdefault(r.get("sport"), []).append(r)
        out = {"singles": [], "parlays": []}
        for _rows in by.values():
            bb = PS.board(_rows)
            out["singles"] += bb["singles"]
            out["parlays"] += bb["parlays"]
        out["singles"].sort(key=lambda r: -(r.get("EV per $1") or 0))
        out["parlays"].sort(key=lambda t: -(t.get("ev") or 0))
        return out
    _sb = _side(day)
    if _sb["singles"] or _sb["parlays"]:
        st.markdown(f"**🎰 Side bets tonight** — {len(_sb['singles'])} long-shot singles · {len(_sb['parlays'])} "
                    "same-game parlays (pocket stakes; full list and logging on **Long-shot finder**)")
        for _t in _sb["parlays"][:2]:
            st.caption(f"🎟️ {_t.get('time') or ''} · {_t.get('game')}: "
                       + " + ".join(str(x.get('pick')) for x in _t["legs"])
                       + f" — legs multiplied {_t['american']:+d}; worth it at {_t['fair_american']:+d}+")
        for _r in _sb["singles"][:3]:
            st.caption(f"🎯 {_r.get('pick')} {float(_r['Price']):+.0f} · honest {float(_r['Honest chance']):.0%}")
except Exception:                                               # noqa: BLE001 -- the card never depends on it
    pass

with st.expander("🔎 Want to look closer?"):
    st.caption("Everything a member sees is still yours: the sport desks, game and player cards, and Best Bets in the "
               "sidebar. For the full numbers behind this card — live book prices, line moves, the coach's grade — open "
               "the **Test list**. For the reasons behind a pause or tonight's card, open **Morning orders**.")
    if rows:
        import card_links as CL
        labels = [f"{r.get('time') or ''} · {r['sport']} · {r['pick']}" for r in rows]
        # Dec 1 (owner: "there is no way to clear the open player selection"): the card opens once, when a pick is
        # chosen -- not again on every click elsewhere on the page -- and the box clears itself after
        def _oc_chosen():
            st.session_state["_oc_open_now"] = st.session_state.get("oc_open")
            st.session_state["oc_open"] = None

        st.selectbox("Open a pick's player or game card", range(len(rows)), index=None,
                     format_func=lambda k: labels[k], key="oc_open", placeholder="Choose a pick", on_change=_oc_chosen)
        i = st.session_state.pop("_oc_open_now", None)
        if i is not None and i < len(rows):
            r = rows[i]
            try:
                if r.get("open_as") == "game":
                    CL.open_game(lambda x: r["sport"])(r["src"])
                else:
                    CL.open_player(r["sport"])(r["src"])
            except Exception as exc:                            # noqa: BLE001
                st.caption(f"(Couldn't open the card: {type(exc).__name__})")
