"""Dec 2 (owner): the official card's baseline record (official.py)."""
from datetime import datetime, timedelta, timezone

import official as OF

NOW = datetime(2026, 12, 2, 15, 30, tzinfo=timezone.utc)                 # 10:30 AM ET, before the baseline


def _store():
    data = {}
    return data, (lambda k, d=None: data.get(k, d)), (lambda k, v: data.__setitem__(k, v))


def test_leg_price_breaks_the_three_pick_entry_even():
    assert OF.leg_price("pick6") == -141                       # 5x: 58.5% a leg
    assert OF.leg_price("prizepicks") == -122                  # 6x: 55.0% a leg


def test_only_picks_for_games_at_or_after_the_baseline_and_not_started(monkeypatch):
    import pick_ledger as PL
    data, get, save = _store()
    monkeypatch.setattr(PL, "_get", lambda key, g=None: data.get(key, {}))
    monkeypatch.setattr(PL, "_save", lambda key, v, s=None: data.__setitem__(key, v))
    early = {"sport": "NCAAMB", "player": "A", "market": "Points", "side": "Over", "line": 10.5, "price": -110,
             "kickoff": "2026-12-02T15:00:00Z"}                                       # 10 AM: before the baseline
    noon = dict(early, player="B", kickoff="2026-12-02T17:00:00Z")
    leg = {"sport": "NBA", "player": "C", "market": "Points", "side": "Less", "app_line": 20.5, "chance": 0.63,
           "game": "X @ Y", "kickoff": "2026-12-03T00:00:00Z"}
    n = OF.capture("2026-12-02", core=[early, noon], pickem={"pick6": [leg]}, now=NOW)
    assert n == 2
    rows = OF.rows_between("2026-12-02", "2026-12-02")
    picks = {r["player"]: r for r in rows}
    assert set(picks) == {"B", "C"} and picks["C"]["side"] == "Under" and picks["C"]["price"] == -141
    assert picks["B"]["stake"] == 1.0 and picks["C"]["lane"] == "pickem"
    # first sighting wins: a later, better price never replaces it
    assert OF.capture("2026-12-02", core=[dict(noon, price=+150)], now=NOW + timedelta(minutes=5)) == 0
    # a game that has started is never added
    late = dict(noon, player="D", kickoff="2026-12-02T15:45:00Z")
    assert OF.capture("2026-12-02", core=[late], now=datetime(2026, 12, 2, 16, 0, tzinfo=timezone.utc)) == 0


def test_pnl_roi_at_stake_and_price():
    rows = [{"result": "win", "price": -122, "stake": 1.0, "lane": "pickem", "sport": "NBA", "_day": "2026-12-02"},
            {"result": "loss", "price": +120, "stake": 0.5, "lane": "value", "sport": "NBA", "_day": "2026-12-02"},
            {"result": "void", "price": -110, "stake": 1.0, "lane": "core", "sport": "NHL", "_day": "2026-12-02"},
            {"price": -110, "stake": 1.0, "lane": "core", "sport": "NHL", "_day": "2026-12-03"}]
    s = OF.summarize(rows)
    assert (s["w"], s["l"], s["void"], s["open"]) == (1, 1, 1, 1)
    assert round(s["units"], 3) == round(100 / 122 - 0.5, 3) and s["staked"] == 1.5
    assert round(s["roi"], 4) == round((100 / 122 - 0.5) / 1.5, 4) and s["dollars"] == s["units"] * 100
    assert s["by"]["lane:value"]["units"] == -0.5 and s["daily"][-1]["day"] == "2026-12-03"


def test_the_archive_is_frozen_once_saved():
    data, get, save = _store()
    data[OF.ARCHIVE_KEY] = {"from": "2026-11-21", "to": "2026-12-01", "ledgers": [{"label": "x"}]}
    assert OF.archive(get, save)["ledgers"] == [{"label": "x"}]


def test_official_record_page_renders(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(OF, "record", lambda day=None, get=None: dict(OF.summarize([
        {"result": "win", "price": -122, "stake": 1.0, "lane": "pickem", "sport": "NBA", "_day": "2026-12-02",
         "pick": "C Points Under 20.5 (pick6)", "app": "pick6", "first_seen": "2026-12-02T15:31:00+00:00"}]),
        rows=[{"result": "win", "price": -122, "stake": 1.0, "lane": "pickem", "sport": "NBA", "_day": "2026-12-02",
               "pick": "C Points Under 20.5 (pick6)", "app": "pick6", "first_seen": "2026-12-02T15:31:00+00:00",
               "player": "C Player", "game": "X @ Y", "kickoff": "2026-12-03T00:10:00Z"}]))
    monkeypatch.setattr(OF, "archive", lambda get=None, save=None: {"from": "2026-11-21", "to": "2026-12-01",
                                                                     "snapped": "2026-12-02", "ledgers": []})
    at = AppTest.from_file("views/82_Official_Record.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(m.label == "Record (total, since 12/2)" and m.value == "1–0" for m in at.metric)
    assert any("Past official picks (1)" in m.value for m in at.markdown)
    assert any("Open picks (0)" in m.value for m in at.markdown)
    picks = next(d.value for d in at.dataframe if "Pick" in d.value.columns)
    assert list(picks["Result"]) == ["✅ Win"] and list(picks.columns)[0] == "Result"   # Dec 3: first, colored
    assert list(picks["Player"]) == ["C Player"] and list(picks["Game"]) == ["X @ Y"]   # a tap opens his card
    assert "Market" in picks.columns                                     # Dec 3: ... on this pick's prop
    assert list(picks["Game time (ET)"]) == ["Wed Dec 2, 7:00 PM"]                  # the listed tip


def test_official_record_filters_by_the_sidebar_sport(monkeypatch):
    from streamlit.testing.v1 import AppTest
    rows = [{"result": "win", "price": -122, "stake": 1.0, "lane": "pickem", "sport": "NBA", "_day": "2026-12-02",
             "pick": "C Points Under 20.5", "player": "C", "game": "X @ Y", "kickoff": "2026-12-03T00:10:00Z"},
            {"result": "loss", "price": -141, "stake": 1.0, "lane": "pickem", "sport": "NHL", "_day": "2026-12-02",
             "pick": "D SOG Under 2", "player": "D", "game": "X @ Y", "kickoff": "2026-12-03T00:10:00Z"}]
    monkeypatch.setattr(OF, "record", lambda day=None, get=None: dict(OF.summarize(rows), rows=rows))
    monkeypatch.setattr(OF, "archive", lambda get=None, save=None: {"from": "2026-11-21", "to": "2026-12-01",
                                                                     "snapped": "2026-12-02", "ledgers": []})
    at = AppTest.from_file("views/82_Official_Record.py", default_timeout=60)
    at.session_state["cc_all"] = False
    at.session_state["sport"] = "NBA"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(m.label == "Record (total, since 12/2)" and m.value == "1–0" for m in at.metric)


def test_official_record_shows_the_prior_day_beside_the_total(monkeypatch):
    # Dec 4 (owner): the total record, and the prior day's next to it
    from datetime import datetime, timedelta
    import pytz
    from streamlit.testing.v1 import AppTest
    y = (datetime.now(pytz.timezone("US/Eastern")) - timedelta(days=1)).strftime("%Y-%m-%d")
    base = {"price": -122, "stake": 1.0, "lane": "pickem", "sport": "NBA", "pick": "C Points Under 20.5",
            "player": "C", "game": "X @ Y", "kickoff": "2026-12-03T00:10:00Z"}
    rows = [dict(base, result="win", _day=y), dict(base, result="loss", _day=y), dict(base, result="loss", _day=y),
            dict(base, result="win", _day="2026-12-02")]
    monkeypatch.setattr(OF, "record", lambda day=None, get=None: dict(OF.summarize(rows), rows=rows))
    monkeypatch.setattr(OF, "archive", lambda get=None, save=None: {"from": "2026-11-21", "to": "2026-12-01",
                                                                     "snapped": "2026-12-02", "ledgers": []})
    at = AppTest.from_file("views/82_Official_Record.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    m = {x.label.split(" (")[0]: x for x in at.metric}
    assert m["Record"].value == "2–2" and m["Yesterday"].value == "1–2"
