from datetime import date

import market_guide as MG


def test_status():
    assert MG.status({"n": 60, "roi": 0.04, "beat": 30, "lost": 20}) == MG.PLAY
    assert MG.status({"n": 60, "roi": 0.04, "beat": 20, "lost": 30}) == MG.WATCH      # winning but losing the close
    assert MG.status({"n": 40, "roi": -0.2, "beat": 10, "lost": 10}) == MG.PASS
    assert MG.status({"n": 10, "roi": -0.5}) == MG.WATCH
    assert MG.status({"n": 80, "roi": 0.2, "beat": 50, "lost": 10}, off=True) == MG.PASS


def test_guide_groups_props_and_lines():
    def rows_fn(kind, sp, ds):
        if ds != "2026-11-25":
            return []
        if kind == "money" and sp == "NBA":
            return [{"sport": "NBA", "player": f"p{i}", "market": "Points", "side": "Over", "result": "win",
                     "price": -110, "clv_mark": "beat"} for i in range(3)]
        if kind == "games" and sp == "NCAAMB":
            return [{"pick": "Duke -4", "result": "loss", "price": -110, "money_market": "Spread"}]
        return []
    g = MG.guide(date(2026, 11, 27), rows_fn=rows_fn)
    by = {(r["sport"], r["market"]): r for r in g}
    assert by[("NBA", "Points")]["n"] == 3 and by[("NBA", "Points")]["status"] == MG.WATCH
    assert by[("NCAAMB", "Spread")]["l"] == 1


def test_page_renders(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(MG, "guide", lambda d, **k: [{"sport": "NBA", "market": "Points", "status": MG.PLAY, "n": 60,
                                                      "w": 35, "l": 25, "units": 6.1, "roi": 0.1, "beat": 30,
                                                      "lost": 15, "moved": 45}])
    at = AppTest.from_file("views/69_Market_Guide.py", default_timeout=60).run()
    assert not at.exception, at.exception
    assert list(at.dataframe[0].value["Status"]) == [MG.PLAY]
