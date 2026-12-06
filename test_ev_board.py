import ev_board as EV


def _offer(over, under, ex=None, point=20.5):
    o = {"market": "player_points", "player": "A", "point": point, "over": over, "under": under,
         "home_team": "Knicks", "away_team": "Celtics", "commence_time": "2026-11-29T23:00:00Z", "event_id": "e"}
    if ex:
        o["pickem"] = {"novig": {"over": {"price": ex[0]}, "under": {"price": ex[1]}}}
    return o


def test_a_soft_price_against_the_others_is_found():
    off = _offer({"draftkings": -110, "fanduel": -115, "betmgm": -110, "caesars": 130},
                 {"draftkings": -110, "fanduel": -105, "betmgm": -110, "caesars": -160})
    rows = EV.find([off], "NBA", {"player_points": "Points"})
    r = rows[0]                                                # best edge first (FanDuel's Under also clears 2%)
    assert r["book"] == "caesars" and r["side"] == "Over" and r["market"] == "Points" and r["n_books"] == 3
    assert 0.08 < r["ev"] < 0.2 and r["game"] == "Celtics @ Knicks"


def test_leave_one_out_and_min_books():
    off = _offer({"draftkings": -110, "fanduel": 130}, {"draftkings": -110, "fanduel": -160})
    assert EV.find([off], "NBA") == []                         # only one other book behind the fair price


def test_exchange_counts_double_and_can_be_the_price():
    tw = EV.two_way(_offer({"draftkings": -110}, {"draftkings": -110}, ex=(-150, 130)))
    assert set(tw) == {"draftkings", "novig"}
    p, n = EV.fair_over(tw)
    assert n == 2 and p > 0.55                                 # pulled toward the exchange's ~58%


def test_record_and_keys():
    rows = [{"result": "win", "price": 120, "v": 2}, {"result": "loss", "price": -110, "v": 2}, {"result": None}]
    rec = EV.record(rows)
    assert rec["n"] == 2 and rec["w"] == 1 and abs(rec["units"] - 0.2) < 1e-9
    saved = {}
    r = {"sport": "NBA", "player": "A", "market_key": "player_points", "side": "Over", "line": 20.5, "stale": False}
    assert EV.record_new("2026-11-29", [r, dict(r, stale=True, line=21.5)], "t", save=lambda it: saved.update(it) or len(it)) == 1
    assert list(saved) == ["2026-11-29|NBA|A|player_points|Over|20.5"]


def test_grade_days_marks_wins_and_losses(monkeypatch):
    import json
    import pickem_slip as PKS
    store = {"2026-11-28|NBA|A|player_points|Over|20.5": json.dumps(
        {"day": "2026-11-28", "sport": "NBA", "player": "A", "market": "Points", "market_key": "player_points",
         "side": "Over", "line": 20.5, "game": "Celtics @ Knicks", "price": 120, "result": None})}
    monkeypatch.setattr(PKS, "grade_lines", lambda lines, d, fetch=None: [dict(lines[0], hit=True, actual=25)])
    out = {}
    n = EV.grade_days(["2026-11-28"], get=lambda s: store, save=lambda it: out.update(it))
    assert n == 1 and json.loads(next(iter(out.values())))["result"] == "win"


def test_broken_exchange_quotes_are_left_out():
    import ev_board as EV
    off = {"market": "player_points", "player": "Yves Missi", "point": 7.5,
           "over": {"draftkings": -103, "bovada": -105}, "under": {"draftkings": -124, "bovada": -125},
           "pickem": {"prophetx": {"over": {"price": 106}, "under": {"price": -25000}},
                      "novig": {"over": {"price": 113}, "under": {"price": -3233}}}}
    tw = EV.two_way(off)
    assert set(tw) == {"draftkings", "bovada"}                  # 148% and 147% pairs dropped
    assert EV.find([off], "NBA", min_books=1) == [] or all(r["book"] in tw for r in EV.find([off], "NBA", min_books=1))
    assert not EV.valid_pair(100, -335) and EV.valid_pair(-110, -110) and EV.valid_pair(-102, -104)


def test_only_v2_rows_count_in_the_record():
    import ev_board as EV
    rec = EV.record([{"result": "win", "price": 120}, {"result": "win", "price": 120, "v": 2}])
    assert rec["n"] == 1


def test_excluded_exchange_still_shapes_the_fair_price():
    import ev_board as EV
    off = {"market": "player_rebounds", "player": "D", "point": 7.5,
           "over": {"draftkings": -115, "fanduel": -112, "betmgm": 105}, "under": {"draftkings": -105, "fanduel": -108,
                                                                                 "betmgm": -135},
           "pickem": {"novig": {"over": {"price": 127}, "under": {"price": -144}}}}
    rows = EV.find([off], "NBA", exclude=EV.EXCHANGES, min_ev=0.0)
    assert rows and all(r["book"] != "novig" for r in rows)


def test_offshore_and_model_disagree_nov30():
    import ev_board as EV
    assert "bovada" in EV.OFFSHORE and "draftkings" not in EV.OFFSHORE
    assert EV.model_disagrees(0.47, 0.50) and not EV.model_disagrees(0.49, 0.50)
    assert not EV.model_disagrees(None, 0.5) and not EV.model_disagrees(0.3, None)
    off = {"player": "X", "market": "player_points", "point": 20.5, "home_team": "H", "away_team": "A",
           "over": {"bovada": 130, "draftkings": -110, "fanduel": -110, "betmgm": -110, "caesars": -110},
           "under": {"bovada": -160, "draftkings": -110, "fanduel": -110, "betmgm": -110, "caesars": -110}}
    assert any(r["book"] == "bovada" for r in EV.find([off], "NBA"))
    assert not any(r["book"] == "bovada" for r in EV.find([off], "NBA", exclude=EV.EXCHANGES + EV.OFFSHORE))


def test_sharp_vs_retail_arbs_middles_dec1():
    import ev_board as EV
    off = {"player": "A", "market": "player_points", "point": 20.5, "home_team": "H", "away_team": "V", "event_id": "e",
           "over": {"fanduel": -140, "draftkings": -110, "betmgm": -110, "caesars": -110},
           "under": {"fanduel": 115, "draftkings": -110, "betmgm": -110, "caesars": -110}}
    sv = EV.sharp_vs_retail([off], "NBA")
    assert len(sv) == 1 and sv[0]["side"] == "Over" and sv[0]["gap"] > 0.05 and sv[0]["sharp_books"] == ["fanduel"]
    arb = {"player": "B", "market": "player_points", "point": 10.5, "over": {"draftkings": 110, "betmgm": -120},
           "under": {"draftkings": -130, "betmgm": 105}}
    a = EV.arbs([arb])
    assert len(a) == 1 and a[0]["over_book"] == "draftkings" and a[0]["under_book"] == "betmgm" and a[0]["margin"] > 0
    flat = dict(off, over={"draftkings": -110, "betmgm": -110}, under={"draftkings": -110, "betmgm": -110})
    assert EV.arbs([flat]) == []
    lo = {"player": "C", "market": "player_points", "point": 19.5, "event_id": "e",
          "over": {"draftkings": -105}, "under": {"draftkings": -115}}
    hi = {"player": "C", "market": "player_points", "point": 21.5, "event_id": "e",
          "over": {"betmgm": -120}, "under": {"betmgm": -105}}
    m = EV.middles([lo, hi])
    assert len(m) == 1 and m[0]["window"] == 2.0 and m[0]["over_book"] == "draftkings" and m[0]["under_book"] == "betmgm"
    assert m[0]["miss_cost"] < 0.06 and m[0]["hit_both"] > 0.9


# Dec 6 (owner): total + yesterday W-L on Best prices
def test_record_pair_total_and_yesterday():
    import ev_board as EV
    rows = [
        {"day": "2026-12-04", "result": "win", "price": 120, "v": EV.VER, "book": "draftkings"},
        {"day": "2026-12-05", "result": "loss", "price": -110, "v": EV.VER, "book": "fanduel"},
        {"day": "2026-12-05", "result": "win", "price": 100, "v": EV.VER, "book": "draftkings"},
        {"day": "2026-12-05", "result": "win", "price": 150, "v": EV.VER, "book": "bovada"},   # offshore
        {"day": "2026-12-05", "result": None, "price": 100, "v": EV.VER, "book": "draftkings"},  # not graded yet
        {"day": "2026-12-05", "result": "win", "price": 100, "v": 1, "book": "draftkings"},      # old version
    ]
    rp = EV.record_pair(rows, "2026-12-05")
    assert (rp["total"]["w"], rp["total"]["l"]) == (2, 1)
    assert (rp["yday"]["w"], rp["yday"]["l"]) == (1, 1)
    assert abs(rp["total"]["units"] - (1.2 - 1 + 1)) < 1e-9
    assert abs(rp["yday"]["be"] - (110 / 210 + 0.5)) < 1e-6
    off = EV.record_pair(rows, "2026-12-05", offshore=True)
    assert off["total"]["w"] == 3
