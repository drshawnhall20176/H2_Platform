"""
🚦 Records scoreboard (Dec 5, owner: "a page ... that summarizes all on the pick sections with total w/l yesterdays w/l
by category with a stoplight column indicating winning or losing overall and yesterday"). Owner Office only.

Every place the platform makes picks, one row each: the total record and units since it started, yesterday's record
and units, and a stoplight for each. Model picks only -- the owner's own bets stay in the Bet Log.
"""
from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

import card_links as _cl
import components as C

ET = pytz.timezone("US/Eastern")
C.base_css()
C.page_header("🚦", "Records scoreboard",
              "Every pick section in one table: the total record, yesterday's, and a stoplight for each — winning, "
              "too close or too few to call, or losing.")

_today = datetime.now(ET).strftime("%Y-%m-%d")
YD = C.yesterday_et()
MIN_N = 20                 # fewer graded picks than this: too few to call (yellow)
BAND = 0.03                # within ±3% return per $1: about even (yellow)


def _units(r, price=None) -> float:
    """One unit at the price (American); -110 when there is none."""
    try:
        a = float(price if price is not None else -110)
    except (TypeError, ValueError):
        a = -110.0
    dec = 1 + (a / 100 if a > 0 else 100 / -a) if abs(a) >= 100 else 1.909
    return (dec - 1) if r == "win" else -1.0 if r == "loss" else 0.0


def _be(price) -> float:
    """The share of picks a price must win to break even (its implied chance); -110 when there is none."""
    try:
        a = float(price if price is not None else -110)
    except (TypeError, ValueError):
        a = -110.0
    if -100 < a < 100:
        a = -110.0
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def _tally(rows, price_of=lambda r: r.get("price")):
    w = sum(r.get("result") == "win" for r in rows)
    l_ = sum(r.get("result") == "loss" for r in rows)
    p = sum(r.get("result") == "push" for r in rows)
    return {"w": w, "l": l_, "p": p, "units": sum(_units(r.get("result"), price_of(r)) for r in rows),
            "be": sum(_be(price_of(r)) for r in rows if r.get("result") in ("win", "loss"))}


@st.cache_data(ttl=1800, show_spinner="Reading every record…", max_entries=2)
def _rows(yday: str, today: str):
    out = []

    def add(icon, name, since, total, yd, where):
        out.append({"icon": icon, "name": name, "since": since, "total": total, "yday": yd, "where": where})
    try:                                                        # the official record (the baseline)
        import official as OF
        rs = [r for r in OF.rows_between(OF.BASELINE_DAY, yday) if r.get("result")]
        s = OF.summarize(rs)
        y = OF.summarize([r for r in rs if r.get("_day") == yday])
        def be(xs):
            return sum(_be(r.get("price")) for r in xs if r.get("result") in ("win", "loss"))
        add("🏁", "Official record", OF.BASELINE_DAY,
            {"w": s["w"], "l": s["l"], "p": s["p"], "units": s["units"], "be": be(rs)},
            {"w": y["w"], "l": y["l"], "p": y["p"], "units": y["units"],
             "be": be([r for r in rs if r.get("_day") == yday])}, "Official record")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # 📣 Discord picks
        import discord_picks as DP
        import official as OF
        rs = [r for r in DP.rows_between("2026-12-03", yday) if r.get("result")]

        def price(r):
            return r.get("price") if r.get("price") is not None else (OF.leg_price(r["app"]) if r.get("app") else None)
        add("📣", "Discord picks (beta)", "2026-12-03", _tally(rs, price),
            _tally([r for r in rs if r.get("_day") == yday], price), "Discord picks")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # the tested groups (Test list / Owner's card)
        import picks_performance as PP
        icons = {"cand": "🧪", "money": "💰", "games": "💰"}
        names = {"cand": "Close-gap spreads (college basketball)", "money": "Money props", "games": "Money game lines"}
        for g in PP.GROUPS:
            ps = PP.ledger_picks(g["kind"], g["sports"], g["from"], yday)
            s, y = PP.summary(ps), PP.summary([p for p in ps if p["day"] == yday])
            add(icons.get(g["key"], "🃏"), names.get(g["key"], g["label"]), g["from"],
                {"w": s["wins"], "l": s["losses"], "p": s["pushes"], "units": s["units"], "be": (s["needed"] or 0) * s["n"]},
                {"w": y["wins"], "l": y["losses"], "p": y["pushes"], "units": y["units"],
                 "be": (y["needed"] or 0) * y["n"]}, "Test list · Owner's card")
        ps = PP.ledger_picks("hot", ("ALL",), "2026-11-21", yday)
        if ps:
            s, y = PP.summary(ps), PP.summary([p for p in ps if p["day"] == yday])
            add("🔥", "Hot Tickets (Discord daily card)", "2026-11-21",
                {"w": s["wins"], "l": s["losses"], "p": s["pushes"], "units": s["units"], "be": (s["needed"] or 0) * s["n"]},
                {"w": y["wins"], "l": y["losses"], "p": y["pushes"], "units": y["units"],
                 "be": (y["needed"] or 0) * y["n"]}, "Discord")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # 🧠 the CTO's own picks (Dec 7)
        import cto_picks as CTO
        add("🧠", "CTO picks (singles)", CTO.LEDGER_SINCE, CTO.ledger_record(CTO.LEDGER_SINCE, yday),
            CTO.ledger_record(yday, yday), "CTO Picks")
        add("🧠", "CTO pick'em legs", CTO.LEDGER_SINCE, CTO.ledger_record(CTO.LEDGER_SINCE, yday, CTO.KIND_PICKEM),
            CTO.ledger_record(yday, yday, CTO.KIND_PICKEM), "CTO Picks")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # 💲 Best prices (Dec 6: licensed books, as shown)
        import ev_board as EV
        rp = EV.record_pair(EV.load(EV.SINCE), yday)
        add("💲", "Best prices (price edges)", EV.SINCE, rp["total"], rp["yday"], "Best prices")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # 👝 Pocket Plays (30 days)
        r30, r1 = C.pocket_record(today, C.since_days(today)), C.pocket_record(today, 1)   # Dec 8 (QC 3): total

        def pk(r):
            return {"w": sum(v["w"] for v in r.values()), "l": sum(v["n"] - v["w"] for v in r.values()), "p": 0,
                    "units": sum(v["units"] for v in r.values()), "be": sum(v.get("be", 0.0) for v in r.values())}
        add("👝", "Pocket Plays", C.RECORDS_SINCE, pk(r30), pk(r1), "Pocket Plays")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # 🎰 Long-shot finder (30 days)
        import pocket_sgp as PS
        hist = PS.history(datetime.fromisoformat(today).date(), days=C.since_days(today))

        def ls(boards):
            r = PS.record(boards)
            return {"w": r["s_w"] + r["p_won"], "l": (r["s_n"] - r["s_w"]) + (r["p_n"] - r["p_won"]), "p": 0,
                    "units": r["s_units"] + r.get("p_units", 0.0), "be": r.get("s_be", 0.0) + r.get("p_be", 0.0)}
        add("🎰", "Long-shot finder", C.RECORDS_SINCE, ls(hist),
            ls([b for b in hist if str(b.get("_key", "")).endswith(yday)]), "Long-shot finder")
    except Exception:                                           # noqa: BLE001
        pass
    try:                                                        # 💎 members' Long Shots (30 days, saved daily)
        import long_shots_scan as LSS
        r = LSS.record(today, days=C.since_days(today))
        add("💎", "Long Shots (members' page)", C.RECORDS_SINCE, dict(r["total"], p=0), dict(r["yday"], p=0),
            "Long Shots")
    except Exception:                                           # noqa: BLE001
        pass
    return out


def _wl(d) -> str:
    return f"{d['w']}–{d['l']}" + (f"–{d['p']}" if d.get("p") else "")


def _roi(d):
    n = d["w"] + d["l"] + d.get("p", 0)
    return d["units"] / n if n else None


def _rate(d, key):
    n = d["w"] + d["l"]
    if not n:
        return None
    return d["w"] / n if key == "hit" else (d.get("be") / n if d.get("be") else None)


def _light_total(d) -> str:
    n = d["w"] + d["l"]
    roi = _roi(d)
    if not n:
        return "⚪ No picks yet"
    if n < MIN_N:
        return "🟡 Too few to call"
    if roi > BAND:
        return "🟢 Winning"
    if roi < -BAND:
        return "🔴 Losing"
    return "🟡 About even"


def _light_day(d) -> str:
    if not (d["w"] + d["l"] + d.get("p", 0)):
        return "⚪ No graded picks"
    u = d["units"]
    return "🟢 Up" if u > 0.005 else "🔴 Down" if u < -0.005 else "🟡 Even"


rows = _rows(YD, _today)
if not rows:
    st.info("No records could be read right now. Try again in a minute.")
    st.stop()

lights = [_light_total(r["total"]) for r in rows]
c1, c2, c3, c4 = st.columns(4)
c1.metric("🟢 Winning", sum(x.startswith("🟢") for x in lights))
c2.metric("🟡 Even / too few", sum(x.startswith("🟡") for x in lights))
c3.metric("🔴 Losing", sum(x.startswith("🔴") for x in lights))
c4.metric(f"Up yesterday ({datetime.strptime(YD, '%Y-%m-%d'):%a %b %-d})",
          f"{sum(_light_day(r['yday']).startswith('🟢') for r in rows)} of "
          f"{sum(not _light_day(r['yday']).startswith('⚪') for r in rows)}")

df = pd.DataFrame([{
    "Category": f"{r['icon']} {r['name']}", "Overall": _light_total(r["total"]), "Record (total)": _wl(r["total"]),
    "Hit rate": _rate(r["total"], "hit"), "Needs to win": _rate(r["total"], "be"),
    "Units (total)": round(r["total"]["units"], 2), "Return per $1": _roi(r["total"]),
    "Yesterday": _light_day(r["yday"]), "Yesterday W–L": _wl(r["yday"]) if r["yday"]["w"] + r["yday"]["l"] + r["yday"].get("p", 0) else "—",
    "Units (yesterday)": round(r["yday"]["units"], 2) if r["yday"]["w"] + r["yday"]["l"] else None,
    "Since": r["since"], "Where": r["where"]} for r in rows])
_cl.auto_table(df, key="records_scoreboard", hide_index=True, width="stretch",
               column_config={"Return per $1": st.column_config.NumberColumn(format="percent"),
                              "Hit rate": st.column_config.NumberColumn(format="percent"),
                              "Needs to win": st.column_config.NumberColumn(
                                  format="percent", help="The hit rate its prices need to break even (the average "
                                                         "price's implied chance). Hit rate above it = making money."),
                              "Units (total)": st.column_config.NumberColumn(format="%+.2f"),
                              "Units (yesterday)": st.column_config.NumberColumn(format="%+.2f")})
st.caption("The light is profit, not the win–loss record: a section can win more than it loses and still be "
           "red when its prices need a higher hit rate — compare **Hit rate** with **Needs to win**.")
st.caption(f"Stoplights. Overall: 🟢 returning more than +{BAND:.0%} per $1 · 🟡 within ±{BAND:.0%}, or fewer than "
           f"{MIN_N} graded picks (too few to call) · 🔴 losing more than {BAND:.0%} per $1. Yesterday: 🟢 up · 🔴 down "
           "· 🟡 even · ⚪ nothing graded. One unit a pick at the price it carried (−110 when it had none). Model "
           "picks only — your own bets are in the Bet Log. Updates every 30 minutes.")
