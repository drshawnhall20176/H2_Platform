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
    import card_links as _CLt                                   # Dec 11 (owner): a CTO pick opens its player card
    _CLt.auto_table(_pd.DataFrame([{"League": r.get("sport"), "sport": r.get("sport"), "Player": r.get("player"),
                                    "Market": r.get("market"), "Type": r["Type"], "Pick": r.get("pick"), "Game": r.get("game"),
                                    "Price": r.get("price"), "Posted": str(r.get("first_seen") or "")[11:16] + "Z",
                                    "Result": r.get("result") or "open"} for r in _rows]),
                    key="cto_today", hide_index=True, width="stretch", column_config={"sport": None, "Player": None, "Market": None})
for _e in CP.entry_results(_yd):
    st.caption(f"Yesterday's {_e['app']} entry: {_e['hits']} of {_e['hits'] + _e['misses']} hit"
               + (f", {_e['pushes']} push" if _e["pushes"] else "") + (f", {_e['open']} open" if _e["open"] else ""))
st.divider()
# Dec 10 (owner): the Capper Filter -- the pro capper's funnel, run at 4:00 and 6:15 PM ET (capper_filter.py). The CTO's
# daily picks submit from this list, so both always agree.
import capper_filter as _CF
import card_links as _CL
st.markdown("### 🎯 Capper Filter")
st.caption("The professional capper's funnel over every league's props, refreshed at **4:00 PM** and **6:15 PM ET** "
           "(after the injury and lineup news). A play survives only if: the sharp books' no-vig chance beats the best "
           f"price's break-even by {_CF.EDGE_MIN:.0%}+ · the model leans the same way (within {_CF.MODEL_SLACK:.0%} of "
           f"break-even) · nobody is listed out or questionable · one play per game, at most {_CF.PER_LEAGUE} per league. "
           "Zero plays in a league is an answer, not a gap. The CTO's picks are taken from this list.")
_cf_runs = _CF.runs(_today)
_cf_tot, _cf_yd = CP.ledger_record("2026-12-10", _yd, _CF.KIND), CP.ledger_record(_yd, _yd, _CF.KIND)
C.record_pair(_cf_tot, _cf_yd, _yd, total_label=f"Filter plays ({C.since_label('2026-12-10')})",
              total_help="Every play the filter listed, one unit at the price shown when it first appeared, graded "
                         "from the box score each morning.")
if not _cf_runs:
    st.caption("No Capper Filter run yet today — the first is at 4:00 PM ET.")
else:
    _labels = [f"{r.get('label')}" for r in _cf_runs]
    _pick = st.radio("Run", list(range(len(_cf_runs))), index=len(_cf_runs) - 1, horizontal=True,
                     format_func=lambda i: _labels[i] + (" (latest)" if i == len(_cf_runs) - 1 else ""),
                     key="cf_run")
    _run = _cf_runs[_pick]
    _funnel, _plays, _passes = [], [], []
    for _sk, _res in (_run.get("leagues") or {}).items():
        if "error" in _res:
            _funnel.append({"League": _sk, "Props": "feed error"})
            continue
        _s = _res.get("stats") or {}
        _funnel.append({"League": _sk, "Props": _s.get("props"), "Sharp-priced": _s.get("sharp_priced"),
                        "Price edge": _s.get("price_edge"), "Model agrees": _s.get("model_agrees"),
                        "News OK": _s.get("news_ok"), "Plays": len(_res.get("picks") or [])})
        for _p in _res.get("picks") or []:
            try:
                _ko = _dt.fromisoformat(str(_p["kickoff"]).replace("Z", "+00:00")).astimezone(
                    _pytz.timezone("US/Eastern")).strftime("%-I:%M %p")
            except Exception:                                   # noqa: BLE001
                _ko = ""
            _plays.append({"League": _sk, "sport": _sk, "Market": _p.get("market"),   # Dec 11: card opens on this prop
                           "Time": _ko, "Game": _p.get("game"), "Player": _p.get("player"),
                           "Pick": f"{_p['side']} {_p['line']:g} {_p['market']}",
                           "Best price": f"{_p['price']:+d} {_p.get('book') or ''}",
                           "Needs": f"{_p['break_even']:.1%}", "Sharp books": f"{_p['sharp']:.1%}",
                           "Model": f"{_p['model']:.1%}" if _p.get("model") is not None
                           else f"proj {_p.get('projection')} at {_p.get('model_line')}",
                           "Edge": f"{_p['edge']:+.1%}", "News": _p.get("news")})
        _passes += [dict(_q, League=_sk) for _q in _res.get("passes") or []]
    st.markdown(f"**The funnel — {_run.get('label')}**")
    st.dataframe(_pd.DataFrame(_funnel), hide_index=True, width="stretch")
    if _plays:
        st.markdown(f"**Plays — {len(_plays)}** (biggest edge first within each league)")
        _CL.auto_table(_pd.DataFrame(_plays), key="cf_plays", hide_index=True, width="stretch",
                       column_config={"sport": None, "Market": None})
    else:
        st.info("Nothing cleared every step in this run — no play is the right play.")
    if not _passes:
        st.caption("Cleared the funnel but left out: none tonight — every play that cleared made the list.")
    else:
        with st.expander(f"Cleared the funnel but left out ({len(_passes)}) — same game or past the cap"):
            _CL.auto_table(_pd.DataFrame([{"League": _q["League"], "sport": _q["League"], "Player": _q.get("player"),
                                         "Market": _q.get("market"), "Pick": f"{_q['side']} {_q['line']:g} {_q['market']}",
                                         "Edge": f"{_q['edge']:+.1%}", "Why": _q.get("why")} for _q in _passes]),
                           key="cf_passes", hide_index=True, width="stretch",
                           column_config={"sport": None, "Market": None})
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
    rows.append({"League": b.get("sport") or "",                # Dec 12: each bet's own league, not the sidebar's
                 "Date": str(b.get("slate_date") or "")[:10], "Pick": BL._ticket(b) or BL.bet_label(b),
                 "Book": b.get("book") or "", "Odds": b.get("entry_odds"), "Stake": b.get("stake"),
                 "Legs hit": f"{lw} of {len(lg)}" if lg else "", "Result": BL._result(b) or "open",
                 "P&L": BL.bet_pnl(b), "Real money": "yes" if b.get("is_real_bet") not in (False, 0) else "paper",
                 "Player": None if head else b.get("player"), "Market": None if head else b.get("market"),
                 "Game": b.get("game"), "sport": b.get("sport")})
import card_links as _CLm                                       # Dec 11 (owner): every pick row opens its card
_CLm.auto_table(pd.DataFrame(rows), key="cto_money", hide_index=True, width="stretch",
                column_config={"P&L": st.column_config.NumberColumn(format="$%+.2f"),
                               "Stake": st.column_config.NumberColumn(format="$%.2f"),
                               "Player": None, "Market": None, "sport": None})

for b in [x for x in cto if BL.is_parlay_header(x)][:10]:
    lg = CP.legs_of(bets, BL._ticket(b))
    with st.expander(f"{BL._ticket(b)} · {str(b.get('slate_date') or '')[:10]} · {BL._result(b) or 'open'}"):
        _CLm.auto_table(pd.DataFrame([{"League": x.get("sport") or "", "Player": x.get("player"),
                                       "Market": x.get("market"), "Side": x.get("side"),
                                       "Line": x.get("line"), "Result": BL._result(x) or "open", "Game": x.get("game"),
                                       "sport": x.get("sport")} for x in lg]),
                        key=f"cto_legs_{b.get('id')}", hide_index=True, width="stretch", column_config={"sport": None})
        if b.get("notes"):
            st.caption(str(b.get("notes")))
