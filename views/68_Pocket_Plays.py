"""
Pocket Plays (Nov 30, owner) -- the small-stake lotto list, Owner Office only. Rules and record: pocket.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, datetime, timezone

import pandas as pd
import pytz
import streamlit as st

import components as C
import long_shots_scan as LSS
import pocket as PK

C.base_css()
C.page_header("👝", "Pocket Plays", "Small-stake long shots worth their price on a normal night — a few dollars each")


@st.cache_data(ttl=6 * 3600, show_spinner="Grading the pocket plays' record (the first look each morning takes a "
                                         "minute)…", max_entries=2)
def _rec(d, days=30):
    return PK.record(date.fromisoformat(d), days=days)


def _pk_sum(r):
    return {"w": sum(v["w"] for v in r.values()), "l": sum(v["n"] - v["w"] for v in r.values()),
            "units": sum(v["units"] for v in r.values())}


_pk_today = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
try:                                                            # Dec 5 (owner): the total record and yesterday's
    _pk_all = _rec(_pk_today)
    C.record_pair(_pk_sum(_pk_all), _pk_sum(_rec(_pk_today, 1)), total_label="Record (30 days)",
                  total_help="Every pocket play the rule listed in the last 30 days, one unit each at its price")
except Exception:                                               # noqa: BLE001
    _pk_all = None
st.caption("A pocket play is a long shot (+400 or longer) that is still worth its price after the long shots' own "
           "record is counted, where the model and the book agree on his usual night (no \"check news\" flags) and the "
           "game hasn't started. **✅ Proven market** = a market whose long shots have made money (NFL and college "
           f"Rush Yards); **🧪 Unproven** = a value read in a market that hasn't yet. Stake: {PK.STAKE}, one per "
           "player. Most of these miss — the point is the price.")

ET = pytz.timezone("US/Eastern")
_day = datetime.now(ET).strftime("%Y-%m-%d")
_now = datetime.now(timezone.utc)


def _started(r):
    import pick_ledger as PL
    return PL.started(_day, {"time": r.get("time")}, _now)


_saved = {}
for _sp in LSS.SPORTS:
    try:
        _saved[_sp] = LSS.load(_sp, _day)
    except Exception:                                           # noqa: BLE001
        _saved[_sp] = None
_all = PK.plays(_saved, started=_started)
# Dec 1 (owner): the record says only the proven markets pay (Nov: ✅ +65% on 32, 🧪 -45% on 223) -- those are the
# plays; the rest is a watch list
_plays = [r for r in _all if r["tier"] == PK.PROVEN]
_watch = [r for r in _all if r["tier"] != PK.PROVEN]
_asof = sorted({str((v or {}).get("at") or "")[11:16] for v in _saved.values() if v and v.get("at")})
if not _plays:
    st.info("No pocket plays right now — nothing in a proven market is worth its price on a normal night. That's the "
            "answer on most nights; the scans run again every few hours.")
else:
    import card_links as CL
    df = pd.DataFrame([{"Market": r["tier"], "Sport": r["sport"], "Pick": r.get("pick"), "Price": r.get("Price"),
                        "Chance": r.get("Honest chance"), "Book says": r.get("Book says"),
                        "Value per $1": r.get("EV per $1"), "Pays on $5": 5 * float(r.get("Price") or 0) / 100,
                        "Game": r.get("game"), "Time": r.get("time")} for r in _plays])
    CL.table(df, key="pocket_tbl", items=_plays, open_fn=lambda it: CL.open_player_named(it["sport"])(it),
             hide_index=True, width="stretch", caption="Tick the box at the left of a row to open the player's card.", column_config={
                 "Price": st.column_config.NumberColumn(format="%+d"),
                 "Chance": st.column_config.NumberColumn(format="percent", help="The honest chance after the long "
                                                         "shots' own record, sport by sport and market by market"),
                 "Book says": st.column_config.NumberColumn(format="percent"),
                 "Value per $1": st.column_config.NumberColumn(format="%+.2f"),
                 "Pays on $5": st.column_config.NumberColumn(format="$%.0f")})
    st.caption((f"From the scans at {', '.join(_asof)} UTC. " if _asof else "")
               + "Prices are DraftKings' at the scan — check the price before you bet.")

if _watch:
    with st.expander(f"👀 Watch list — {len(_watch)} value long shot{'s' if len(_watch) != 1 else ''} in markets that "
                     "haven't proven themselves (not plays)"):
        import card_links as CL
        CL.table(pd.DataFrame([{"Sport": r["sport"], "Pick": r.get("pick"), "Price": r.get("Price"),
                                "Chance": r.get("Honest chance"), "Value per $1": r.get("EV per $1"),
                                "Game": r.get("game"), "Time": r.get("time")} for r in _watch]),
                 key="pocket_watch_tbl", items=_watch, open_fn=lambda it: CL.open_player_named(it["sport"])(it),
                 caption="Tick the box at the left of a row to open the player's card.", hide_index=True, width="stretch", column_config={
                         "Price": st.column_config.NumberColumn(format="%+d"),
                         "Chance": st.column_config.NumberColumn(format="percent"),
                         "Value per $1": st.column_config.NumberColumn(format="%+.2f")})
        st.caption("Worth their price on paper, but long shots in these markets lost 45% a play over the last 30 days "
                   "— follow them, don't bet them, until the record says otherwise.")

# Dec 1 (owner: "the pocket plays does not allow for opening game or player cards. this should be a standard function
# in the tables across the site"): every player and every game on this page, one tap to its card
if _all:
    import card_links as CL
    _ents = CL.card_entries(_all)
    CL.card_picker(_ents, key="pocket_cards", open_fn=CL.open_any, fmt=lambda e: e["_label"],
                   label="🃏 Open a player or game card", placeholder="Choose a player or a game")

with st.expander("📒 Pocket plays' record (last 30 days)"):
    st.caption("The same rule replayed on every saved scan, one unit a play at the price shown, graded from the box "
               "scores.")
    if _pk_all is not None:
        _r = _pk_all
        _cl.auto_table(pd.DataFrame([{"Market": k, "Plays": v["n"], "Hits": v["w"],
                                    "Units": round(v["units"], 1),
                                    "Return per play": (v["units"] / v["n"]) if v["n"] else None}
                                   for k, v in _r.items()]), hide_index=True, width="stretch",
                     column_config={"Return per play": st.column_config.NumberColumn(format="percent")})

