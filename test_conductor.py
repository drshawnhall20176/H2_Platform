"""Dec 1 (owner: "direct the orchestra"): the Owner Office's conductor tools."""
from datetime import date, datetime, timezone

import pytest


class Store(dict):
    def get_(self, k, d=None):
        return self.get(k, d)

    def save_(self, k, v):
        self[k] = v
        return True


# ---------------------------------------------------------------- Morning orders
def test_market_orders_publish_pause_resume_test():
    import market_guide as MG
    import orders as OR
    guide = [{"sport": "NBA", "market": "Assists", "status": MG.PLAY, "n": 60, "w": 36, "l": 24, "roi": 0.08,
              "beat": 40, "moved": 60},
             {"sport": "NBA", "market": "Rebounds", "status": MG.PASS, "n": 40, "w": 12, "l": 28, "roi": -0.3},
             {"sport": "NHL", "market": "Points", "status": MG.WATCH, "n": 20, "w": 10, "l": 10, "roi": 0.0},
             {"sport": "NFL", "market": "Rush Yards", "status": MG.WATCH, "n": 20, "w": 10, "l": 10, "roi": 0.0}]
    got = {o["id"]: o for o in OR.market_orders(guide, {"NFL|Rush Yards": {"since": "2026-11-30"}})}
    assert "publish|NBA|Assists" in got and "pause|NBA|Rebounds" in got
    assert "30 more graded picks" in got["test|NHL|Points"]["why"]
    assert "resume|NFL|Rush Yards" in got                         # his pause, no longer at Pass
    # already switched off by its record: no pause order
    assert not [o for o in OR.market_orders(guide, {}, auto_off=lambda s, m: m == "Rebounds") if o["kind"] == "pause"]


def test_decide_pause_and_resume_reach_the_switch_offs():
    import orders as OR
    import shutoff as SO
    st = Store()
    o = {"id": "pause|NBA|Rebounds", "kind": "pause", "sport": "NBA", "market": "Rebounds", "why": "⛔ Pass"}
    assert OR.decide("2026-12-01", o, "approve", "losing", get=st.get_, save=st.save_)
    assert st[SO.OWNER_KEY]["NBA|Rebounds"]["since"] == "2026-12-01"
    assert OR.load("2026-12-01", get=st.get_)["pause|NBA|Rebounds"]["decision"] == "approve"
    assert OR.history(get=st.get_)[0]["note"] == "losing"
    r = dict(o, id="resume|NBA|Rebounds", kind="resume")
    OR.decide("2026-12-02", r, "approve", get=st.get_, save=st.save_)
    assert "NBA|Rebounds" not in st[SO.OWNER_KEY]
    OR.decide("2026-12-02", dict(o, id="pause|NBA|X", market="X"), "override", get=st.get_, save=st.save_)
    assert "NBA|X" not in st[SO.OWNER_KEY]                        # overridden: nothing paused


def test_owner_pause_switches_a_market_off(monkeypatch):
    import shutoff as SO
    monkeypatch.setitem(SO._CACHE, "owner", (9e18, {"NBA|Rebounds": {"since": "2026-12-01", "why": "x"}}))
    assert SO.is_off("NBA", "Rebounds", "money", day="2026-12-01", status={})
    assert not SO.is_off("NBA", "Rebounds", "money", day="2026-11-30", status={})
    assert not SO.is_off("NBA", "Rebounds", "money", day="2026-12-01", status={}, manual=False)
    assert any(r["State"] == "⏸ Paused (your order)" for r in SO.table(status={}))


def test_bet_orders_carry_a_stake():
    import orders as OR
    b = OR.bet_orders([{"sport": "NBA", "pick": "A Points Over 20.5", "price": -120, "earned": 0.62, "market": "Points"}],
                      [{"sport": "NFL", "pick": "B Rush 100+", "Price": 600, "Honest chance": 0.16}])
    assert b[0]["stake"].endswith("u") and "Core" in b[0]["why"] and "pocket" in b[1]["why"]


# ---------------------------------------------------------------- the auto-conductor (Dec 1)
def test_auto_conductor_calls_each_order_with_a_reason():
    import market_guide as MG
    import orders as OR
    import shutoff as SO
    st = Store()
    orders = [
        {"id": "pause|NBA|Rebounds", "kind": "pause", "sport": "NBA", "market": "Rebounds", "status": MG.PASS, "n": 40,
         "roi": -0.3, "beat": 5, "moved": 30, "why": "⛔"},
        {"id": "pause|NHL|Shots", "kind": "pause", "sport": "NHL", "market": "Shots", "status": MG.PASS, "n": 40,
         "roi": -0.15, "beat": 20, "moved": 30, "why": "⛔"},                     # losing but beating the close: hold
        {"id": "resume|NFL|Rush", "kind": "resume", "sport": "NFL", "market": "Rush", "status": MG.WATCH, "n": 20,
         "roi": -0.05, "why": "x"},                                                # still losing: stay paused
        {"id": "publish|NBA|Assists", "kind": "publish", "sport": "NBA", "market": "Assists", "status": MG.PLAY,
         "n": 60, "roi": 0.08, "beat": 40, "moved": 60},
        {"id": "test|NHL|Points", "kind": "test", "sport": "NHL", "market": "Points", "status": MG.WATCH, "n": 20,
         "need": 30, "roi": 0.0},
    ] + [{"id": f"bet|core|NBA|P{i}", "kind": "bet", "lane": "core", "sport": "NBA", "pick": f"P{i}", "price": -120,
          "earned": 0.62, "needed": 0.545, "stake": "1 u"} for i in range(4)] \
      + [{"id": f"bet|pocket|NFL|L{i}", "kind": "bet", "lane": "pocket", "sport": "NFL", "pick": f"L{i}", "price": 600,
          "chance": 0.16, "stake": "$5 / 0.1 u"} for i in range(4)]
    got = {g["order"]["id"]: g for g in OR.auto_decide("2026-12-01", orders, "🧪 Building a record",
                                                         get=st.get_, save=st.save_)}
    assert len(got) == len(orders) and all(g["note"] and g["rule"] for g in got.values())
    assert got["pause|NBA|Rebounds"]["decision"] == "approve" and "NBA|Rebounds" in st[SO.OWNER_KEY]
    assert got["pause|NHL|Shots"]["decision"] == "override" and "NHL|Shots" not in st[SO.OWNER_KEY]
    assert got["resume|NFL|Rush"]["decision"] == "skip"
    assert got["publish|NBA|Assists"]["decision"] == "approve" and got["test|NHL|Points"]["decision"] == "approve"
    assert [got[f"bet|core|NBA|P{i}"]["decision"] for i in range(4)] == ["approve"] * 3 + ["skip"]
    assert [got[f"bet|pocket|NFL|L{i}"]["decision"] for i in range(4)] == ["approve"] * 3 + ["skip"]
    saved = OR.load("2026-12-01", get=st.get_)
    assert all(v["by"] == "auto" for v in saved.values())
    # a second pass decides nothing new; a losing Core lane sits out
    assert OR.auto_decide("2026-12-01", orders, get=st.get_, save=st.save_) == []
    d, note, _ = OR.conductor_call(orders[5], "⛔ Losing record", {})
    assert d == "skip" and "losing" in note
    # he changes the auto pause: the market comes back today
    OR.decide("2026-12-01", orders[0], "override", "I want it", get=st.get_, save=st.save_, by="you")
    assert "NBA|Rebounds" not in st[SO.OWNER_KEY]
    assert OR.load("2026-12-01", get=st.get_)["pause|NBA|Rebounds"]["by"] == "you"
    lines = OR.summary_lines("2026-12-01", get=st.get_)
    assert lines[0].startswith("Auto-conductor: ON") and any("Tonight's card" in ln for ln in lines)


def test_auto_switch():
    import orders as OR
    st = Store()
    assert OR.auto_on(get=st.get_)                                # on by default
    OR.set_auto(False, save=st.save_)
    assert not OR.auto_on(get=st.get_)


def test_taking_back_an_auto_resume_restores_the_pause():
    import orders as OR
    import shutoff as SO
    st = Store({SO.OWNER_KEY: {"NBA|Blocks": {"since": "2026-11-20"}}})
    r = {"id": "resume|NBA|Blocks", "kind": "resume", "sport": "NBA", "market": "Blocks"}
    OR.decide("2026-12-01", r, "approve", get=st.get_, save=st.save_, by="auto")
    assert "NBA|Blocks" not in st[SO.OWNER_KEY]
    OR.decide("2026-12-01", r, "skip", get=st.get_, save=st.save_)
    assert "NBA|Blocks" in st[SO.OWNER_KEY]


# ---------------------------------------------------------------- the Owner's card (Dec 1)
def test_owners_card_calls():
    import focus_list as FL
    import market_guide as MG
    import owner_card as OC
    guide = [{"sport": "NBA", "market": "Assists", "status": MG.PLAY, "n": 60, "w": 36, "l": 24, "roi": 0.08},
             {"sport": "NBA", "market": "Points", "status": MG.WATCH, "n": 20, "w": 10, "l": 10, "roi": 0.0},
             {"sport": "NHL", "market": "Shots on Goal", "status": MG.PASS, "n": 40, "w": 12, "l": 28, "roi": -0.3}]
    decisions = {
        "bet|core|NBA|C Points Over 10.5": {"kind": "bet", "decision": "approve", "sport": "NBA",
                                            "pick": "C Points Over 10.5", "stake": "1.25 u",
                                            "note": "On the card at 1.25 u. The model gives it 62%.", "price": -120},
        "bet|pocket|NFL|L 100+": {"kind": "bet", "decision": "approve", "sport": "NFL", "pick": "L 100+",
                                  "stake": "$5 / 0.1 u", "note": "On the card at $5."},
        "pause|NCAAMB|Moneyline": {"kind": "pause", "decision": "approve", "sport": "NCAAMB", "market": "Moneyline",
                                   "note": "Paused. -30% a pick over 40 picks. More text."},
    }

    def prop(pick, market, kind=FL.MONEY, edge=0.05):
        return {"kind": kind, "sport": "NBA" if market != "Shots on Goal" else "NHL", "pick": pick, "price": -110,
                "edge": edge, "open_as": "player", "src": {"market": market}, "what": "x"}
    rows = [prop("A Assists Over 5.5", "Assists"), prop("B Points Over 20.5", "Points"),
            prop("C Points Over 10.5", "Points"), prop("D Shots Over 2.5", "Shots on Goal"),
            prop("E Points Over 9.5", "Points", kind=FL.GAP), prop("F Points Over 8.5", "Points", edge=-0.01),
            {"kind": FL.MONEY, "sport": "NCAAMB", "pick": "Duke ML", "price": -150, "edge": 0.04, "open_as": "game",
             "market": "Moneyline"}]
    got = {r["pick"]: r for r in OC.build(rows, guide, decisions, {})}
    assert got["A Assists Over 5.5"]["call"] == OC.BET and got["A Assists Over 5.5"]["units"] == 1.0
    assert got["B Points Over 20.5"]["call"] == OC.TEST and got["B Points Over 20.5"]["units"] == 0.5
    assert got["C Points Over 10.5"]["call"] == OC.BET and got["C Points Over 10.5"]["units"] == 1.25
    assert "tonight's card" in got["C Points Over 10.5"]["why"]
    assert got["D Shots Over 2.5"]["call"] == OC.SKIP
    assert got["E Points Over 9.5"]["call"] == OC.PAPER
    assert got["F Points Over 8.5"]["call"] == OC.PAPER                       # no edge left at this price
    assert got["Duke ML"]["call"] == OC.SKIP and "paused" in got["Duke ML"]["why"]
    assert all(r["why"] for r in got.values())
    extra = OC.extra_card_rows(decisions, list(got.values()))
    assert [e["pick"] for e in extra] == ["L 100+"] and extra[0]["units"] == 0.1 and extra[0]["pocket"]
    assert OC.headline(list(got.values()), OC.paused_today(decisions, {})).startswith("**2** to bet")
    assert OC.stake_dollars(0.5, 20) == 10.0


# ---------------------------------------------------------------- Experiment log
def test_experiment_entries_and_impact():
    import experiments as EX
    st = Store()
    EX.add_note("2026-11-25", "Raised the bar", "NBA", "Rebounds", get=st.get_, save=st.save_)
    rows = EX.entries(get=st.get_, tunings=lambda: ([{"approved_ts": "2026-11-22T10:00", "sport": "NHL",
                                                      "market": "Points", "factor": 0.9, "active": 1}], [], []))
    srcs = {e["source"] for e in rows}
    assert {"Rule", "Tuning", "Your note"} <= srcs and rows == sorted(rows, key=lambda e: e["day"], reverse=True)
    note = next(e for e in rows if e["source"] == "Your note")
    picks = [{"_day": "2026-11-23", "sport": "NBA", "market": "Rebounds", "result": "loss", "price": -110},
             {"_day": "2026-11-26", "sport": "NBA", "market": "Rebounds", "result": "win", "price": 100,
              "clv_mark": "beat"},
             {"_day": "2026-11-26", "sport": "NBA", "market": "Points", "result": "win", "price": 100}]
    imp = EX.impact(note, picks)
    assert imp["before"]["n"] == 1 and imp["after"]["n"] == 1 and imp["after"]["beat"] == 1


# ---------------------------------------------------------------- H2's number
def test_h2_line_sheet_mark_and_score():
    import h2_line as HL
    st = Store()
    reads = [{"sport": "NBA", "player": "A", "market": "Points", "line": 20.5, "projection": 23.1, "time": "11:59 PM"},
             {"sport": "NBA", "player": "B", "market": "Points", "line": 10.5, "projection": 10.7, "time": "11:59 PM"},
             {"sport": "NBA", "player": "C", "market": "Rebounds", "line": 8.5, "projection": 6.0, "time": "11:59 PM"}]
    now = datetime(2026, 12, 1, 15, tzinfo=timezone.utc)
    assert HL.record_sheet("NBA", "2026-12-01", reads, now, st.get_, st.save_) == 2     # B: no view (gap < 0.5)
    assert HL.mark(23.1, 20.5, 21.5) == {"h2_move": "toward", "h2_share": round(1 / 2.6, 3)}
    assert HL.mark(6.0, 8.5, 9.0)["h2_move"] == "away" and HL.mark(6, 8.5, 8.5)["h2_move"] == "held"
    closes = {("a", "Points"): {"line": 21.5}, ("c", "Rebounds"): {"line": 9.0}}
    import props_engine as PE
    HL.grade_day("2026-12-01", ("NBA",), st.get_, st.save_,
                 closes=lambda s, d: {(PE.norm_name(k[0]), k[1]): v for k, v in closes.items()})
    rows = HL.rows_between(date(2026, 12, 1), date(2026, 12, 1), ("NBA",), st.get_)
    sc = HL.score(rows)
    assert sc["toward"] == 1 and sc["away"] == 1 and sc["beat"] == 0.5
    assert {r["market"] for r in HL.by_market(rows)} == {"Points", "Rebounds"}


# ---------------------------------------------------------------- Capper league
def test_league_locks_picks_and_scores_against_the_model():
    import league as LG
    import pick_ledger as PL
    st = Store()
    assert LG.add_capper("Deezy", st.get_, st.save_) and LG.add_capper("deezy ", st.get_, st.save_)
    assert LG.cappers(st.get_) == ["Deezy"]
    read = {"sport": "NBA", "player": "A", "market": "Points", "line": 20.5, "game": "X @ Y", "time": "11:59 PM"}
    now = datetime(2026, 12, 1, 15, tzinfo=timezone.utc)
    assert LG.add_pick("Deezy", "2026-12-01", read, "Over", -115, now=now, get=st.get_, save=st.save_) == "ok"
    assert LG.add_pick("Deezy", "2026-12-01", read, "Over", -115, now=now, get=st.get_, save=st.save_) == "dupe"
    assert LG.add_pick("Deezy", "2026-12-01", read, "Over", 50, now=now, get=st.get_, save=st.save_) == "bad"
    late = datetime(2026, 12, 2, 6, tzinfo=timezone.utc)
    assert LG.add_pick("Deezy", "2026-12-01", dict(read, player="B"), "Under", -110, now=late, get=st.get_,
                       save=st.save_) == "started"
    key = PL.KEY.format(kind="league", sport=LG.slug("Deezy"), day="2026-12-01")
    cur = st[key]
    for r in cur["rows"].values():
        r.update(result="win", clv_mark="beat")
    st[key] = dict(cur, graded_at="2026-12-02T12:00:00")
    rows = LG.standings(date(2026, 12, 3), 30, get=st.get_, include_model=False)
    assert rows[0]["name"] == "Deezy" and rows[0]["w"] == 1 and rows[0]["beat"] == 1.0


def test_grade_day_grades_league_ledgers():
    import pick_ledger as PL
    src = open("pick_ledger.py").read()
    assert '"league" in kinds' in src and "capper ledger(s) graded" in src
    assert "capper" in PL.KEEP and "projection" in PL.KEEP


# ---------------------------------------------------------------- Risk desk
def test_risk_desk_stacks_and_open_bets():
    import risk_desk as RD
    g = RD.group([{"game": "A @ B", "side": "Over", "pick": f"p{i}", "sport": "NBA"} for i in range(3)]
                 + [{"game": "C @ D", "side": "Under", "pick": "q", "sport": "NHL"}])
    assert g[0]["game"] == "A @ B" and g[0]["stack"] == "Over" and g[1]["stack"] is None
    ob = RD.open_bets([{"stake": 10, "entry_odds": 100, "game": "A @ B", "sport": "NBA"},
                       {"stake": 5, "entry_odds": -110, "result": "win", "game": "A @ B"}])
    assert ob["n"] == 1 and ob["risk"] == 10 and abs(ob["to_win"] - 10) < 1e-9


# ---------------------------------------------------------------- Book accounts
def test_book_accounts_usable_and_per_book():
    import book_accounts as BA
    acc = {"draftkings": {"balance": 200}, "fanduel": {"limited": True}, "betmgm": {"balance": 0}, "caesars": {}}
    assert BA.usable(acc) == ["draftkings", "caesars"]
    assert BA.key_of("DraftKings") == "draftkings"
    pb = BA.per_book([{"book": "DraftKings", "stake": 10, "entry_odds": 100, "result": "win", "close_odds": -110},
                      {"book": "draftkings", "stake": 10, "entry_odds": -110, "result": "loss", "category": "BOOST"}])
    d = pb["draftkings"]
    assert d["bets"] == 2 and d["pnl"] == 0 and d["promo_bets"] == 1 and d["beat"] == 1.0
    st = Store()
    assert BA.save_all({"draftkings": {"balance": 5, "notes": ""}}, save=st.save_, get=st.get_, today="2026-12-01")
    assert st[BA.KEY] == {"draftkings": {"balance": 5, "updated": "2026-12-01"}}
    BA.save_all({"draftkings": {"balance": 5}}, save=st.save_, get=st.get_, today="2026-12-09")   # unchanged: keeps
    assert st[BA.KEY]["draftkings"]["updated"] == "2026-12-01"
    BA.save_all({"draftkings": {"balance": 9}}, save=st.save_, get=st.get_, today="2026-12-09")
    assert st[BA.KEY]["draftkings"]["updated"] == "2026-12-09"


# ---------------------------------------------------------------- usage, RG, data
def test_usage_counts_pages_and_sessions():
    import usage as US
    st = Store()
    US._PENDING.clear()
    US._SEEN.clear()
    US.hit("public", "today", "s1", now=0, day="2026-12-01")
    US.hit("public", "today", "s1", now=0, day="2026-12-01")
    US.hit("public", "best_bets", "s2", now=0, day="2026-12-01")
    assert US.flush(save=st.save_, get=st.get_) == 1
    got = st[US.KEY.format(day="2026-12-01")]
    assert got["pages"]["public|today"] == 2 and got["sessions"]["public"] == 2
    US.hit("public", "today", "s3", now=0, day="2026-12-01")
    US.flush(save=st.save_, get=st.get_)
    assert st[US.KEY.format(day="2026-12-01")]["pages"]["public|today"] == 3


def test_rg_line_and_checklist():
    import rg as RG
    assert "1-800-MY-RESET" in RG.line({}) and "21+" in RG.line({})
    assert RG.helpline({"helpline": "X"}) == "X"
    cl = RG.checklist({"footer_on": True, "marks": {"terms": True}})
    by = {r["key"]: r for r in cl}
    assert by["footer"]["done"] and by["footer"]["auto"] and by["terms"]["done"] and not by["privacy"]["done"]


def test_data_moat_exports_from_ledgers():
    import data_moat as DM
    import pick_ledger as PL
    st = Store()
    st[PL.KEY.format(kind="money", sport="NBA", day="2026-11-25")] = {"rows": {
        "k": {"sport": "NBA", "pick": "A Points Over 20.5", "market": "Points", "line": 20.5, "price": -110,
              "result": "win", "clv_mark": "beat", "first_seen": "2026-11-25T15:00:00"}}}
    rows = DM.shown_picks(date(2026, 11, 25), date(2026, 11, 25), get=st.get_)
    assert len(rows) == 1 and rows[0]["vs_close"] == "beat" and rows[0]["list"] == "money"


# ---------------------------------------------------------------- pages render (no store: empty states)
@pytest.mark.parametrize("page", ["80_Long_Shot_Finder", "79_Owners_Card", "70_Morning_Orders", "71_Experiment_Log", "72_H2_Line", "73_Capper_League",
                                  "74_Risk_Desk", "75_Book_Accounts", "76_Data_Moat", "77_Business",
                                  "78_Responsible_Gaming"])
def test_conductor_pages_render(page):
    from streamlit.testing.v1 import AppTest
    import streamlit as st
    st.cache_data.clear()
    at = AppTest.from_file(f"views/{page}.py", default_timeout=60).run()
    assert not at.exception, at.exception


def test_conductor_pages_are_office_only():
    import office as OF
    src = open("streamlit_app.py").read()
    for k in ("70", "71", "72", "73", "74", "75", "76", "77", "78", "79"):
        assert OF.is_office_page(k)
    assert "🎼 CONDUCTOR" in OF.SECTION_ORDER
    assert "_page_extras(audience" in src and "_rg_footer(audience)" in src
