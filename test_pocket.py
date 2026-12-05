"""Nov 30 (owner): Pocket plays."""
from datetime import date

import pocket as PK


def _r(player, market, price, chance, ev, proj=5.0, main=4.5, flags=""):
    return {"Player": player, "Market": market, "Price": price, "Honest chance": chance, "EV per $1": ev,
            "Projection": proj, "Main line": main, "Flags": flags, "pick": f"{player} {market}", "time": "8:15 PM"}


def test_rule_and_order():
    nfl = {"rows": [_r("Irving", "Rush Yards", 1360, 0.081, 0.19, 100, 84.5),
                    _r("Irving", "Rush Yards", 1860, 0.066, 0.29, 100, 84.5),
                    _r("Gainwell", "Rush Yards", 2100, 0.138, 2.0, 54, 22.5,
                       "projection far from the book's line — check news first")]}
    nba = {"rows": [_r("Rollins", "Threes Made", 2700, 0.057, 0.59, 2.1, 1.5),
                    _r("Herro", "Points", 1280, 0.07, -0.05, 25, 20.5),          # not worth it
                    _r("Flagg", "Assists", 1460, 0.073, 0.13, 12.0, 6.5)]}       # model far from the book
    got = PK.plays({"NFL": nfl, "NBA": nba})
    assert [(r["sport"], r["Player"]) for r in got] == [("NFL", "Irving"), ("NBA", "Rollins")]
    assert got[0]["tier"] == PK.PROVEN and got[0]["Price"] == 1860 and got[1]["tier"] == PK.UNPROVEN
    assert PK.plays({"NFL": nfl}, started=lambda r: True) == []


def test_record():
    saved = {"rows": [_r("Irving", "Rush Yards", 1000, 0.1, 0.1, 100, 84.5)]}
    grade = lambda rows, sp, d: [dict(r, Hit="✅" if d.endswith("29") else "❌") for r in rows]   # noqa: E731
    rec = PK.record(date(2026, 11, 30), days=3, sports_=["NFL"], load=lambda sp, d: saved, grade=grade)
    assert {k: rec[PK.PROVEN][k] for k in ("n", "w", "units")} == {"n": 3, "w": 1, "units": 10.0 - 2}
    assert rec[PK.PROVEN]["be"] > 0                                    # Dec 5: the hit rate the prices need, summed
    assert rec[PK.UNPROVEN]["n"] == 0


def test_office_page_registered():
    import office as OF
    assert OF.PAGES.get("68") == "📒 MONEY"
    assert "Pocket Plays" in open("streamlit_app.py").read()


def test_page_renders(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import long_shots_scan as LSS
    saved = {"at": "2026-11-30T23:52:00", "rows": [_r("Irving", "Rush Yards", 1360, 0.081, 0.19, 100, 84.5)]}
    monkeypatch.setattr(LSS, "load", lambda sp, d, get=None, live=None: saved if sp == "NFL" else None)
    import pick_ledger as PL
    monkeypatch.setattr(PL, "started", lambda day, r, now=None: False)
    at = AppTest.from_file("views/68_Pocket_Plays.py", default_timeout=60).run()
    assert not at.exception, at.exception
    assert any("Irving" in str(list(d.value.get("Pick", []))) for d in at.dataframe)



def test_unproven_go_to_the_watch_list_dec1(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import long_shots_scan as LSS
    import pick_ledger as PL
    saved = {"at": "2026-11-30T23:52:00", "rows": [_r("Rollins", "Threes Made", 2700, 0.057, 0.59, 2.1, 1.5)]}
    monkeypatch.setattr(LSS, "load", lambda sp, d, get=None, live=None: saved if sp == "NBA" else None)
    monkeypatch.setattr(PL, "started", lambda day, r, now=None: False)
    at = AppTest.from_file("views/68_Pocket_Plays.py", default_timeout=60).run()
    assert not at.exception, at.exception
    assert any("No pocket plays right now" in i.value for i in at.info)
    assert any(e.label.startswith("👀 Watch list — 1 value long shot") for e in at.expander)
