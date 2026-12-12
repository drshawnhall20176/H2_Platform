"""
Official record -- the baseline P/L and ROI from Dec 2, 11 AM ET (official.py), and the archived record before it.
"""
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import card_links as _cl
import components as C
import official as OF

C.base_css()
C.page_header("🏁", "Official record",
              "Every pick H2 presents as a bet, from Dec 2 at 11 AM ET: captured before its game at the price shown, "
              "graded from the box score, never edited.")


@st.cache_data(ttl=600, show_spinner=False)
def _rec(day):
    return OF.record(day)


_today = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
rec = _rec(_today)
import sport_scope as _SS  # noqa: E402                         Dec 3 (owner): All sports by default; a sport filters
_want = _SS.wanted()
if _want:
    _mine = [r for r in rec["rows"] if r.get("sport") in _want]
    rec = dict(OF.summarize(_mine), rows=_mine)
    st.caption(f"Showing {', '.join(sorted(_want))} only. Pick 🌐 All sports in the sidebar for the whole record.")

# Dec 4 (owner): the total record, and the prior day's beside it
from datetime import timedelta as _td  # noqa: E402
_yday = (datetime.now(pytz.timezone("US/Eastern")) - _td(days=1)).strftime("%Y-%m-%d")
_yrows = [r for r in rec["rows"] if r.get("_day") == _yday]
_y = OF.summarize(_yrows)
c1, c0, c2, c3, c4 = st.columns(5)
c1.metric(f"Record ({C.since_label(OF.BASELINE_DAY)})",      # Dec 8 (QC): every record names its start
          f"{rec['w']}–{rec['l']}" + (f"–{rec['p']}" if rec["p"] else ""),
          help="Every graded official pick since the baseline (pushes last)")
c0.metric(f"Yesterday ({datetime.strptime(_yday, '%Y-%m-%d'):%a %b %-d})",
          (f"{_y['w']}–{_y['l']}" + (f"–{_y['p']}" if _y["p"] else "")) if _y["w"] + _y["l"] + _y["p"] else "—",
          delta=f"{_y['units']:+.2f} u" if _y["w"] + _y["l"] else None,
          help="The official picks for yesterday's games and their profit in units"
               + (f"; {_y['open']} still open" if _y["open"] else ""))
c2.metric("Profit", f"{rec['units']:+.2f} u", help=f"At ${OF.UNIT_DOLLARS} a unit: ${rec['dollars']:+,.0f}")
c3.metric("ROI", "—" if rec["roi"] is None else f"{rec['roi']:+.1%}", help="Profit ÷ units staked on settled picks")
c4.metric("Open / void", f"{rec['open']} / {rec['void']}")
C.hit_vs_need(rec["rows"])                                      # Dec 5 (owner): hit rate vs what the prices need
st.caption(f"Baseline started {OF.BASELINE.astimezone(pytz.timezone('US/Eastern')):%b %-d, %-I:%M %p} ET. "
           f"Stakes: Core {OF.STAKE['core']:g} u, Value {OF.STAKE['value']:g} u, pick'em {OF.STAKE['pickem']:g} u. "
           f"Dollars at ${OF.UNIT_DOLLARS} a unit.")

if rec["daily"]:
    st.markdown("#### Running profit (units)")
    st.line_chart(pd.DataFrame(rec["daily"]).set_index("day")[["cumulative"]], height=220)

st.markdown("#### By lane and sport")
by = rec["by"]
names = {"lane:core": "🛡️ Core", "lane:value": "💲 Value", "lane:pickem": "🎟️ Pick'em"}
grp = [{"Group": names.get(k, k.split(":", 1)[1]), "Picks": v["n"], "Record": f"{v['w']}–{v['l']}",
        "Units": round(v["units"], 2), "ROI": v["roi"], "Open": v["open"]}
       for k, v in by.items()]
if grp:
    _cl.auto_table(pd.DataFrame(grp), hide_index=True, width="stretch",
                   column_config={"ROI": st.column_config.NumberColumn(format="percent")})
else:
    st.info("No official picks yet. The first ones are captured when a lane stakes a pick or a pick'em line clears "
            "60% for a game starting at or after 11 AM ET today.")

# Dec 3 (owner): "color code ... Win Green Loss Red Void Grey" -- only the Result cell (Dec 3: "just the result
# column"), with an icon for color-blind members, and Result is the first column so a phone shows it without scrolling.
_RES = {"win": "✅ Win", "loss": "❌ Loss", "void": "⚪ Void", "push": "⚪ Push", "open": "Open"}
_TINT = {"✅ Win": "34, 160, 80", "❌ Loss": "220, 50, 50", "⚪ Void": "140, 140, 140", "⚪ Push": "140, 140, 140"}


def _tint(row):
    rgb = _TINT.get(row.get("Result"))
    if not rgb:
        return [""] * len(row)
    return [f"background-color: rgba({rgb}, 0.45); font-weight: 700" if c == "Result" else "" for c in row.index]

def _kick_key(r):                                               # Dec 2 (owner): by game date and time, earliest first
    k = OF.kickoff(r.get("_day") or OF.BASELINE_DAY, r)
    return (k.isoformat() if k else f"{r.get('_day') or ''}T99", r.get("first_seen") or "")


rows = sorted(rec["rows"], key=_kick_key)
if rows:
    et = pytz.timezone("US/Eastern")

    def _game_time(r):
        k = OF.kickoff(r.get("_day") or OF.BASELINE_DAY, r)
        if k is None:
            return r.get("_day") or ""
        try:
            import todays_best as _TBg
            k = _TBg.listed(k.astimezone(et))                    # the listed tip, like every other page
        except Exception:                                       # noqa: BLE001
            k = k.astimezone(et)
        return k.strftime("%a %b %-d, %-I:%M %p")

    def _when(ts):
        try:
            return datetime.fromisoformat(str(ts)).astimezone(et).strftime("%b %-d %-I:%M %p")
        except (TypeError, ValueError):
            return ""
    import injury_check as _IC  # noqa: E402                     Dec 5 (owner): ⏰ check the lineup before tip

    def _table(rs):
        return pd.DataFrame([{
            "Result": _RES.get(r.get("result") or "open", r.get("result")),
            "Game time (ET)": _game_time(r), "Captured (ET)": _when(r.get("first_seen")), "Sport": r.get("sport"),
            "Lane": names.get(f"lane:{r.get('lane')}", r.get("lane")), "Player": r.get("player"),
            "Pick": r.get("pick"),
            "Lineup": "" if r.get("result") else _IC.lineup_badge(r.get("sport"), r.get("player")),  # Dec 5 (owner)
            "Game": r.get("game"), "Market": r.get("market"),
            "Price": None if r.get("price") is None else f"{float(r['price']):+.0f}",
            "Book / app": r.get("app") or r.get("book"), "Stake (u)": r.get("stake"),
            "P/L (u)": None if OF.pnl(r) is None else round(OF.pnl(r), 2)} for r in rs])

    def _show(rs, key):
        _cl.auto_table(_table(rs).style.apply(_tint, axis=1).format({"P/L (u)": "{:+.2f}", "Stake (u)": "{:g}"},
                                                                     na_rep=""),
                       key=key, hide_index=True, width="stretch",   # Dec 2: a tap opens the card
                       column_order=[c for c in _table(rs[:1]).columns if c != "Market"],   # Dec 3: the card opens on
                       # this prop (card_links reads the hidden Market), not on his first prop of the night
                       caption="Tick the box at the left of a row to open the player's card.")

    # Dec 3 (owner: "show just the current items and those that have already completed in a separate table"):
    # open picks, soonest game first; settled picks below, most recent game first.
    live = [r for r in rows if not r.get("result")]
    done = [r for r in reversed(rows) if r.get("result")]
    st.markdown(f"#### Open picks ({len(live)})")
    if live:
        _show(live, "official_open")
    else:
        st.caption("No open picks right now. New ones appear as the day's lines clear the bar.")
    st.markdown(f"#### Past official picks ({len(done)})")
    if done:
        _show(done, "official_past")
    else:
        st.caption("Nothing settled yet.")
st.caption("Pick'em legs carry no price of their own: each is scored at the price that makes the app's 3-pick power "
           "entry break even (Pick6 5× → 58.5% a leg → −141; PrizePicks and Underdog 6× → 55.0% → −122). A player who doesn't play is a void. The rules behind "
           "each lane are on Today; nothing here is ever removed or re-priced.")

try:                                                            # Dec 12 (owner): a league off the record, tracked
    import tracking_gate as _TG
    for _sp in _TG.PAUSED:
        _ts = _TG.status(_sp)
        if not _ts:
            continue
        _tr = _ts["record"]
        st.markdown(f"#### 📝 {_sp} — tracking only, off the record since {_ts['since']}")
        st.caption(f"Why: {_ts['why']}. Its picks are still captured when shown and graded every night, but they "
                   f"don't count above or go to the Discord picks. It comes {_ts['bar']}."
                   + (" ✅ It has met the bar and is back on the record." if _ts["back"] else ""))
        st.markdown(f"**{_tr['w']}–{_tr['l']}**" + (f"–{_tr['p']}" if _tr["p"] else "")
                    + f" · {_tr['units']:+.2f} u" + (f" · {_tr['roi']:+.1%} ROI" if _tr.get("roi") is not None else "")
                    + f" · {_tr['open']} open")
except Exception:                                               # noqa: BLE001 -- the record page never breaks on this
    pass

st.divider()
st.markdown("### Before the baseline (archived)")
arc = OF.archive()
st.caption(f"The site's own records for {arc['from']} to {arc['to']}, frozen {str(arc.get('snapped', ''))[:10]}. "
           "These are the records the platform kept while its rules were still changing — part of the story, not "
           "the baseline.")
if arc.get("ledgers"):
    _cl.auto_table(pd.DataFrame([{
        "Record": x["label"], "Picks": x["n"], "W–L": f"{x['w']}–{x['l']}",
        "Units": x["units"], "ROI": x["roi"], "Beat the close": x["beat_rate"]} for x in arc["ledgers"]]),
        hide_index=True, width="stretch",
        column_config={"ROI": st.column_config.NumberColumn(format="percent"),
                       "Beat the close": st.column_config.NumberColumn(format="percent")})
