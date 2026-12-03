"""Nov 30: the card warm-up runs in the background at most once per WARM_EVERY and never raises."""
import card_warm as CW


def test_kick_once_per_window(monkeypatch):
    ran = []
    monkeypatch.setattr(CW, "warm", lambda: ran.append(1) or 1)
    CW._STATE.update(at=0.0, running=False)
    assert CW.kick(now=1000.0)
    for _ in range(200):
        if not CW._STATE["running"]:
            break
        import time
        time.sleep(0.01)
    assert ran == [1]
    assert not CW.kick(now=1000.0 + CW.WARM_EVERY - 1)
    assert CW.kick(now=1000.0 + CW.WARM_EVERY + 1)


def test_warm_survives_failures(monkeypatch):
    import today_visual as TV
    monkeypatch.setattr(CW, "_sports", lambda: ["NBA"])
    monkeypatch.setattr(TV, "all_props", lambda sp: (_ for _ in ()).throw(RuntimeError("x")))
    assert CW.warm() >= 1


def test_section_does_nothing_without_profile():
    import live_profile as LP
    with LP.section("player card"):
        x = 1
    assert x == 1


def test_warm_matchups_once_per_team_pair(monkeypatch):
    import player_card as PC
    import player_context as PCX
    import soft_spots as SS
    import today_visual as TV
    rows = [{"p": 1, "t": 10, "o": 20}, {"p": 2, "t": 10, "o": 20}, {"p": 3, "t": 20, "o": 10}]
    monkeypatch.setattr(TV, "all_props", lambda sp: rows)
    monkeypatch.setattr(PC, "from_row", lambda r: {"PlayerId": r["p"], "_team_id": r["t"], "_opp_id": r["o"]})
    loads, leagues = [], []
    monkeypatch.setattr(PCX, "load", lambda sp, d, p, t, o, season=False: loads.append((p, t, o)))
    monkeypatch.setattr(SS, "cached_league", lambda sp, d: leagues.append(sp))
    CW._warm_matchups("NBA")
    assert loads == [(1, 10, 20), (3, 20, 10)] and leagues == ["NBA"]


def test_box_scores_read_side_by_side_keep_totals(monkeypatch):
    import nba_engine as NE
    monkeypatch.setattr(NE, "get_team_recent_game_ids",
                        lambda t, d, n, days_back=45: [{"gameId": "a", "opp_id": 2}, {"gameId": "b", "opp_id": 3}])
    monkeypatch.setattr(NE, "get_game_team_totals",
                        lambda g: {2: {"pts": 100.0}, 1: {"pts": 90.0}} if g == "a" else {3: {"pts": 120.0}})
    out = NE.get_team_recent_allowed_stats(1, "2026-11-30", n=2)
    assert out["pts"] == 110.0


def test_warm_pages_reads_line_history_ledger_and_grades(monkeypatch):
    import analyst_ledger as AL
    import game_line_recap as GLR
    import line_history as LH
    import sports
    calls = []
    monkeypatch.setattr(CW, "_sports", lambda: ["NBA"])
    monkeypatch.setattr(LH, "sport_index", lambda sp, since=None: calls.append(("idx", sp, since)) or {})
    monkeypatch.setattr(AL, "fetch_calls", lambda: calls.append(("calls",)) or [])
    monkeypatch.setattr(GLR, "grade_day", lambda lg, d: calls.append(("grade", lg, d)) or {})
    monkeypatch.setattr(sports, "in_season", lambda k, day=None: k == "NBA")
    CW._warm_pages(first=False)
    assert sum(1 for c in calls if c[0] == "idx") == 2
    assert ("calls",) in calls
    assert sum(1 for c in calls if c[:2] == ("grade", "NBA")) == 7


def test_line_history_index_is_shared(monkeypatch):
    import line_history as LH
    calls = []
    monkeypatch.setattr(LH, "USING_POSTGRES", True)
    monkeypatch.setattr(LH, "_pg_index", lambda sp, since=None: calls.append(sp) or [{"player": "A", "market": "Points"}])
    LH._INDEX_MEMO.clear()
    a = LH.sport_index("NBA", since="2026-11-30")
    b = LH.sport_index("NBA", since="2026-11-30")
    assert a == b and len(calls) == 1
    a.clear()
    assert LH.sport_index("NBA", since="2026-11-30")
    LH._INDEX_MEMO.clear()
