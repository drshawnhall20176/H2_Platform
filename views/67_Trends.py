"""
67_Trends.py -- the trends finder (Nov 29, owner: "build ... 6"): ask how a kind of read has done.

Filters over every graded pre-game read the morning review keeps (trends.py): market, side, the Use tag, the chance
the model stated, the line, a player. Shows how that slice did -- hit rate against the chance it stated, and the return
at the prices the reads carried -- and splits it by market, side, chance band or week. History, not a forecast: a slice
with a small sample, or one found by trying many filters, will often not repeat.
"""
from datetime import date, datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import card_links as _CL   # Dec 1 (owner): tap a player or game row to open its card

import components as C
import sports
import trends as TR

ET = pytz.timezone("US/Eastern")
_active = sports.active()
C.page_header("🔎", "Trends Finder", "How has this kind of read done? Every graded pick read, filtered your way")
SPORTS = ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB")
if not sports.require_sport(list(SPORTS), "Trends Finder"):
    st.stop()
SK = _active.key
today = datetime.now(ET).date()

f1, f2, f3 = st.columns([1, 1, 1])
days = f1.select_slider("Look back", options=[7, 14, 30, 60], value=14, format_func=lambda d: f"{d} days",
                        key="tr_days")


@st.cache_data(ttl=1800, show_spinner=False, max_entries=3)
def _rows(sk, since, until):
    return TR.load(sk, since, until)


with st.spinner("Loading the graded reads…"):
    rows = _rows(SK, (today - timedelta(days=days)).isoformat(), today.isoformat())
if not rows:
    st.info("No graded reads kept yet for this sport. They're saved each morning by the review — the first ones "
            "arrive with tomorrow morning's run.")
    st.stop()

markets = sorted({r["m"] for r in rows if r.get("m")})
mk = f2.multiselect("Markets", markets, default=[], placeholder="All markets", key="tr_mk")
side = f3.radio("Side", ["Both", "Over", "Under"], horizontal=True, key="tr_side")
g1, g2, g3 = st.columns([1, 1, 1])
uses = sorted({r.get("u") or "—" for r in rows})
use = g1.multiselect("Use tag", uses, default=[], placeholder="Any tag", key="tr_use")
lo, hi = g2.slider("Chance the model stated", 0, 100, (0, 100), 5, format="%d%%", key="tr_ch")
player = g3.text_input("Player (part of a name)", key="tr_pl")
pick = TR.filt(rows, markets=mk or None, side=side, uses=use or None, chance=(lo / 100, hi / 100), player=player)

s = TR.summary(pick)
if not s["n"]:
    st.info("No graded reads match these filters.")
    st.stop()
C.kpi_row([{"icon": "🎯", "value": f"{s['n']:,}", "label": "Graded reads"},
           {"icon": "✅", "value": f"{s['hit']:.1%}", "label": "Hit"},
           {"icon": "🗣️", "value": "—" if s["said"] is None else f"{s['said']:.1%}", "label": "The model said"},
           {"icon": "💵", "value": f"{s['roi']:+.1%}", "label": "Return per $1 at their prices"}])
if s["n"] < 100:
    st.warning(f"Only {s['n']} reads — too few to trust. A slice this small swings a lot by chance.", icon="⚠️")

by = st.radio("Split by", ["Market", "Side", "Chance band", "Use tag", "Week"], horizontal=True, key="tr_by")
key_of = {"Market": lambda r: r.get("m"), "Side": lambda r: r.get("s"), "Chance band": lambda r: TR.chance_band(r.get("c")),
          "Use tag": lambda r: r.get("u") or "—",
          "Week": lambda r: (date.fromisoformat(r["d"]) - timedelta(days=date.fromisoformat(r["d"]).weekday())).isoformat()}[by]
tab = TR.group(pick, key_of)
if by in ("Chance band", "Week"):
    tab.sort(key=lambda x: x["group"])
_CL.auto_table(sport=_active.key, data=pd.DataFrame([{by: t["group"], "Reads": t["n"], "Hit": t["hit"], "Model said": t["said"],
                            "Return per $1": t["roi"]} for t in tab]), hide_index=True, width="stretch",
             column_config={"Hit": st.column_config.NumberColumn(format="percent"),
                            "Model said": st.column_config.NumberColumn(format="percent"),
                            "Return per $1": st.column_config.NumberColumn(format="percent")})
st.caption("Every pre-game read the model made at a book's line, graded from the box score (pushes and voids left "
           "out). Return is at each read's own price, or −110 where it had none. History, not a forecast: a slice "
           "you found by trying many filters will often not repeat — trust slices with hundreds of reads.")
