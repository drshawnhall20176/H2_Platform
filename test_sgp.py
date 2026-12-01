import sgp as S


def _box(a_pts, b_ast):
    return {"guard a": {"name": "Guard A", "team": "X", "PTS": str(a_pts), "AST": "5", "REB": "3"},
            "center b": {"name": "Center B", "team": "X", "PTS": "10", "AST": str(b_ast), "REB": "9"}}


def test_shared_hits_lift_joint():
    boxes = [_box(25, 8)] * 8 + [_box(12, 2)] * 8          # they hit together and miss together
    a = {"player": "Guard A", "market": "Points", "side": "Over", "line": 19.5}
    b = {"player": "Center B", "market": "Assists", "side": "Over", "line": 4.5}
    pairs = S.shared_hits(boxes, a, b)
    assert len(pairs) == 16 and pairs[0] == (True, True)
    L = S.lift(pairs)
    assert L["lift"] > 1.3 and L["raw"] > L["lift"]
    j = S.joint(0.5, 0.5, L["lift"])
    assert 0.25 < j <= 0.5
    assert S.lift(pairs[:3])["lift"] == 1.0                 # too few shared games: independent
    assert S.joint(0.9, 0.9, 0.5) >= 0.8                    # can't fall below pA + pB - 1


def test_prices():
    assert S.american(0.25) == 300 and S.american(0.6) == -150
    assert abs(S.edge(0.30, 300) - 0.2) < 1e-9
