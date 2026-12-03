def test_game_picks_window_reads_only_those_days(tmp_path, monkeypatch):
    """Nov 30: Today's has-games check read every game a league ever had."""
    import model_store as MS
    db = str(tmp_path / "m.db")
    rows = [{"sport": "EPL", "game_id": g, "kickoff": k, "line": -0.5, "edge": 0.02, "home": "H", "away": "A"}
            for g, k in (("1", "2026-10-01T15:00:00Z"), ("2", "2026-11-30T17:00:00Z"), ("3", "2026-12-05T15:00:00Z"))]
    assert MS.save_game_picks(rows, db_path=db) == 3
    allp = MS.load_game_picks("EPL", db_path=db)
    win = MS.load_game_picks("EPL", db_path=db, since="2026-11-29", until="2026-12-02")
    assert len(allp) == 3 and len(win) == 1


def test_one_days_game_picks_come_from_a_window(monkeypatch):
    """Nov 30 (live profile): Today decoded every game pick ever saved to show one day's games."""
    import model_store as MS
    seen = []
    monkeypatch.setattr(MS, "_load_many", lambda sports, ungraded, since=None, until=None: seen.append((since, until)) or {})
    MS.game_picks_by_sport(["NBA"], day="2026-11-30")
    MS.game_picks_by_sport(["NBA"])
    assert seen == [("2026-11-29", "2026-12-02"), (None, None)]
