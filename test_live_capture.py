import live_capture as LC
import rule_scoreboard as RS


def test_bets_for_game_keeps_game_lines_and_checked_props(monkeypatch):
    import intl_hoops as I
    import intl_picks as IP
    import live_games as LG
    import live_props as LP
    g = {"league": "NBA", "home": "Knicks", "away": "Celtics", "event_id": "1", "state": "in"}
    monkeypatch.setattr(I, "match_event", lambda evs, h, a: {"id": "ev1", "home_team": "Knicks", "away_team": "Celtics"})
    monkeypatch.setattr(I, "same_team", lambda a, b: True)
    monkeypatch.setattr(IP, "market", lambda ev, h, a: {"spread": -3})
    monkeypatch.setattr(LG, "read_game", lambda g, pre, mk: {"bets": [{"bet": "Knicks -3", "edge": 0.06}],
                                                            "read": {"share_left": 0.5}})
    monkeypatch.setattr(LP, "read_props", lambda g, rd, snaps, summ: [{"market": "Points", "player": "A"}])
    monkeypatch.setattr(LP, "live_prop_lines", lambda lg, ev, mk, key: [{"x": 1}])
    monkeypatch.setattr(LP, "check_lines", lambda rows, lines, lg, share: [{"bet": "A Over 20.5", "edge": 0.07}])
    bets = LC.bets_for_game(g, {"model_margin": 2}, [{"id": "ev1"}], [{"player": "A"}], "k", summary=lambda *a: {})
    assert [b["bet"] for b in bets] == ["Knicks -3", "A Over 20.5"]


def test_scoreboard_scores_graded_live_edges_by_type_and_league():
    rows = [
        {"day": "2026-11-27", "league": "NBA", "game_id": "1", "type": "Prop", "player": "A", "price": 120,
         "result": "win", "seen_at": "1", "ver": 3},
        {"day": "2026-11-27", "league": "NBA", "game_id": "1", "type": "Prop", "player": "A", "price": 150,
         "result": "loss", "seen_at": "2", "ver": 3},                 # the same call again: only the first counts
        {"day": "2026-11-28", "league": "NBA", "game_id": "2", "type": "Total", "side": "Over", "price": -110,
         "result": "loss", "seen_at": "3", "ver": 3},
        {"day": "2026-11-29", "league": "NBA", "game_id": "3", "type": "Spread", "side": "x", "price": -110,
         "result": "win", "seen_at": "4", "ver": 3},                  # today: not scored yet
    ]
    out = RS.from_live("2026-11-29", load=lambda since: rows)
    assert out["live_prop|NBA"] == [["2026-11-27", 1, 2.2, None]]
    assert len(out["live_total|NBA"]) == 1 and "live_spread|NBA" not in out
    rec = RS.build({}, [], "2026-11-29", close_gap=[], stages={}, extra=out)
    r = next(x for x in rec["rules"] if x["key"] == "live_prop|NBA")
    assert r["label"] == "📡 Live player props" and r["stage"] == "Paper"


def test_a_rule_with_one_pick_does_not_crash_the_gate():
    rec = RS.build({}, [], "2026-11-29", close_gap=[], stages={},
                   extra={"longshot_ticket|NCAAF": [["2026-11-28", 0, 120.0, None]]})
    assert any(r["key"] == "longshot_ticket|NCAAF" for r in rec["rules"])
