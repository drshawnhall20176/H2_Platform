"""Dec 2 (owner): Weak defenses for the NHL (hockey_soft_spots.py + soft_spots' hockey family)."""
import hockey_soft_spots as HSS
import soft_spots as SS


def _skater(team, pos, pts=0, g=0, sog=0, toi=15.0, name=None):
    return {"team_id": team, "pos": pos, "role": "skater", "toi": toi, "g": g, "a": pts - g, "pts": pts, "sog": sog,
            "name": name}


def test_positions_fold_into_forwards_and_defensemen():
    assert [HSS.slot_of(p) for p in ("C", "LW", "RW", "D", "G", "")] == ["F", "F", "F", "D", None, None]


def test_each_team_keeps_only_its_last_ten_games():
    fin = [{"gid": str(i), "date": f"2026-11-{10 + i:02d}", "home": 1, "away": 2 + i % 2} for i in range(14)]
    by = HSS.recent_games(fin)
    assert len(by[1]) == 10 and by[1][0] == "13" and "0" not in by[1]


def test_allowed_per_game_to_each_position():
    games = {"g1": {"players": {1: _skater(2, "C", pts=3, g=1, sog=5), 2: _skater(2, "D", pts=1, sog=2),
                                3: _skater(1, "C", pts=9)}},
             "g2": {"players": {4: _skater(2, "RW", pts=1, sog=3), 5: _skater(1, "D", pts=9)}}}
    summ = HSS.summarize(games, {1: ["g1", "g2"]})
    f = summ["1"]["F"]
    assert f["games"] == 2 and f["stats"]["pts"] == 2.0 and f["stats"]["sog"] == 4.0
    assert summ["1"]["D"]["stats"]["pts"] == 0.5


def test_depth_is_current_roster_by_ice_time():
    games = {g: {"players": {10: _skater(1, "C", toi=20), 11: _skater(1, "LW", toi=12), 12: _skater(1, "D", toi=24),
                             13: _skater(1, "C", toi=22)}} for g in ("a", "b")}
    d = HSS.depth(games, ["a", "b"], 1, roster={10: "Top Center", 11: "Winger", 12: "Big D"})   # 13 was traded
    assert [p["name"] for p in d["F"]] == ["Top Center", "Winger"] and d["D"][0]["name"] == "Big D"


def test_nhl_soft_spots_rank_like_every_other_sport():
    summary = {str(t): {"F": {"games": 10, "stats": {"pts": 2.0 + (1.5 if t == 1 else 0) + t * 0.01, "g": 1, "a": 1,
                                                     "sog": 20}},
                        "D": {"games": 10, "stats": {"pts": 1.0, "g": 0.2, "a": 0.8, "sog": 8}}} for t in range(1, 33)}
    depth = {"2": {"F": [{"name": "Sniper", "avg_min": 19.0}], "D": []}}
    rows = SS.spots_any("NHL", summary, [("1", "2", "B @ A", "7:00 PM")],
                        SS.depth_fn("NHL", {"depth": depth}), {"1": "Leaky D", "2": "Shooters"}, stats=("pts",))
    assert len(rows) == 1 and rows[0]["slot"] == "F" and rows[0]["players"][0]["name"] == "Sniper"
    assert "points to forwards" in SS.headline_any(rows[0])


def test_the_page_reads_the_saved_table_and_says_when_it_is_not_built(monkeypatch):
    monkeypatch.setattr(HSS, "saved", lambda day, get=None: None)
    assert SS.cached_league("NHL", "2026-12-02").get("pending")
    monkeypatch.setattr(HSS, "saved", lambda day, get=None: {"games": [{"home_id": "1"}], "summary": {"1": {}}})
    assert SS.cached_league("NHL", "2026-12-02")["summary"]


def test_weak_defenses_page_shows_hockey(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import todays_best as TB
    summary = {str(t): {"F": {"games": 10, "stats": {"pts": 2.0 + (1.5 if t == 1 else 0) + t * 0.01, "g": 1, "a": 1,
                                                     "sog": 20}},
                        "D": {"games": 10, "stats": {"pts": 1.0, "g": 0.2, "a": 0.8, "sog": 8}}} for t in range(1, 33)}
    rec = {"games": [{"home_id": "1", "away_id": "2", "home": "Leaky D", "away": "Shooters", "label": "7:00 PM"}],
           "summary": summary, "names": {"1": "Leaky D", "2": "Shooters"},
           "depth": {"2": {"F": [{"name": "Sniper", "avg_min": 19.0}], "D": []}}}
    monkeypatch.setattr(HSS, "saved", lambda day, get=None: rec)
    monkeypatch.setattr(TB, "load_reads", lambda sp, d: [{"kind": "Prop", "player": "Sniper", "market": "Shots on Goal",
                                                          "side": "Over", "line": 2.5, "chance": 0.56,
                                                          "pick": "Sniper Shots on Goal Over 2.5"}])
    monkeypatch.setattr(TB, "load_all_props", lambda sp, d: [])
    at = AppTest.from_file("views/62_Soft_Spots.py", default_timeout=60)
    at.session_state["ss_sport"] = "NHL"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    md = " ".join(m.value for m in at.markdown)
    assert "points to forwards" in md and "Sniper" in md
    assert "no points line tonight — his Shots on Goal read" in md          # a points soft spot, a shots pick
