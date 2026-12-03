"""
81_Options.py -- 📥 Options for you (Dec 1, owner: "it should find and present options to me"). The executive
assistant's inbox: every choice the conductor can't make for him, ready to act on, with a default. Owner Office only.
Rules: options.py.
"""
from datetime import datetime, timezone

import pytz
import streamlit as st

import components as C
import options as OP

ET = pytz.timezone("US/Eastern")
C.base_css()
C.page_header("📥", "Options for you", "What only you can do today — found, ranked and ready to tap")
_now = datetime.now(ET)
day = _now.date().isoformat()
st.caption("Your assistant's inbox. Each item comes with its choices and a **default** (what happens if you don't "
           "answer — usually nothing). A bet is written to your Bet Log only when you press its button, at the book "
           "and price you chose; nothing is placed or posted for you.")


@st.cache_data(ttl=300, show_spinner="Reading today's card…", max_entries=2)
def _card(d):
    import orders as OR
    import owner_card as OC
    try:
        if OR.auto_on():
            allo, lane = OR.build(d)
            OR.auto_decide(d, allo, lane)
    except Exception:                                           # noqa: BLE001
        pass
    return OC.today(d, datetime.now(ET))


@st.cache_data(ttl=600, show_spinner=False, max_entries=2)
def _side(d):
    import pick_ledger as PL
    import pocket_sgp as PS
    by = {}
    for sp in PS.SPORTS:
        try:
            rows = [r for r in PS.ladder(sp, d) if not PL.started(d, {"time": r.get("time")}, datetime.now(timezone.utc))]
        except Exception:                                       # noqa: BLE001
            rows = []
        if rows:
            by[sp] = rows
    out = {"singles": [], "parlays": []}
    for rows in by.values():
        b = PS.board(rows)
        out["singles"] += b["singles"]
        out["parlays"] += b["parlays"]
    out["singles"].sort(key=lambda r: -(r.get("EV per $1") or 0))
    out["parlays"].sort(key=lambda t: -(t.get("ev") or 0))
    return out


@st.cache_data(ttl=3600, show_spinner=False, max_entries=2)
def _guide(d):
    from datetime import date
    import market_guide as MG
    import shutoff as SO
    return MG.guide(date.fromisoformat(d), is_off=lambda sp, mk: SO.is_off(sp, mk, "money", manual=False))


@st.cache_data(ttl=600, show_spinner=False, max_entries=256)
def _series(sport, player, market):
    import line_history as LH
    try:
        return LH.line_series(sport, player, market)
    except Exception:                                           # noqa: BLE001
        return []


def _prices(r):
    src = r.get("src") or {}
    player = r.get("player") or src.get("player")
    market = r.get("market") or src.get("market")
    side = r.get("side") or src.get("side")
    if not (player and market and r.get("sport")):
        return []
    return OP.best_prices(_series(r["sport"], player, market), r.get("line"), side)


def _unit():
    try:
        import betlog as B
        import model_store as MS
        import progression as P
        s = dict(P.DEFAULTS, **(MS.get_setting(P.SETTINGS_KEY, {}) or {}))
        return float(P.plan(s, B.list_bets()).get("unit") or 10.0)
    except Exception:                                           # noqa: BLE001
        return 10.0


import book_accounts as BA
import my_books as MB

accounts = BA.load()
try:
    rows, extra, paused = _card(day)
except Exception as exc:                                        # noqa: BLE001
    rows, extra, paused = [], [], {}
    st.caption(f"(Today's card couldn't be read: {type(exc).__name__})")
try:
    import betlog as B
    per_book = BA.per_book(B.list_bets())
except Exception:                                               # noqa: BLE001
    per_book = {}
try:
    import promos as PR
    import sports
    promos_today = PR.on_today(_now.date(), [s.key for s in sports.enabled_sports() if sports.in_season(s.key)])
except Exception:                                               # noqa: BLE001
    promos_today = []
try:
    import orders as OR
    import shutoff as SO
    judg = OP.judgment_options(_guide(day), OR.load(day), SO.owner_paused(), OP.half_markets())
except Exception:                                               # noqa: BLE001
    judg = []

opts = (OP.bet_options(rows, accounts, _unit(), _prices)
        + OP.side_options(_side(day), accounts, _prices, MB.book(), unit=_unit())
        + OP.book_options(accounts, per_book, promos_today, _now.date())
        + judg)
answers = OP.load(day)
cnt = OP.counts(opts, answers)
C.kpi_row([{"icon": OP.SECTIONS[s].split()[0], "value": str(cnt[s]), "label": OP.SECTIONS[s].split(" ", 1)[1]}
           for s in ("bets", "side", "books", "judgment")])


def _log(o, ch):
    """Writes the chosen bet to the Bet Log at the chosen book and price."""
    import todays_best as TB
    r = o["row"]
    if o["section"] == "side":
        import pocket_sgp as PS
        if ch.get("parlay"):
            items = [it for it in (PS.log_item(x, ch.get("book") or MB.book()) for x in r["legs"]) if it]
            return TB.log_selection(items, "Parlay", 0.0, float(ch["stake"]), int(ch["price"]), True, "options", day,
                                    ticket=f"SGP {r.get('game')} {day}", book=ch.get("book") or MB.book())
        it = PS.log_item(r, ch["book"])
    else:
        import focus_list as FL
        it = FL.log_item(r, ch["book"])
    if not it:
        return {"singles": [], "skipped": 0}
    it = dict(it, price=float(ch["price"]), book=ch["book"])
    return TB.log_selection([it], "Singles", float(ch["stake"]), 0.0, None, True, "options", day, book=ch["book"])


def _card_box(o, i):
    done = answers.get(o["id"])
    with st.container(border=True):
        st.markdown(f"**{o['title']}**" + (f" · {o['time']}" if o.get("time") else ""))
        st.caption(o.get("why") or "")
        if o.get("detail"):
            st.caption(o["detail"])
        if done:
            st.caption(f"✅ You chose: {done.get('label')} ({str(done.get('at') or '')[11:16]} UTC)")
            return
        keys = [c["key"] for c in o["choices"]]
        lab = {c["key"]: c["label"] + (" ← default" if c["key"] == o.get("default") else "") for c in o["choices"]}
        pick = st.radio("Choice", keys, format_func=lab.get, key=f"op_{i}", horizontal=True,
                        index=keys.index(o["default"]) if o.get("default") in keys else 0,
                        label_visibility="collapsed")
        ch = next(c for c in o["choices"] if c["key"] == pick)
        if ch.get("parlay"):
            ch = dict(ch, price=int(st.number_input("Your slip's price", value=int(ch["price"] or 100), step=50,
                                                    key=f"op_px_{i}")))
            if o["row"].get("fair_american") and ch["price"] < o["row"]["fair_american"]:
                st.warning(f"At {ch['price']:+d} it isn't worth it at the model's numbers (needs "
                           f"{o['row']['fair_american']:+d}+).")
        go = "📝 Log it" if ch.get("stake") and o["section"] in ("bets", "side") else "Save"
        if st.button(go, key=f"op_go_{i}", type="primary" if go != "Save" else "secondary"):
            if ch.get("page"):
                OP.answer(day, o, ch)
                st.switch_page(ch["page"])
            if ch.get("stake") and o["section"] in ("bets", "side"):
                try:
                    res = _log(o, ch)
                    n = len(res.get("singles") or []) + (1 if res.get("ticket") else 0)
                    if not n and not res.get("skipped"):
                        st.error("Nothing was logged (no line or price for it) — log it in the Bet Log by hand.")
                        return
                    st.success("Logged." if n else "Already in your Bet Log.")
                except Exception as exc:                        # noqa: BLE001
                    st.error(f"Couldn't log it ({type(exc).__name__}: {str(exc)[:140]}).")
                    return
            if OP.answer(day, o, ch):
                st.rerun()


for sec, title in OP.SECTIONS.items():
    if sec == "people":
        continue
    grp = [o for o in opts if o["section"] == sec]
    open_n = sum(o["id"] not in answers for o in grp)
    with st.expander(f"{title} — {open_n} open" + (f" of {len(grp)}" if len(grp) != open_n else ""),
                     expanded=open_n > 0 and sec in ("bets", "side", "judgment")):
        if not grp:
            st.caption({"bets": "No 🟢 or 🟡 picks on the card right now — they come once the books post lines.",
                        "side": "No long shots worth their price yet — the long-shot scan prices the ladders every few "
                                "hours.",
                        "books": "Nothing to fix.", "judgment": "Nothing outside the conductor's rules today."}[sec])
        for o in grp:
            _card_box(o, opts.index(o))

# Dec 1 (owner: "strictly for the Discord ... pull the marketing thread to drive engagement"): King of the Court days
if any("King of the Court" in str(p.get("name") or "") for p in promos_today):
    import kotc as KOTC
    with st.expander("📣 For the Discord — 👑 King of the Court tonight", expanded=True):
        snap = {}
        try:
            import model_store as _MS
            snap = _MS.get_setting(KOTC.SNAP_KEY.format(day=day), None) or {}
        except Exception:                                       # noqa: BLE001
            pass
        txt = KOTC.post_text(_now.strftime("%a %b %-d"), snap, KOTC.last_graded(day)) if snap.get("rows") else ""
        if txt:
            st.caption("Ready to post: copy it into the channel. Every Tuesday's board is graded the next morning, so "
                       "the next post carries a receipt.")
            st.code(txt, language=None)
            st.caption(f"Board as of {datetime.fromtimestamp(float(snap.get('ts') or 0), ET):%-I:%M %p} — it refreshes "
                       "whenever the table is opened (at most every 30 minutes).")
        else:
            st.caption("Tonight's board hasn't been computed yet — open the table once and the post appears here.")
        if st.button("Open King of the Court →", key="op_kotc"):
            st.session_state["sport"] = "NBA"
            st.session_state["_goto_page"] = "hot_hand_engine"
            st.rerun()

with st.expander("👥 Cappers & members"):
    st.markdown("**Capper picks from Discord** — paste the messages; I'll match each line to tonight's board.")
    names = []
    try:
        import league as LG
        names = LG.cappers()
    except Exception:                                           # noqa: BLE001
        pass
    if not names:
        st.caption("Add a capper on **Capper league** first.")
    else:
        c1, c2 = st.columns([1, 2])
        who = c1.selectbox("Capper", names, key="op_capper")
        sp = c2.pills("Sport", ["NBA", "NHL", "NFL", "NCAAF", "NCAAMB"], default="NBA", key="op_csport") or "NBA"
        txt = st.text_area("Paste", key="op_paste", height=120,
                           placeholder="e.g.  Brunson over 26.5 pts -115\n      Embiid u 11.5 reb")
        if txt.strip():
            import todays_best as TB
            reads = [r for r in (TB.load_reads(sp, day) or []) if r.get("player")]
            got = OP.parse_picks(txt, reads)
            for k, g in enumerate(got):
                r = g["read"]
                if r is None:
                    st.caption(f"❓ Couldn't match: “{g['line_text']}” — enter it on Capper league.")
                    continue
                side = g["side"] or "Over"
                price = g["price"] or -110
                line = g["line"] if g["line"] is not None else r.get("line")
                cc1, cc2 = st.columns([4, 1])
                cc1.markdown(f"“{g['line_text']}” → **{r['player']} {r['market']} {side} {float(line):g}** "
                             f"({price:+d}){'' if g['side'] else ' · side guessed: Over'}"
                             f"{'' if g['price'] else ' · price assumed -110'}")
                if cc2.button("🔒 Lock", key=f"op_lock_{k}"):
                    res = LG.add_pick(who, day, r, side, price, line)
                    cc2.caption({"ok": "Locked", "dupe": "Already in", "started": "Game started",
                                 "bad": "Check it"}[res])
    st.divider()
    st.markdown("**Members' poll** — copy into Discord; tally the reactions on **Risk desk** later.")
    poll = OP.poll_text(rows, day)
    if poll:
        st.code(poll, language=None)
    else:
        st.caption("No 🟢 or 🟡 picks to poll on yet.")
