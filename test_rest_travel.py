from datetime import date

import rest_travel as RT

RES = [{"date": "2026-11-29", "home_team": "A", "away_team": "B"},
       {"date": "2026-11-27", "home_team": "C", "away_team": "A"},
       {"date": "2026-11-26", "home_team": "D", "away_team": "A"},
       {"date": "2026-11-25", "home_team": "E", "away_team": "A"},
       {"date": "2026-11-20", "home_team": "A", "away_team": "E"}]


def test_context():
    c = RT.context(RES, "A", date(2026, 11, 30), home_tonight=False)
    assert c["rest"] == 0 and c["b2b"] and c["three_in_four"] and c["road_trip"] == 0   # last game was at home
    c2 = RT.context(RES[1:], "A", date(2026, 11, 28), home_tonight=False)
    assert c2["rest"] == 0 and c2["road_trip"] == 3
    c3 = RT.context(RES, "B", date(2026, 12, 3), home_tonight=True)
    assert c3["rest"] == 3 and not c3["b2b"]
    assert RT.context([], "Z", date(2026, 12, 3), True)["rest"] is None


def test_chips():
    assert RT.chips({"rest": 0, "b2b": True, "three_in_four": True, "road_trip": 3}, "NHL", False) == [
        "⏱️ 2nd night of a back-to-back", "✈️ game 4 of a road trip"]
    got = RT.chips({"rest": 0, "b2b": True, "three_in_four": True, "road_trip": 0}, "NBA", False)
    assert got[-1].startswith("📉 away teams on a back-to-back finished -8.2")
    assert len(RT.chips({"rest": 0, "b2b": True, "three_in_four": True, "road_trip": 0}, "NBA", True)) == 1
    assert RT.chips({"rest": 3, "b2b": False, "three_in_four": False, "road_trip": 0}, "NBA") == ["🛌 3 days of rest"]
