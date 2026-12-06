"""Dec 6 (owner OK): lean types and 💰 props that lost clearly are shown as reads, never as picks."""
import pick_gate as PG
import props_engine as PE


def test_evidence_paused_markets():
    assert PG.paused("NBA", "Total") and PG.paused("NCAAF", "Spread") and PG.paused("NCAAMB", "Total")
    assert PG.paused("NHL", "Spread")                           # puck line: 60% hit against 65% needed
    assert not PG.paused("NCAAMB", "Spread")


def test_home_spread_lean_not_a_line_pick():
    home = {"league": "NCAAMB", "game": "Butler Bulldogs @ North Carolina Tar Heels",
            "best": "North Carolina Tar Heels -6.5", "bet_market": "Spread"}
    road = dict(home, best="Butler Bulldogs +6.5")
    assert PG.home_spread_lean(home) and not PG.home_spread_lean(road)
    assert PG.line_pick_ok(home) is False


def test_money_props_off():
    assert PE.MONEY_PAUSED is True
    assert PE.money_sports() == ()


def test_all_picks_line_list_skips_paused(monkeypatch):
    import customer_today as CT
    import pick_records as PR
    monkeypatch.setattr(PR, "annotate_leans", lambda rows, f=None: None)
    monkeypatch.setattr(PR, "lean_use", lambda r: "🎯 Single only")
    rows = [{"sport": "NHL", "league": "NHL", "game": "Edmonton Oilers @ Chicago Blackhawks",
             "best": "Chicago Blackhawks +1.5", "bet_market": "Spread", "time": "7:00 PM"},
            {"sport": "NCAAMB", "league": "NCAAMB", "game": "Butler Bulldogs @ North Carolina Tar Heels",
             "best": "Butler Bulldogs +6.5", "bet_market": "Spread", "time": "3:00 PM"},
            {"sport": "NCAAMB", "league": "NCAAMB", "game": "Butler Bulldogs @ North Carolina Tar Heels",
             "best": "North Carolina Tar Heels -6.5", "bet_market": "Spread", "time": "3:00 PM"}]
    out = CT.line_picks(rows, records_for=lambda lg: {})
    assert [r["Pick"] for r in out] == ["Butler Bulldogs +6.5"]
