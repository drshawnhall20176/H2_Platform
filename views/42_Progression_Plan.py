"""
Progression Plan — the slow-build framework for running the platform as a business (Nov 3). Owner only.

Reads the Bet Log (real-money bets only, every sport) against a plan the owner sets once: starting bankroll and date,
unit size as a share of the bankroll, target ROI and the monthly income goal. Shows which stage the record has earned
(Prove -> Scale -> Go), the gates still open, the bankroll path, month-by-month results, discipline checks and the
math behind the income goal. The Bet Log stays the ledger; nothing is entered twice. Numbers: progression.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime

import pandas as pd
import pytz
import plotly.graph_objects as go
import streamlit as st

import betlog as B
import components as C
import model_store as MS
import progression as P

C.base_css()
C.page_header("🧭", "Progression Plan",
              "Build it slowly: flat stakes on quality singles, judged by the month, with stakes going up only "
              "after the record earns it.")

saved = MS.get_setting(P.SETTINGS_KEY, {}) or {}
s = dict(P.DEFAULTS, **saved)

with st.expander("⚙️ Your plan", expanded=not saved):
    with st.form("prog_plan"):
        c1, c2, c3 = st.columns(3)
        start_bankroll = c1.number_input("Starting bankroll ($)", min_value=0.0, value=float(s["start_bankroll"]), step=100.0)
        start_date = c2.date_input("Plan start date", value=pd.to_datetime(s["start_date"]).date())
        unit_pct = c3.number_input("Unit (% of bankroll per bet)", min_value=0.25, max_value=5.0,
                                   value=float(s["unit_pct"]) * 100, step=0.25) / 100
        c4, c5, c6 = st.columns(3)
        monthly_goal = c4.number_input("Monthly income goal ($)", min_value=0.0, value=float(s["monthly_goal"]), step=250.0)
        target_roi = c5.number_input("Target ROI (%)", min_value=0.5, max_value=10.0,
                                     value=float(s["target_roi"]) * 100, step=0.5) / 100
        bets_pm = c6.number_input("Singles per month", min_value=10, max_value=2000, value=int(s["bets_per_month"]), step=10)
        scaled_from = st.text_input("Scaling started (YYYY-MM, leave blank until you reach Stage 2)",
                                    value=str(s.get("scaled_from") or ""))
        if st.form_submit_button("Save plan"):
            new = {"start_bankroll": start_bankroll, "start_date": start_date.isoformat(), "unit_pct": unit_pct,
                   "monthly_goal": monthly_goal, "target_roi": target_roi, "bets_per_month": int(bets_pm),
                   "scaled_from": scaled_from.strip() or None, "transfers": s.get("transfers") or []}
            if MS.save_setting(P.SETTINGS_KEY, new):
                st.success("Saved.")
                s = dict(P.DEFAULTS, **new)
            else:
                st.error("Couldn't save the plan.")

try:
    bets = B.list_bets(is_real_bet=True)
except Exception:                                               # noqa: BLE001
    bets = []
r = P.plan(s, bets)

STAGES = {1: ("1 · Prove", "Small flat stakes until 1,000 settled singles show a real edge."),
          2: ("2 · Scale", "Stakes follow the bankroll. Hold here until a year of months supports the income goal."),
          3: ("3 · Go", "The record supports the income goal at this size.")}
name, why = STAGES[r["stage"]]
st.markdown(f"### Stage {name}")
st.caption(why)


def _md(text: str) -> str:
    """Nov 28: Streamlit reads $...$ in markdown as a math formula -- the bankroll and goal lines rendered as italic
    letters. Every dollar sign shown as text is escaped."""
    return text.replace("$", "\\$")


def _pct(x, sign=False):
    return "—" if x is None else (f"{x:+.1%}" if sign else f"{x:.0%}")


# Nov 6: the bankroll as money in the book -- start + betting profit + deposits - withdrawals -- and both stake sizes
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Bankroll (in the book)", f"${r['bankroll']:,.2f}", f"{r['profit']:+,.2f} betting profit", )
m2.metric("Single unit", f"${r['unit']:,.2f}", f"{s['unit_pct']:.2%} of bankroll", delta_color="off")
m3.metric("Parlay unit", f"${r['parlay_unit']:,.2f}", f"{s['unit_pct'] * P.PARLAY_UNIT_SHARE:.2%} of bankroll",
          delta_color="off")
m4.metric("Singles ROI", _pct(r["singles_roi"], True), f"{r['singles']} settled", delta_color="off")
m5.metric("Largest drawdown", _pct(r["max_dd"]) if r["path"] else "—")
_withdrawn = r["moved"] - r["adjusted"]
st.caption(_md(f"Bankroll = starting ${float(s['start_bankroll']):,.2f} {r['profit']:+,.2f} betting profit"
           + (f" {_withdrawn:+,.2f} moved in/out" if _withdrawn else "")
           + (f" {r['adjusted']:+,.2f} balance adjustments" if r["adjusted"] else "")
           + f". Above your starting bankroll: **${r['above_start']:,.2f}** — what you could withdraw and still "
             "be at the plan's starting size. Stakes are figured from what's in the book, so record withdrawals below."))

# Nov 28 (owner: "the bankroll needs to balance"): what the sportsbooks should show right now, and a way to make the
# plan agree with them
_op = r["open"]
st.markdown(_md(f"**What your sportsbooks should show right now: ${r['cash_expected']:,.2f}** — the bankroll less "
                f"${_op['staked']:,.2f} tied up in {_op['n']} open bet(s) (a book takes the stake out when it's placed; "
                "the plan counts it when it settles)."))
with st.expander("⚖️ Balance check — make the plan match your sportsbooks"):
    st.caption(_md("Add up the cash balance in every sportsbook and pick'em app you bet from (not counting open bets — "
                   "they're already out of the balance) and enter the total. If it differs from the amount above, the "
                   "difference is recorded as a balance adjustment dated today, so the bankroll and the unit start from "
                   "the real number. It isn't counted as betting profit. Before you do: check the open bets below — "
                   "one that has actually settled, or a bet missing from the Bet Log, is the usual reason they differ."))
    with st.form("prog_balance"):
        _actual = st.number_input("Total in my sportsbooks right now ($)", min_value=0.0,
                                  value=float(max(0.0, r["cash_expected"])), step=1.0)
        if st.form_submit_button("Match the plan to this balance"):
            _adj = P.balance_adjustment(_actual, r, datetime.now(pytz.timezone("US/Eastern")).date().isoformat())
            if _adj is None:
                st.success("Already balanced — nothing to record.")
            elif MS.save_setting(P.SETTINGS_KEY, dict(s, transfers=list(s.get("transfers") or []) + [_adj])):
                st.success(_md(f"Recorded a balance adjustment of ${_adj['amount']:+,.2f}."))
                st.rerun()
            else:
                st.error("Couldn't save it.")
    if _op["rows"]:
        st.caption(f"Open bets ({_op['n']}):")
        _cl.auto_table(pd.DataFrame([{"Date": str(b.get("slate_date") or b.get("ts_placed") or "")[:10],
                                    "Bet": " ".join(str(b.get(k) or "") for k in ("player", "market", "side", "line")).strip(),
                                    "Book": b.get("book") or "", "Stake": float(b.get("stake") or 0)}
                                   for b in _op["rows"]]),
                     hide_index=True, width="stretch",
                     column_config={"Stake": st.column_config.NumberColumn(format="$%.2f")})

with st.expander("💸 Record a withdrawal or deposit"):
    with st.form("prog_move"):
        c1, c2, c3 = st.columns([1, 1, 1])
        kind = c1.radio("Type", ["Withdrawal", "Deposit"], horizontal=True)
        amt = c2.number_input("Amount ($)", min_value=0.0, value=float(r["above_start"]), step=10.0)
        when = c3.date_input("Date", value=datetime.now(pytz.timezone("US/Eastern")).date())
        if st.form_submit_button("Record") and amt > 0:
            moves = list(s.get("transfers") or []) + [{"date": when.isoformat(),
                                                       "amount": -amt if kind == "Withdrawal" else amt}]
            new = dict({k: v for k, v in s.items()}, transfers=moves)
            if MS.save_setting(P.SETTINGS_KEY, new):
                st.success(f"Recorded a {kind.lower()} of ${amt:,.2f}.")
                st.rerun()
            else:
                st.error("Couldn't save it.")
    for t in reversed(list(s.get("transfers") or [])):
        if t.get("kind") == "adjustment":
            st.caption(_md(f"{t['date']}: balance adjustment {float(t['amount']):+,.2f} ({t.get('note') or ''})"))
        else:
            st.caption(_md(f"{t['date']}: {'withdrew' if float(t['amount']) < 0 else 'deposited'} ${abs(float(t['amount'])):,.2f}"))


def _gate_table(gates):
    rows = []
    for g in gates:
        v, need = g["value"], g["need"]
        if isinstance(need, float) and need < 5:
            show_v, show_n = _pct(v), f"{'≥' if g['how'] == '>=' else '≤'} {need:.0%}"
        else:
            show_v, show_n = "—" if v is None else f"{v:,.0f}", f"≥ {need:,}"
        rows.append({"Gate": g["label"], "Now": show_v, "Needed": show_n, "Met": "✅" if g["ok"] else "⬜"})
    _cl.auto_table(pd.DataFrame(rows), hide_index=True, width="stretch")


st.markdown("##### Gates to Stage 2 (Scale)")
_gate_table(r["prove"])
done = sum(1 for g in r["prove"] if g["ok"])
st.progress(done / len(r["prove"]), text=f"{done} of {len(r['prove'])} met")
if r["stage"] >= 2:
    st.markdown("##### Gates to Stage 3 (Go)")
    _gate_table(r["scale"])

if r["path"]:
    st.markdown("##### Bankroll")
    df = pd.DataFrame(r["path"])
    fig = go.Figure(go.Scatter(x=df["date"], y=df["bankroll"], mode="lines", line=dict(width=2)))
    fig.add_hline(y=float(s["start_bankroll"]), line_dash="dot", annotation_text="start")
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="$")
    st.plotly_chart(fig, width="stretch")

st.markdown("##### Month by month")
if r["months"]:
    _cl.auto_table(pd.DataFrame([{"Month": m["month"], "Bets": m["bets"], "Singles": m["singles"],
                                "Staked": f"${m['staked']:,.0f}", "Profit": f"${m['profit']:+,.0f}",
                                "ROI": _pct(m["roi"], True), "Singles ROI": _pct(m["singles_roi"], True),
                                "Beat the close": _pct(m["beat_close"]), "Parlay $ share": _pct(m["parlay_money"])}
                               for m in reversed(r["months"])]), hide_index=True, width="stretch")
else:
    st.caption("No settled real-money bets since the plan's start date yet.")

st.markdown("##### Discipline")
d = r["discipline"]
c1, c2 = st.columns(2)
c1.metric("Parlays' share of money staked", _pct(d["parlay_share"]),
          "within plan" if d["parlay_ok"] else f"over the {P.PARLAY_MONEY_CAP:.0%} cap", delta_color="off")
c2.metric(f"Singles over {P.OVERSIZE_UNITS:g} units", d["oversize"], delta_color="off")
if r["parlays"]:
    st.caption(f"Parlays: {r['parlays']} settled, ROI {_pct(r['parlay_roi'], True)}. Singles are the plan; "
               "parlays stay small.")

st.markdown("##### Strategies")
st.caption("Each bet's strategy is the tag it was logged under. Legs = the individual picks (singles, plus parlay legs whose "
           "own price was logged); Legs won vs Implied shows whether the picks beat what their prices said; As $1 singles "
           "= what those same picks would have made bet one at a time.")
_strats = P.strategies(bets, str(s["start_date"]))
if _strats:
    _cl.auto_table(pd.DataFrame([{
        "Strategy": x["strategy"], "Bets": x["bets"], "Parlays": x["parlays"], "Open": x["open"],
        "Staked": f"${x['staked']:,.2f}", "Profit": f"${x['profit']:+,.2f}", "ROI": _pct(x["roi"], True),
        "Legs graded": x["legs"], "Legs won": _pct(x["leg_hit"]), "Implied": _pct(x["leg_implied"]),
        "As $1 singles (per leg)": _pct(x["singles_per_leg"], True)} for x in _strats]), hide_index=True, width="stretch")
else:
    st.caption("No settled real-money bets yet.")

st.markdown("##### The income goal, in numbers")
g = r["goal"]
if g["turnover"]:
    st.markdown(_md(
        f"- **${g['monthly']:,.0f} a month** at **{g['target_roi']:.1%}** ROI takes about **${g['turnover']:,.0f}** wagered a "
        f"month: {g['bets_per_month']} singles at about **${g['per_bet']:,.0f}** each.\n"
        f"- At {s['unit_pct']:.2%} a bet, that size needs a bankroll of about **${g['bankroll_needed']:,.0f}** "
        f"(today: ${r['bankroll']:,.0f}).\n"
        + (f"- Recent pace: **${g['pace']:+,.0f} a month** (last {min(3, len([m for m in r['months']]))} full months)."
           if g["pace"] is not None else "- Recent pace: no full month on record yet.")))
t = r["tax"]
st.caption(_md(f"Tax note (estimate only, not tax advice): since 2026 only 90% of gambling losses are deductible. Losing "
           f"stakes this year (every real-money bet in the Bet Log, not just since the plan's start): "
           f"${t['losing_stakes']:,.0f}, so about ${t['nondeductible']:,.0f} can't be deducted and is "
           "taxed as if won. Check with a tax professional before scaling."))
