"""
🧠 CTO Picks (Dec 7, owner: "a tab called CTO picks where you and I can track your picks and track over time (adds a fun
element and make you have skin in the game)"). Owner Office only. The CTO's picks are Bet Log tickets or singles whose
name or notes start with "CTO"; the Bet Log's own grader settles them. Owner bets never leave this page.
"""
import pandas as pd
import streamlit as st

import betlog as BL
import components as C
import cto_picks as CP

C.base_css()
C.page_header("🧠", "CTO picks",
              "The CTO's own picks — platform aside, on the merits — graded like any bet. AI vs. human, one ticket at a "
              "time.")
st.caption(f"A CTO pick is any Bet Log ticket or single whose name or notes start with **{CP.TAG}** (for example "
           f"\"CTO Parlay — …\"). Log it in the Bet Log; it settles itself. Since {CP.SINCE}.")

try:
    bets = BL.list_bets()
except Exception as exc:                                        # noqa: BLE001
    st.error(f"Couldn't read the Bet Log ({type(exc).__name__}).")
    st.stop()

# --------------------------------------------------------------------------- Dec 7: the CTO's own record
import pandas as _pd
from datetime import datetime as _dt
import pytz as _pytz

_today = _dt.now(_pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
_yd = C.yesterday_et()
st.markdown("### 🧠 The CTO's record")
_subs = CP.submissions(_today)
if _subs:
    _last = _subs[-1]
    _at = _dt.fromisoformat(_last["at"]).astimezone(_pytz.timezone("US/Eastern"))
    st.success(f"🔔 Today's CTO picks are in — submitted {_at:%-I:%M %p} ET: {_last['singles']} single(s)"
               + (f", {_last['entries']} pick'em entr{'y' if _last['entries'] == 1 else 'ies'}" if _last.get("entries")
                  else "") + ".")
else:
    st.caption("No CTO picks submitted for today yet.")
_tot_s, _yd_s = CP.ledger_record(CP.LEDGER_SINCE, _yd), CP.ledger_record(_yd, _yd)
_tot_p, _yd_p = CP.ledger_record(CP.LEDGER_SINCE, _yd, CP.KIND_PICKEM), CP.ledger_record(_yd, _yd, CP.KIND_PICKEM)
C.record_pair(_tot_s, _yd_s, _yd, total_label=f"Singles ({C.since_label(CP.LEDGER_SINCE)})",
              total_help="One unit a single at the price posted before the game, graded from the box score.")
C.record_pair(_tot_p, _yd_p, _yd, total_label=f"Pick'em legs ({C.since_label(CP.LEDGER_SINCE)})",
              total_help="Every leg of the CTO's 6-pick entries, at the 6-pick break-even price (-122).")
_rows = [dict(r, Type="single") for r in CP.ledger_rows(_today)] + \
        [dict(r, Type=f"{r.get('app')} leg") for r in CP.ledger_rows(_today, CP.KIND_PICKEM)]
if _rows:
    st.markdown("**Today's CTO picks**")
    st.dataframe(_pd.DataFrame([{"Type": r["Type"], "Pick": r.get("pick"), "Game": r.get("game"),
                                 "Price": r.get("price"), "Posted": str(r.get("first_seen") or "")[11:16] + "Z",
                                 "Result": r.get("result") or "open"} for r in _rows]),
                 hide_index=True, width="stretch")
for _e in CP.entry_results(_yd):
    st.caption(f"Yesterday's {_e['app']} entry: {_e['hits']} of {_e['hits'] + _e['misses']} hit"
               + (f", {_e['pushes']} push" if _e["pushes"] else "") + (f", {_e['open']} open" if _e["open"] else ""))
st.divider()
st.markdown("### 💵 Your money on CTO picks")

sp = CP.split(bets)
cto, me = sp["cto"], sp["owner"]
yd = C.yesterday_et()
t_all, t_yd = CP.tally(cto), CP.tally(cto, yd)
o_all = CP.tally(me)
legs = CP.leg_record(bets, cto)


def _rec(t):
    return f"{t['w']}–{t['l']}" + (f"–{t['p']}" if t["p"] else "")


def _money(t):
    return "—" if not t["staked"] else f"{t['pnl']:+,.2f} on ${t['staked']:,.0f} ({t['roi']:+.0%})"


c1, c2, c3, c4 = st.columns(4)
c1.metric("CTO tickets (total)", _rec(t_all), _money(t_all) if t_all["staked"] else None)
c2.metric(f"Yesterday ({yd[5:]})", _rec(t_yd) if t_yd["n"] else "—",
          _money(t_yd) if t_yd["staked"] else None)
c3.metric("CTO reads (every leg)", f"{legs['w']}–{legs['l']}" + (f"–{legs['p']}" if legs["p"] else ""),
          None if not (legs["w"] + legs["l"]) else f"{legs['w'] / (legs['w'] + legs['l']):.0%} right")
c4.metric("You, same stretch", _rec(o_all), _money(o_all) if o_all["staked"] else None)
st.caption("Tickets: a parlay or entry counts once (a Flex that paid back part of the stake is still a loss in W–L; "
           "the money is what it paid). Reads: every leg on its own — how often the CTO's calls were right. "
           "\"You\": your other Bet Log bets since the CTO's first pick.")

if not cto:
    st.info("No CTO picks logged yet.")
    st.stop()

rows = []
for b in sorted(cto, key=lambda x: str(x.get("slate_date") or ""), reverse=True):
    head = BL.is_parlay_header(b)
    lg = CP.legs_of(bets, BL._ticket(b)) if head else []
    lw = sum(BL._result(x) == "win" for x in lg)
    rows.append({"Date": str(b.get("slate_date") or "")[:10], "Pick": BL._ticket(b) or BL.bet_label(b),
                 "Book": b.get("book") or "", "Odds": b.get("entry_odds"), "Stake": b.get("stake"),
                 "Legs hit": f"{lw} of {len(lg)}" if lg else "", "Result": BL._result(b) or "open",
                 "P&L": BL.bet_pnl(b), "Real money": "yes" if b.get("is_real_bet") not in (False, 0) else "paper"})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
             column_config={"P&L": st.column_config.NumberColumn(format="$%+.2f"),
                            "Stake": st.column_config.NumberColumn(format="$%.2f")})

for b in [x for x in cto if BL.is_parlay_header(x)][:10]:
    lg = CP.legs_of(bets, BL._ticket(b))
    with st.expander(f"{BL._ticket(b)} · {str(b.get('slate_date') or '')[:10]} · {BL._result(b) or 'open'}"):
        st.dataframe(pd.DataFrame([{"Player": x.get("player"), "Market": x.get("market"), "Side": x.get("side"),
                                    "Line": x.get("line"), "Result": BL._result(x) or "open"} for x in lg]),
                     hide_index=True, width="stretch")
        if b.get("notes"):
            st.caption(str(b.get("notes")))
