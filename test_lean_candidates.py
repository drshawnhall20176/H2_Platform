"""Dec 6 (owner): the road / underdog spread-lean candidates are scored forward from today."""
import rule_scoreboard as RS


def _rec(mm, hs, fh, fa, day="2026-12-06"):
    return {"model_margin": mm, "home_spread": hs, "final_home": fh, "final_away": fa, "kickoff": day + "T23:00:00Z"}


def test_slices():
    # home favored by 7 (hs -7); model has home by 3 -> model takes the road dog (+7)
    res, keys = RS.lean_slices(_rec(3, -7, 80, 76), "NCAAMB")
    assert res == "win" and "lean_dog" in keys
    # model likes the home favorite more than the market -> neither slice
    res, keys = RS.lean_slices(_rec(12, -7, 80, 70), "NCAAMB")
    assert keys == []


def test_from_lean_splits_window():
    recs = [_rec(3, -7, 80, 76, "2026-12-06"), _rec(3, -7, 80, 76, "2026-12-05")]
    out = RS.from_lean_splits("2026-12-06", "2026-12-06", load=lambda lg: recs if lg == "NCAAMB" else [])
    assert len(out["lean_dog|NCAAMB"]) == 1 and out["lean_dog|NBA"] == []
    assert out["lean_dog|NCAAMB"][0][1] == 1


def test_labels_and_paper_only():
    assert "lean_road_mid" in RS.LABELS and "lean_dog" in RS.LABELS
    assert "lean_road_mid" not in RS.MANAGED and "lean_dog" not in RS.MANAGED


def test_et_day_window():
    # 7 PM ET on Dec 5 is 00:00Z Dec 6 -- it belongs to Dec 5's slate, not the forward test
    recs = [_rec(3, -7, 80, 76, "2026-12-06")]
    recs[0]["kickoff"] = "2026-12-06T00:00:00+00:00"
    out = RS.from_lean_splits("2026-12-06", "2026-12-06", load=lambda lg: recs if lg == "NCAAMB" else [])
    assert out["lean_dog|NCAAMB"] == []
