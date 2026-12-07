"""Dec 7 (owner): the CTO picks page (Owner Office)."""
import betlog as BL
import cto_picks as CP


def _bets():
    hdr = {"id": 1, "ticket": "CTO test ticket", "market": BL.PARLAY_MARKET, "slate_date": "2026-12-08", "stake": 1,
           "entry_odds": 500, "result": "loss", "notes": "CTO test,paid=0.4", "book": "TestBook"}
    legs = [{"id": 2 + i, "ticket": "CTO test ticket", "market": "Receptions", "player": f"P{i}", "side": "Over",
             "line": 1.5, "slate_date": "2026-12-08", "stake": 0, "result": r}
            for i, r in enumerate(["win", "loss", "loss", "win", "win", "push"])]
    mine = {"id": 20, "ticket": "Test ticket A", "market": BL.PARLAY_MARKET,
            "slate_date": "2026-12-01", "stake": 1, "entry_odds": 300, "result": "loss"}
    mine2 = {"id": 21, "market": "Points", "player": "X", "side": "Over", "line": 20.5, "slate_date": "2026-12-08",
             "stake": 1, "entry_odds": -110, "result": "win"}
    return [hdr, *legs, mine, mine2]


def test_split_and_tally():
    sp = CP.split(_bets())
    assert [b["id"] for b in sp["cto"]] == [1]
    assert [b["id"] for b in sp["owner"]] == [21]                     # before SINCE drops out
    t = CP.tally(sp["cto"])
    assert (t["w"], t["l"], t["staked"]) == (0, 1, 1.0) and t["pnl"] == -0.6      # a Flex paid back part
    legs = CP.leg_record(_bets(), sp["cto"])
    assert (legs["w"], legs["l"], legs["p"]) == (3, 2, 1)


def test_is_cto_by_notes():
    assert CP.is_cto({"notes": "CTO single"}) and not CP.is_cto({"notes": "bonus"})


def test_page_renders(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(BL, "list_bets", lambda *a, **k: _bets())
    at = AppTest.from_file("views/89_CTO_Picks.py", default_timeout=60).run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "CTO tickets (total)" in labels and "You, same stretch" in labels


def test_registered_office_only():
    import office as OF
    assert OF.is_office_page("89")
    assert '"CTO Picks"}' in open("streamlit_app.py").read()


def test_fix_fields_result():
    bet = {"id": 1, "result": "loss", "side": "Under", "line": 2.0}
    chg, errs = BL.fix_fields(bet, result="push")
    assert errs == [] and chg == {"result": "push"}
    assert BL.fix_fields(bet, result="loss") == ({}, [])
    assert BL.fix_fields(bet, result="")[0] == {"result": None}          # back to open
    assert BL.fix_fields(bet, result="maybe")[1]


def test_fix_a_parlay_leg_without_a_price():
    leg = {"id": 9, "result": "loss", "entry_odds": None, "stake": 0}
    chg, errs = BL.fix_fields(leg, entry_odds="", result="push", stake="0")
    assert errs == [] and chg == {"result": "push"}
    assert BL.fix_fields({"entry_odds": -110}, entry_odds="")[1]           # a priced bet still needs its price
