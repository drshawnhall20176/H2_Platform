"""
📣 Discord picks (beta) -- the official record's picks, checked against each player's recent games the way the owner and
Deezy did it by hand (discord_picks.py): kept, flipped or swapped, one per player, with their own graded record --
winners and losers, the same as the official record.
"""
from datetime import datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import card_links as _cl
import components as C
import discord_picks as DP
import injury_check as _IC
import official as OF

C.base_css()
C.page_header("📣", "Discord picks (beta)",
              "Every pick starts on the official record. Each player's pick is checked against his recent games: kept "
              "when they back it, flipped to the other side when they clearly back that, or swapped to another prop "
              "the model likes that his games also back. One pick per player, graded like everything else.")
ET = pytz.timezone("US/Eastern")
_today = datetime.now(ET).strftime("%Y-%m-%d")
ACT = {"keep": "✅ Kept", "flip": "🔁 Flipped", "swap": "🔀 Swapped"}
_RES = {"win": "✅ Win", "loss": "❌ Loss", "void": "⚪ Void", "push": "⚪ Push"}
_TINT = {"✅ Win": "34, 160, 80", "❌ Loss": "220, 50, 50", "⚪ Void": "140, 140, 140", "⚪ Push": "140, 140, 140"}


@st.cache_data(ttl=300, show_spinner=False)
def _rows(start, end):
    return DP.rows_between(start, end)


def _tint(row):
    rgb = _TINT.get(row.get("Result"))
    return [f"background-color: rgba({rgb}, 0.45); font-weight: 700" if rgb and c == "Result" else ""
            for c in row.index]


def _when(r):
    k = OF.kickoff(r.get("_day") or _today, r)
    if k is None:
        return r.get("_day") or ""
    try:
        import todays_best as TB
        k = TB.listed(k.astimezone(ET))
    except Exception:                                           # noqa: BLE001
        k = k.astimezone(ET)
    return k.strftime("%a %b %-d, %-I:%M %p")


def _kick(r):
    k = OF.kickoff(r.get("_day") or _today, r)
    return k.isoformat() if k else f"{r.get('_day')}T99"


def _table(rs):
    return pd.DataFrame([{
        "Result": _RES.get(r.get("result"), "Open"), "Game time (ET)": _when(r), "Sport": r.get("sport"),
        "📣": ACT.get(r.get("action"), r.get("action")), "Player": r.get("player"), "Pick": r.get("pick"),
        "Lineup": "" if r.get("result") else _IC.lineup_badge(r.get("sport"), r.get("player")),     # Dec 5 (owner)
        "Trend note": r.get("flag") or ("" if r.get("trend") is None else
                                       f"{round(r['trend'] * (r.get('games') or 0))} of {r.get('games')} recent games"),
        "Game": r.get("game"), "Market": r.get("market"), "Why": r.get("why"),
        "From the official pick": r.get("from_pick")} for r in rs])


def _show(rs, key):
    df = _table(rs)
    _cl.auto_table(df.style.apply(_tint, axis=1), key=key, hide_index=True, width="stretch",
                   column_order=[c for c in df.columns if c != "Market"],   # the card opens on this prop
                   caption="Tick the box at the left of a row to open the player's card.")


start = OF.BASELINE_DAY
everything = _rows(start, _today)
import sport_scope as _SS  # noqa: E402                         Dec 3 (owner): All sports by default; a sport filters
_want = _SS.wanted()
if _want:
    everything = [r for r in everything if r.get("sport") in _want]
    st.caption(f"Showing {', '.join(sorted(_want))} only. Pick 🌐 All sports in the sidebar for every 📣 pick.")
open_ = sorted([r for r in everything if not r.get("result")], key=_kick)
done = sorted([r for r in everything if r.get("result")], key=_kick, reverse=True)

s = DP.summarize(everything)
_yday = (datetime.now(ET) - timedelta(days=1)).strftime("%Y-%m-%d")         # Dec 4 (owner): the prior day beside it
_y = DP.summarize([r for r in everything if r.get("_day") == _yday])
c1, c0, c2, c3, c4 = st.columns(5)
c1.metric(f"Record ({C.since_label('2026-12-03')})",         # Dec 8 (QC): every record names its start
          f"{s['w']}–{s['l']}", help="Every graded 📣 pick since they started")
c0.metric(f"Yesterday ({datetime.strptime(_yday, '%Y-%m-%d'):%a %b %-d})",
          f"{_y['w']}–{_y['l']}" if _y["w"] + _y["l"] else "—",
          help="The 📣 picks for yesterday's games" + (f"; {_y['open']} still open" if _y["open"] else ""))
c2.metric("Graded", s["w"] + s["l"])                             # Dec 5: the hit rate sits beside its break-even below
c3.metric("Open", s["open"])
c4.metric("Kept / flipped / swapped", " / ".join(str(s["by"][a]["n"]) for a in ("keep", "flip", "swap")))
C.hit_vs_need(everything, lambda r: r.get("price") if r.get("price") is not None else
              (OF.leg_price(r["app"]) if r.get("app") else None))      # Dec 5 (owner): hit rate vs what prices need
by = [{"How it was chosen": ACT[a], "Picks": s["by"][a]["n"], "Record": f"{s['by'][a]['w']}–{s['by'][a]['l']}",
       "Hit rate": s["by"][a]["hit"]} for a in ("keep", "flip", "swap") if s["by"][a]["n"]]
by += [{"How it was chosen": DP.LABELS[c], "Picks": s["label"][c]["n"],               # Dec 3: how each label does
        "Record": f"{s['label'][c]['w']}–{s['label'][c]['l']}", "Hit rate": s["label"][c]["hit"]}
       for c in DP.LABELS if s["label"][c]["n"]]
if by:
    _cl.auto_table(pd.DataFrame(by), hide_index=True, width="stretch",
                 column_config={"Hit rate": st.column_config.NumberColumn(format="percent")})
    st.caption("Kept picks are the official record's own; flips and swaps are the trend check's calls. The last rows "
               "split the same picks by their trend note -- whether passing on 🪙 coin flips, or trusting the model "
               "alone on 🩹 few-games picks, was the right call. This table is how we learn.")

st.markdown(f"#### 📣 Today's Discord picks ({len(open_)})")
if open_:
    _show(open_, "discord_open")
else:
    st.info("No 📣 picks yet today. They're chosen as the day's official picks are set, before each game starts.")

st.markdown(f"#### 🏆 Winning plays — every graded pick ({len(done)})")
st.caption("Winners and losers, newest first. Nothing is removed: the full record is what makes a green slip worth "
           "trusting.")
if done:
    _show(done, "discord_past")
else:
    st.caption("Nothing graded yet.")

st.caption(f"Rules: a pick is kept when the player cleared its line in at least {DP.KEEP_RATE:.0%} of his last "
           f"{DP.TREND_N} games; flipped when he cleared the other side in {DP.FLIP_RATE:.0%}+ of his last "
           f"{DP.TREND_N} and {DP.FLIP_ALL_RATE:.0%}+ of all his games; swapped to his best other prop the model has "
           f"at {DP.SWAP_CHANCE:.0%}+ that he's cleared in {DP.SWAP_RATE:.0%}+ of his last {DP.TREND_N}. Otherwise "
           "he's skipped. 🪙 a keep his recent games split on (50-59%) is a coin flip -- a suggested pass. 🩹 fewer than "
           f"{DP.MIN_GAMES} recent games (just back from injury, a new role): the model alone, no trend to check. "
           f"🚩 Since Dec 5: a pick the model rates {DP.BIG_GAP * 100:.0f}+ points above the book's price is skipped — "
           "when the model and a sharp market disagree that much, the model is usually the one that's wrong. Beta: "
           "tracking only, not proven. 21+, bet with your head.")
