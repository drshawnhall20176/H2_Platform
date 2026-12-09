"""Dec 1: the game models' margin size and total level, corrected from their own results."""
import random


def _recs(n, slope, total_bias, day="2026-11-25", seed=1):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        m = rnd.uniform(-12, 12)
        actual = slope * m + rnd.gauss(0, 6)
        tot = 145 + rnd.gauss(0, 10)
        h = (tot + actual) / 2
        out.append({"kickoff": day + "T23:00:00", "model_margin": m, "model_total": tot + total_bias,
                    "final_home": h, "final_away": tot - h})
    return out


def test_fit_finds_timid_margins_and_high_totals_and_shrinks():
    import game_calibration as GC
    f = GC.fit(_recs(600, 1.4, 5.0), "2026-12-01")
    assert 1.25 < f["scale"] < f["raw_scale"] <= 1.5 and f["n"] == 600
    assert 3.0 < f["total_shift"] <= 145 * GC.TOTAL_MAX_SHARE + 0.5 and f["raw_shift"] > f["total_shift"]
    small = GC.fit(_recs(50, 1.4, 5.0), "2026-12-01")
    assert small["scale"] == 1.0 and small["total_shift"] == 0.0          # too few games: nothing applied
    old = GC.fit(_recs(600, 1.4, 5.0, day="2026-09-01"), "2026-12-01")
    assert old["n"] == 0 and old["scale"] == 1.0                           # outside the window


def test_fit_uses_raw_numbers_not_corrected_ones():
    import game_calibration as GC
    recs = _recs(600, 1.4, 0.0)
    for r in recs:                                                         # saved after a correction: raw kept beside
        r["model_margin_raw"], r["model_margin"] = r["model_margin"], r["model_margin"] * 1.3
    assert GC.fit(recs, "2026-12-01")["raw_scale"] > 1.25


def test_apply_and_refit_round_trip():
    import game_calibration as GC
    m, t = GC.apply("NCAAMB", 10.0, 150.0, {"scale": 1.3, "center": 2.0, "total_shift": 4.0})
    assert abs(m - (2.0 + 8.0 * 1.3)) < 1e-9 and t == 146.0
    assert GC.apply("NCAAMB", 5.0, None, {}) == (5.0, None)
    saved = {}
    got = GC.refit("2026-12-01", ("NCAAMB",), load_picks=lambda lg, since=None: _recs(600, 1.4, 5.0),
                   save=lambda k, v: saved.update({k: v}) or True)
    assert got["NCAAMB"]["scale"] > 1.2 and saved["gamecal:NCAAMB"]["n"] == 600
    assert GC.load("NCAAMB", get=lambda k, d=None: saved.get(k, d))["scale"] == got["NCAAMB"]["scale"]


def test_hoops_build_applies_the_correction_and_keeps_raw(monkeypatch):
    from datetime import datetime, timezone
    import game_calibration as GC
    import intl_hoops as I
    import intl_picks as IP
    monkeypatch.setattr(I, "project", lambda r, h, a, neutral=False, loose=True: {"margin": 6.0, "total": 150.0})
    monkeypatch.setattr(GC, "load", lambda lg, get=None: {"scale": 1.5, "center": 0.0, "total_shift": 5.0})
    ev = {"id": "g1", "commence_time": "2026-12-02T00:00:00Z", "home_team": "Home U", "away_team": "Away U",
          "bookmakers": [{"key": "draftkings", "markets": [
              {"key": "spreads", "outcomes": [{"name": "Home U", "point": -7.5, "price": -110},
                                              {"name": "Away U", "point": 7.5, "price": -110}]},
              {"key": "totals", "outcomes": [{"name": "Over", "point": 148.5, "price": -110},
                                             {"name": "Under", "point": 148.5, "price": -110}]},
              {"key": "h2h", "outcomes": [{"name": "Home U", "price": -300}, {"name": "Away U", "price": 240}]}]}]}
    recs = IP.hoops_build("NCAAMB", {}, [ev], datetime(2026, 12, 1, 15, tzinfo=timezone.utc))
    assert recs, "no record built"
    r = recs[0]
    assert r["model_margin"] == 9.0 and r["model_margin_raw"] == 6.0
    assert r["model_total"] == 145.0 and r["model_total_raw"] == 150.0
    assert r["edge"] == round(9.0 - 7.5, 2)                               # the corrected margin drives the edge
    assert r["model_p_raw"] == round(I.win_prob(6.0, league="NCAAMB"), 3)  # the win chance stays on the raw margin


def test_daily_review_refits():
    assert "python game_calibration.py fit" in open(".github/workflows/daily-review.yml").read()



def test_a_total_bias_is_corrected_nearly_in_full():
    # Dec 4: NBA totals ran 2.8 high over 218 games; K=150 shrink left most of it in place (1.7)
    import game_calibration as GC
    recs = [{"kickoff": "2026-11-20T00:00:00Z", "model_margin": float(i % 9 - 4), "model_total": 233.0,
             "final_home": 115 + (i % 9 - 4), "final_away": 115} for i in range(218)]
    f = GC.fit(recs, "2026-12-04")
    assert abs(f["raw_shift"] - 3.0) < 0.1 and 2.6 <= f["total_shift"] <= 3.05


def test_totals_use_the_shorter_window():
    """Dec 9: totals fit on the last DAYS_TOT days only; margins keep the full window."""
    import game_calibration as GC
    today = "2026-12-09"
    old = [{"kickoff": "2026-11-05", "model_margin_raw": 5.0, "model_total_raw": 150.0, "final_home": 75, "final_away": 75}
           for _ in range(150)]                                  # 34 days ago: totals right on
    new = [{"kickoff": "2026-12-01", "model_margin_raw": 5.0, "model_total_raw": 154.0, "final_home": 75, "final_away": 75}
           for _ in range(150)]                                  # 8 days ago: totals 4 high
    f = GC.fit(old + new, today)
    assert f["n"] == 300 and f["n_tot"] == 150
    assert f["raw_shift"] == 4.0 and f["total_shift"] > 3.0
