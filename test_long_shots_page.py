"""AppTest for the Long Shots look-back (a past date): saved model reads + box scores -> rungs with results."""
import datetime
from pathlib import Path

from streamlit.testing.v1 import AppTest

HERE = Path(__file__).parent


def test_past_date_shows_rungs_and_results(monkeypatch):
    import best_bets_data as BBD
    import model_store as MS
    import nba_engine
    import postgame as PG
    snap = {"sport": "NBA", "slate_date": "2026-11-09", "game": "New Orleans Pelicans @ Golden State Warriors",
            "team": "NO", "opp": "GS", "player": "Jeremiah Fears", "market": "Assists", "projection": 5.98,
            "line": 4.5, "p_model": 0.70, "ts": "1"}
    monkeypatch.setattr(MS, "load_snapshots", lambda sport, dates: [dict(snap)])
    monkeypatch.setattr(MS, "load_odds", lambda *a, **k: None)
    monkeypatch.setattr(PG, "fetch_results", lambda *a, **k: {})
    monkeypatch.setattr(PG, "grade", lambda snaps, res: [dict(s, actual=8) for s in snaps])
    monkeypatch.setattr(nba_engine, "build_slate", lambda d, *a, **k: ([], []))
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: None)
    at = AppTest.from_file(str(HERE / "views" / "53_Long_Shots.py"), default_timeout=60)
    at.session_state["sport"] = "NBA"
    at.session_state["cc_all"] = False
    at.session_state["longshots_date"] = datetime.date(2026, 11, 9)
    at.run()
    assert not at.exception, at.exception
    txt = " ".join(m.value for m in at.markdown)
    assert "rungs hit" in txt
    df = next(d.value for d in at.dataframe if "Bet" in d.value.columns)     # Nov 19: the breakdown comes first
    assert "8+ Assists" in set(df["Bet"]) and "✅" in set(df["Hit"])
    assert any(d.value.columns.tolist()[:2] == ["Chance", "Picks"] for d in at.dataframe)     # the range breakout
    at.radio(key="ls_past_show").set_value("❌ Misses only").run()               # only the misses
    df = next(d.value for d in at.dataframe if "Bet" in d.value.columns)
    assert set(df["Hit"]) <= {"❌"}


def test_nfl_past_date_uses_nfl_markets_and_warning(monkeypatch):
    import best_bets_data as BBD
    import model_store as MS
    import nfl_engine
    import postgame as PG
    snap = {"sport": "NFL", "slate_date": "2026-11-09", "game": "Atlanta Falcons @ New Orleans Saints",
            "team": "ATL", "opp": "NO", "player": "Bijan Robinson", "market": "Rush Yards", "projection": 88.0,
            "line": 79.5, "p_model": 0.60, "ts": "1"}
    monkeypatch.setattr(MS, "load_snapshots", lambda sport, dates: [dict(snap)])
    monkeypatch.setattr(MS, "load_odds", lambda *a, **k: None)
    monkeypatch.setattr(PG, "fetch_results", lambda *a, **k: {})
    monkeypatch.setattr(PG, "grade", lambda snaps, res: [dict(s, actual=112) for s in snaps])
    monkeypatch.setattr(nfl_engine, "build_slate", lambda d, *a, **k: ([], []))
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: None)
    at = AppTest.from_file(str(HERE / "views" / "53_Long_Shots.py"), default_timeout=60)
    at.session_state["sport"] = "NFL"
    at.session_state["cc_all"] = False
    at.session_state["longshots_date"] = datetime.date(2026, 11, 9)
    at.run()
    assert not at.exception, at.exception
    assert "Rush Yards" in at.warning[0].value
    df = next(d.value for d in at.dataframe if "Bet" in d.value.columns)
    assert any("Rush Yards" in b for b in df["Bet"])


def test_today_leads_with_the_long_shot_ticket(monkeypatch):
    """Nov 28: tonight's ticket -- legs, both odds, the bigger payout and a post for Discord -- above the scan."""
    import best_bets_data as BBD
    import injury_check as IC
    import long_shots_scan as LSS
    import longshot_ticket as LT
    import nba_engine
    from test_longshot_ticket import ROWS
    monkeypatch.setattr(LSS, "load", lambda sport, day, get=None, live=None: {"at": "2026-11-28T18:58:00+00:00",
                                                                             "rows": [dict(r) for r in ROWS], "games": 5})
    monkeypatch.setattr(LT, "saved", lambda sport, day, get=None: None)
    monkeypatch.setattr(LT, "history", lambda sport, today, days=60, get=None: [])
    monkeypatch.setattr(IC, "entries", lambda sport, now=None: [
        {"name": "Anthony Black", "team": "Orlando Magic", "abbr": "ORL", "status": "out"}])
    monkeypatch.setattr(nba_engine, "build_slate", lambda d, *a, **k: ([], []))
    monkeypatch.setattr(BBD, "get_odds_api_key", lambda: None)
    at = AppTest.from_file(str(HERE / "views" / "53_Long_Shots.py"), default_timeout=60)
    at.session_state["sport"] = "NBA"
    at.session_state["cc_all"] = False
    at.run()
    assert not at.exception, at.exception
    txt = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "long-shot ticket" in txt and "Desmond Bane 6+ Assists" in txt and "Marcus Smart 4+ Assists" in txt
    assert "Anthony Black (ORL)" in txt and "Bigger payout" in txt and "Paper record" in txt
    assert any("Model: about 1 in" in c.value for c in at.code)
    assert any(m.label == "Ticket pays" for m in at.metric)


def test_all_sports_lists_every_sports_scan(monkeypatch):
    """Nov 30 (owner: "how come I cannot choose all sports?")."""
    import long_shots_scan as LSS
    scans = {"NBA": {"at": "x", "rows": [{"Player": "A", "Bet": "8+ Assists", "Market": "Assists", "Price": 600,
                                          "Honest chance": 0.2, "EV per $1": 0.4, "Before record": 0.3, "pick": "A 8+ Assists"}],
                     "top": [{"Player": "A", "Bet": "8+ Assists", "Market": "Assists", "Price": 600, "Honest chance": 0.2,
                              "EV per $1": 0.4, "pick": "A 8+ Assists"}]},
             "NFL": {"at": "x", "rows": [{"Player": "B", "Bet": "120+ Rush Yards", "Market": "Rush Yards", "Price": 900,
                                          "Honest chance": 0.15, "EV per $1": 0.5, "Before record": 0.2,
                                          "pick": "B 120+ Rush Yards"}], "top": []}}
    monkeypatch.setattr(LSS, "load", lambda sp, day, get=None, live=None: scans.get(sp))
    at = AppTest.from_file(str(HERE / "views" / "53_Long_Shots.py"), default_timeout=60)
    at.session_state["sport"] = "NCAAMB"                        # not a long-shot sport: All sports still works
    at.run()
    assert not at.exception, at.exception
    txt = " ".join(m.value for m in at.markdown)
    assert "A 8+ Assists" in txt and "every sport" in txt
    assert "All 2 value long shots" in " ".join(e.label for e in at.expander)
