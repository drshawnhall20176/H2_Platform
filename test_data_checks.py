"""Nov 21: the morning data checks (data_checks.py)."""
import data_checks as DC


def _bet(**kw):
    b = {"id": 1, "slate_date": "2026-11-20", "sport": "NBA", "player": "A", "player_id": 7, "market": "Points",
         "side": "Under", "line": 10.5, "result": "win", "entry_odds": -110, "close_odds": -115}
    b.update(kw)
    return b


def test_a_bet_settled_against_the_final_box_score_is_flagged():
    out = DC.check_settlement([_bet()], "2026-11-21", results=lambda sp, d: {7: {"pts": 11.0}})
    assert out and out[0]["level"] == "error" and "#1" in out[0]["detail"]
    assert DC.check_settlement([_bet()], "2026-11-21", results=lambda sp, d: {7: {"pts": 9.0}}) == []


def test_mismatched_closes_and_impossible_prices():
    assert DC.check_closes([_bet(close_odds=+300)], "2026-11-21")
    assert DC.check_prices([_bet(entry_odds=50)], [], "2026-11-21")
    assert DC.check_prices([], [{"pick": "x", "price": 25000}], "2026-11-21")
    assert DC.check_prices([_bet()], [{"pick": "x", "price": -120}], "2026-11-21") == []


def test_ungraded_ledgers_are_flagged():
    def load(kind, sp, day):
        if kind == "strong":
            return {"rows": {"a": {"pick": "x", "price": -110}}, "graded_at": None}
        return {"rows": {}, "graded_at": None}
    out = DC.check_ledgers("2026-11-21", load)
    assert out and out[0]["level"] == "error"


def test_run_collects_everything_without_saving():
    rec = DC.run("2026-11-21", bets=[_bet()], results=lambda sp, d: {7: {"pts": 11.0}},
                 ledger_load=lambda k, s, d: {"rows": {}, "graded_at": None}, save=False)
    assert rec["errors"] >= 1 and any(i["check"] == "settlement" for i in rec["issues"])


def test_a_game_model_leaning_home_raises_a_warning():
    """Nov 22: the college model rated home teams 7.2 too high in close games for days unnoticed."""
    import data_checks as DC
    from datetime import datetime, timezone
    now = datetime(2026, 11, 22, 15, 0, tzinfo=timezone.utc)
    past = [{"kickoff": f"2026-11-{d:02d}T23:00:00Z", "model_margin": 8.0 + (i % 3), "home_spread": -2.0,
             "final_home": 70 + (i % 5), "final_away": 69} for i, d in enumerate([15, 16, 17, 18, 19, 20, 21] * 6)]
    upcoming = [{"kickoff": "2026-11-22T23:00:00Z", "model_margin": 6.0, "home_spread": -2.0} for _ in range(14)]
    out = DC.check_bias("2026-11-22", load=lambda lg: past + upcoming if lg == "NCAAMB" else [], now=now)
    text = " ".join(i["detail"] for i in out)
    assert "NCAAMB game model rates home teams" in text and "leans home on 14 of 14" in text
    fair = [dict(r, final_home=r["final_away"] + r["model_margin"] + (1 if i % 2 else -1)) for i, r in enumerate(past)]
    mixed = [dict(r, model_margin=6.0 if i % 2 else -6.0) for i, r in enumerate(upcoming)]
    assert DC.check_bias("2026-11-22", load=lambda lg: fair + mixed if lg == "NCAAMB" else [], now=now) == []


def test_too_extreme_margins_and_high_totals_warn():
    import data_checks as DC
    from datetime import datetime, timezone
    now = datetime(2026, 11, 22, 15, 0, tzinfo=timezone.utc)
    recs = []
    for i in range(70):
        m = (i % 14) - 7.0                                         # model margins -7..+6
        recs.append({"kickoff": f"2026-11-{15 + i % 7:02d}T23:00:00Z", "model_margin": m * 2, "model_total": 150.0,
                     "final_home": 70 + m + (1 if i % 2 else -1), "final_away": 70.0})
    text = " ".join(i["detail"] for i in DC.check_bias("2026-11-22", load=lambda lg: recs if lg == "NBA" else [], now=now))
    assert "margins are too extreme" in text and "totals run" in text and "high" in text


def test_shown_picks_running_high_warn():
    import data_checks as DC
    rows = {f"k{i}": {"sport": "NBA", "earned": 0.57, "price": None, "pickem_only": True,
                      "result": "win" if i % 5 < 2 else "loss"} for i in range(60)}
    load = lambda kind, sp, day: {"rows": rows} if (kind, day) == ("strong", "2026-11-20") else {"rows": {}}
    text = " ".join(i["detail"] for i in DC.check_shown("2026-11-22", load))
    assert "NBA pick'em picks shown said 57% and hit 40%" in text


def test_a_short_home_streak_the_longer_window_doesnt_confirm_is_a_note():
    import data_checks as DC
    from datetime import datetime, timezone

    def recs_for(older_actual):
        out = []
        for d in range(1, 29):                               # Oct 26 .. Nov 22, 4 games a day
            day = datetime(2026, 11, 23, tzinfo=timezone.utc).toordinal() - d
            ds = datetime.fromordinal(day).strftime("%Y-%m-%d")
            for k in range(4):
                act = (-0.6 if d <= 14 else older_actual) + (1.0 if k % 2 else -1.0)
                out.append({"kickoff": ds + "T23:00:00Z", "home_spread": -1.5, "model_margin": 0.2,
                            "final_home": 3 + act, "final_away": 3.0})
        return out
    now = datetime(2026, 11, 23, 15, 0, tzinfo=timezone.utc)
    streak = DC.check_bias("2026-11-23", load=lambda lg: recs_for(1.0) if lg == "NHL" else [], now=now)
    assert [i["level"] for i in streak if "close games" in i["detail"]] == ["info"]
    assert "likely a streak" in " ".join(i["detail"] for i in streak)
    real = DC.check_bias("2026-11-23", load=lambda lg: recs_for(-0.6) if lg == "NHL" else [], now=now)
    assert [i["level"] for i in real if "close games" in i["detail"]] == ["warn"]


def test_margin_warning_says_whether_the_market_shares_it():
    """Nov 25: 'margins are too timid, 1.46x' -- the market was right-sized, so the close-gap picks weren't affected."""
    import data_checks as DC
    from datetime import datetime, timezone
    now = datetime(2026, 11, 22, 15, 0, tzinfo=timezone.utc)
    recs = []
    for i in range(70):
        m = (i % 14) - 7.0
        recs.append({"kickoff": f"2026-11-{15 + i % 7:02d}T23:00:00Z", "model_margin": m, "home_spread": -2 * m,
                     "final_home": 70 + 2 * m + (1 if i % 2 else -1), "final_away": 70.0})
    text = " ".join(i["detail"] for i in DC.check_bias("2026-11-22", load=lambda lg: recs if lg == "NBA" else [], now=now))
    assert "margins are too timid" in text and "the market's spreads run 1.0" in text and "right-sized" in text


def test_nhl_lean_is_judged_on_win_chance_not_the_puck_line():
    """Nov 25: against the ±1.5 puck line every small home edge read as a road lean ('11 of 13')."""
    import data_checks as DC
    from datetime import datetime, timezone
    now = datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc)
    up = [{"kickoff": "2026-11-26T00:00:00Z", "model_margin": 0.3, "home_spread": -1.5,
           "model_p": 0.55 + (0.02 if i % 2 else -0.02), "fair_home": 0.55} for i in range(14)]
    text = " ".join(i["detail"] for i in DC.check_bias("2026-11-25", load=lambda lg: up if lg == "NHL" else [], now=now))
    assert "NHL game model leans" not in text
    road = [dict(r, model_p=0.45) for r in up]
    text = " ".join(i["detail"] for i in DC.check_bias("2026-11-25", load=lambda lg: road if lg == "NHL" else [], now=now))
    assert "NHL game model leans road on 14 of 14" in text


def test_parlay_ticket_price_past_10000_is_real_nov30():
    import betlog as BL
    import data_checks as DC
    hdr = {"id": 1, "slate_date": "2026-11-28", "market": BL.PARLAY_MARKET, "ticket": "T1", "entry_odds": 25000}
    assert BL.is_parlay_header(hdr) and DC.check_prices([hdr], [], "2026-11-30") == []
    assert DC.check_prices([dict(hdr, entry_odds=50)], [], "2026-11-30")          # still impossible
    assert DC.check_prices([{"id": 2, "slate_date": "2026-11-28", "market": "Points", "entry_odds": 25000}], [],
                           "2026-11-30")



def test_bias_check_judges_the_corrected_games_once_there_are_enough():
    # Dec 4: the 14-day window was mostly pre-correction games, so the alert kept naming a bias already fixed
    from datetime import datetime, timezone
    import data_checks as DC
    old = [{"kickoff": "2026-11-25T00:00:00Z", "model_margin": 0.0, "model_total": 240.0, "home_spread": -2.0,
            "final_home": 112 + (i % 5), "final_away": 113 - (i % 5)} for i in range(80)]
    new = [{"kickoff": "2026-12-02T00:00:00Z", "model_margin": 0.0, "model_margin_raw": 0.0, "model_total": 225.0,
            "model_total_raw": 240.0, "home_spread": -2.0, "final_home": 112 + (i % 5), "final_away": 113 - (i % 5)}
           for i in range(70)]
    now = datetime(2026, 12, 4, 15, tzinfo=timezone.utc)
    msgs = [i["msg"] if isinstance(i, dict) and "msg" in i else str(i)
            for i in DC.check_bias("2026-12-04", load=lambda lg: old + new if lg == "NBA" else [], now=now)]
    assert not any("NBA game model's totals" in m for m in msgs), msgs
    msgs = [str(i) for i in DC.check_bias("2026-12-04", load=lambda lg: old + new[:20] if lg == "NBA" else [], now=now)]
    assert any("before the Dec 1 correction" in m for m in msgs), msgs
