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
    src = open("streamlit_app.py").read()
    assert '"CTO Picks"}' in src or '"CTO Picks",' in src[src.index("owner_only_titles"):src.index("owner_only_titles") + 2000]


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


# Dec 7: the CTO's own ledger (singles + 6-leg pick'em entries), a submit indicator, W-L like the other records
from datetime import datetime, timezone

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
KO = "2026-12-09T00:30:00Z"


def _single(**k):
    return dict({"sport": "NBA", "player": "Test Player", "market": "Points", "side": "Over", "line": 20.5,
                 "price": -110, "book": "draftkings", "game": "A @ B", "kickoff": KO}, **k)


def _leg(i):
    return {"sport": "NBA", "player": f"Leg {i}", "market": "Rebounds", "side": "Under", "line": 7.5, "game": "A @ B",
            "kickoff": KO}


def test_validate_caps_and_shapes():
    ok, errs = CP.validate({"day": "2026-12-08", "singles": [_single()] * 6,
                            "entries": [{"app": "prizepicks", "legs": [_leg(i) for i in range(6)]}]}, NOW)
    assert errs == [] and len(ok[(CP.KIND_SINGLE, "NBA")]) == 6 and len(ok[(CP.KIND_PICKEM, "NBA")]) == 6
    _, errs = CP.validate({"day": "2026-12-08", "singles": [_single()] * 7}, NOW)
    assert any("cap is 6" in e for e in errs)
    _, errs = CP.validate({"day": "2026-12-08", "entries": [{"app": "pick6", "legs": [_leg(i) for i in range(5)]}]}, NOW)
    assert any("are 6" in e for e in errs)
    _, errs = CP.validate({"day": "2026-12-08", "singles": [_single(kickoff="2026-12-08T14:00:00Z")]}, NOW)
    assert any("already started" in e for e in errs)


def test_game_line_single_resolves_the_game():
    ok, errs = CP.validate({"day": "2026-12-08", "singles": [
        {"sport": "NCAAMB", "game": "Road U @ Home U", "market": "Spread", "side": "away", "line": 6.5, "price": -110}]},
        NOW, resolve=lambda d, sp, g: {"game_id": 7, "kickoff": KO, "game": g})
    r = ok[(CP.KIND_SINGLE, "NCAAMB")][0]
    assert errs == [] and r["game_id"] == 7 and r["money_market"] == "Spread" and r["money_side"] == "away"


def test_submit_all_or_nothing_and_indicator():
    store, added = {}, []
    got = CP.submit({"day": "2026-12-08", "singles": [_single(), _single(player="X", side="Banana")]}, NOW,
                    add=lambda *a: added.append(a) or 1, save=store.__setitem__, get=store.get)
    assert not got["ok"] and added == [] and store == {}                   # one bad pick: nothing recorded
    got = CP.submit({"day": "2026-12-08", "singles": [_single()],
                     "entries": [{"app": "prizepicks", "legs": [_leg(i) for i in range(6)]}]}, NOW,
                    add=lambda kind, sp, day, rs, now: len(rs), save=store.__setitem__, get=store.get)
    assert got["ok"] and got["singles"] == 1 and got["legs"] == 6
    sub = CP.submissions("2026-12-08", get=store.get)
    assert sub[-1]["singles"] == 1 and sub[-1]["entries"] == 1


def test_ledger_tally_like_the_other_records():
    t = CP.ledger_tally([{"result": "win", "price": -110}, {"result": "loss", "price": 150}, {"result": "push"},
                         {"result": None}, {"result": "win", "app": "pick6"}])
    assert (t["w"], t["l"], t["p"], t["open"]) == (2, 1, 1, 1)
    assert abs(t["units"] - (100 / 110 - 1 + 100 / 122)) < 0.01      # rounded to cents


def test_pickem_legs_keep_one_row_per_entry():
    import pick_ledger as PL
    a = PL.row_key({"sport": "NBA", "player": "X", "market": "Points", "side": "Over", "entry": "pp-1"})
    b = PL.row_key({"sport": "NBA", "player": "X", "market": "Points", "side": "Over", "entry": "pp-2"})
    assert a != b and PL.row_key({"sport": "NBA", "player": "X", "market": "Points", "side": "Over"}).count("|") == 3


def test_ticket_scripts_print_counts_only_in_actions(monkeypatch, capsys):
    """Dec 7 (owner): the repo's job logs are public -- no players, markets, stakes or ticket names in Actions."""
    import log_plays as LP
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    LP._say("logged: Secret Player Points Over 20.5 @ -110", "logged 1 ticket (3 legs).")
    LP._say("skip (already logged): Secret Player Points Over 20.5")
    out = capsys.readouterr().out
    assert "Secret Player" not in out and "logged 1 ticket (3 legs)." in out
    monkeypatch.delenv("GITHUB_ACTIONS")
    LP._say("local detail")
    assert "local detail" in capsys.readouterr().out
