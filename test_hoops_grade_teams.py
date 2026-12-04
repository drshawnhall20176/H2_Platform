"""Dec 4 (owner: "the 7pm hockey game is not listed"): a game is never graded with another game's score."""
from datetime import datetime, timezone

import intl_picks as IP
import model_store as MS

NOW = datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)
TONIGHT = {"game_id": "g1", "home": "New York Islanders", "away": "San Jose Sharks", "kickoff": "2026-12-05T00:10:00+00:00"}
LAST_NIGHT = {"game_id": "g0", "home": "New York Rangers", "away": "San Jose Sharks", "kickoff": "2026-12-04T00:10:00+00:00"}
RESULT = {"date": "2026-12-03", "home_team": "New York Rangers", "away_team": "San Jose Sharks", "home_points": 4,
          "away_points": 2}


def _run(monkeypatch, picks, results, now=NOW):
    graded = {}
    monkeypatch.setattr(MS, "load_game_picks", lambda lg, ungraded=False, db_path=None, **k: picks)
    monkeypatch.setattr(MS, "grade_game_pick",
                        lambda lg, gid, hp, ap, res, db_path=None: graded.__setitem__(gid, (hp, ap)) or True)
    IP.hoops_grade("NHL", results, now=now)
    return graded


def test_the_other_new_york_team_is_not_the_same_game(monkeypatch):
    later = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)          # even once tonight's game is over
    assert _run(monkeypatch, [TONIGHT], [RESULT], now=later) == {}


def test_a_game_not_played_yet_is_never_graded(monkeypatch):
    mine = dict(RESULT, home_team="New York Islanders", date="2026-12-04")
    assert _run(monkeypatch, [TONIGHT], [mine]) == {}


def test_the_right_game_still_grades(monkeypatch):
    assert _run(monkeypatch, [LAST_NIGHT], [RESULT]) == {"g0": (4, 2)}
    st_louis = {"game_id": "g2", "home": "St Louis Blues", "away": "Chicago Blackhawks",
                "kickoff": "2026-12-04T01:10:00+00:00"}
    res = {"date": "2026-12-03", "home_team": "St. Louis Blues", "away_team": "Chicago Blackhawks",
           "home_points": 3, "away_points": 1}
    assert _run(monkeypatch, [st_louis], [res]) == {"g2": (3, 1)}
