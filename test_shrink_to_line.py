"""Dec 8 (owner): basketball projections are pulled toward the posted line by the share that predicted results best."""
import props_engine as PE


def test_shrink_pulls_toward_the_line():
    p, k = PE.shrink_to_line("NBA", "PRA", 54.5, 45.5)
    assert k == PE.SHRINK_FLOOR and abs(p - (45.5 + 0.2 * 9.0)) < 1e-9     # fitted ~0 -> the floor keeps the lean
    p, k = PE.shrink_to_line("NBA", "Blocks", 2.0, 1.5)
    assert k == 0.85 and abs(p - 1.925) < 1e-9
    assert PE.shrink_to_line("NBA", "PRA", 30.0, None) == (30.0, 1.0)      # no line: untouched
    assert PE.shrink_to_line("NHL", "Points", 0.9, 0.5) == (0.9, 1.0)      # not fitted: untouched
    p, _ = PE.shrink_to_line("NBA", "Points", 18.0, 22.5)
    assert p < 22.5                                                        # the side is kept


def test_player_rows_show_the_pulled_projection_and_keep_the_raw_one():
    import player_props as PPR

    def g(game, d, pts, reb):
        return dict(game=game, order=d, team="PHI", opp="X", pid=5, name="A B", pos="SG",
                    stats=dict(min=34, pts=pts, reb=reb, ast=3))
    cur = [g(x, d, 30, 6) for x, d in (("a", "2026-10-20"), ("b", "2026-10-22"), ("c", "2026-10-24"))]
    rot = [{"pid": 5, "name": "A B", "slot": "G", "avg_min": 34, "status": None}]
    row = PPR.player_rows(rot, "D", "Points", {}, None, cur, [], lines={5: 20.5}, mode="season",
                          context={"team": "PHI", "sport": "NBA"})[0]
    raw, line = row["projection_raw"], 20.5
    assert abs(row["projection"] - (line + PE.SHRINK_FLOOR * (raw - line))) < 1e-6


def test_nfl_yardage_pulls_to_the_line_and_tds_keep_the_model_dec9():
    p, k = PE.shrink_to_line("NFL", "Receiving Yards", 80.0, 60.5)
    assert k == PE.SHRINK_FLOOR and abs(p - (60.5 + 0.2 * 19.5)) < 1e-9
    assert PE.shrink_to_line("NFL", "Anytime TD", 0.6, 0.5) == (0.6, 1.0)
    assert PE.shrink_to_line("NCAAF", "Rush Yards", 90.0, 70.5) == (90.0, 1.0)   # not fitted: untouched
