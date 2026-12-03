"""Nov 30 (pro-desk decision 3): Today's pick'em edges follow the Pick'em board's strongest-entry rules."""
from datetime import datetime, timedelta, timezone

import customer_today as CT


def _leg(player, game, chance, **kw):
    return dict({"player": player, "game": game, "chance": chance, "basis": "books", "side": "More",
                 "app_line": 10.5, "market": "Points", "sport": "NBA"}, **kw)


def test_rules():
    now = datetime(2026, 11, 30, 19, 0, tzinfo=timezone.utc)
    later = (now + timedelta(hours=2)).isoformat()
    started = (now - timedelta(minutes=5)).isoformat()
    legs = [_leg("A", "g1", 0.62, kickoff=later), _leg("B", "g1", 0.60, kickoff=later),       # same game: one
            _leg("C", "g2", 0.61, basis="model only", kickoff=later),                           # not book-checked
            _leg("D", "g3", 0.63, far=True, kickoff=later), _leg("E", "g4", 0.64, blocked="out", kickoff=later),
            _leg("F", "g5", 0.52, kickoff=later),                                               # under the floor
            _leg("G", "g6", 0.58, needed=0.60, kickoff=later),                                  # under its own price
            _leg("H", "g7", 0.66, kickoff=started),                                             # started
            _leg("I", "g8", 0.57, kickoff=later),                                               # Dec 2: under 60%
            _leg("J", "g9", 0.61, kickoff=later)]
    parse = lambda v: datetime.fromisoformat(v)                                                 # noqa: E731
    got = [x["player"] for x in CT.pickem_edges(legs, 0.55, now=now, parse_time=parse)]
    assert got == ["A", "J"]


def test_cap_and_empty():
    legs = [_leg(str(i), f"g{i}", 0.6) for i in range(9)]
    assert len(CT.pickem_edges(legs, 0.55)) == CT.PICKEM_EDGES
    assert CT.pickem_edges(None, 0.55) == []


def test_proven_gate():
    assert not CT.pickem_proven({"cleared_n": 2560, "cleared_hits": 1309}, 0.55)     # 51% < 55%
    assert CT.pickem_proven({"cleared_n": 200, "cleared_hits": 115}, 0.55)
    assert not CT.pickem_proven({"cleared_n": 50, "cleared_hits": 40}, 0.55)          # too few
    assert not CT.pickem_proven(None, 0.55)
