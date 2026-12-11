"""Dec 10: the Capper Filter funnel (capper_filter.screen) -- price first, model agrees, news, one per game, cap."""
import capper_filter as CF

norm = lambda s: s.lower()


def _row(player, game, sharp, price, side="Under", line=1.5, market="Shots on Goal"):
    return {"player": player, "market": market, "side": side, "line": line, "sharp": sharp, "best_price": price,
            "best_book": "betmgm", "game": game, "kickoff": "2026-12-11T00:10:00Z"}


def _read(side="Under", chance=0.55, line=1.5, proj=1.2):
    return {"side": side, "chance": chance, "line": line, "projection": proj, "team": "X", "use_tag": "No edge"}


def test_break_even():
    assert abs(CF.break_even(-110) - 0.5238) < 1e-3 and abs(CF.break_even(+150) - 0.4) < 1e-9


def test_price_edge_must_clear_two_points():
    rows = [_row("A", "g1", 0.535, -110), _row("B", "g2", 0.56, -110)]        # needs 52.4%: A +1.1, B +3.6
    reads = {("a", "Shots on Goal"): _read(), ("b", "Shots on Goal"): _read(chance=0.56)}
    out = CF.screen(rows, reads, norm, lambda p: None)
    assert [p["player"] for p in out["picks"]] == ["B"] and out["stats"]["price_edge"] == 1


def test_model_must_agree_side_and_clear_break_even():
    rows = [_row("A", "g1", 0.60, -110), _row("B", "g2", 0.60, -110), _row("C", "g3", 0.60, -110),
            _row("D", "g4", 0.60, -110)]
    reads = {("a", "Shots on Goal"): _read(side="Over", chance=0.60),      # model leans Over: out
             ("b", "Shots on Goal"): _read(chance=0.49),                   # 49% < 52.4%: out
             ("c", "Shots on Goal"): _read(chance=0.51),                   # Dec 11: under the break-even is out too
             ("d", "Shots on Goal"): _read(chance=0.53)}                   # clears 52.4%: in
    out = CF.screen(rows, reads, norm, lambda p: None)
    assert [p["player"] for p in out["picks"]] == ["D"]


def test_tonights_fox_case_is_out():
    """Dec 11: Fox Under 5.5 Assists at +100 -- sharp 52.4%, model 48.5% on the Under. The model leans Over: no play."""
    rows = [_row("Fox", "g1", 0.524, 100, line=5.5, market="Assists")]
    reads = {("fox", "Assists"): _read(chance=0.485, line=5.5, proj=5.86)}
    assert CF.screen(rows, reads, norm, lambda p: None)["picks"] == []


def test_other_line_uses_projection_side():
    rows = [_row("A", "g1", 0.60, -110, line=2.5), _row("B", "g2", 0.60, -110, line=2.5)]
    reads = {("a", "Shots on Goal"): _read(line=1.5, proj=2.0), ("b", "Shots on Goal"): _read(line=1.5, proj=2.9)}
    out = CF.screen(rows, reads, norm, lambda p: None)
    assert [p["player"] for p in out["picks"]] == ["A"] and out["picks"][0]["model"] is None


def test_news_one_per_game_and_cap():
    rows = [_row(f"P{i}", f"g{i // 2}", 0.60 + i / 1000, -110) for i in range(16)]
    reads = {(f"p{i}", "Shots on Goal"): _read() for i in range(16)}
    out = CF.screen(rows, reads, norm, lambda p: "Questionable" if p == "P15" else None)
    games = [p["game"] for p in out["picks"]]
    assert len(out["picks"]) == CF.PER_LEAGUE and len(set(games)) == len(games)
    assert "P15" not in [p["player"] for p in out["picks"] + out["passes"]]
    assert out["picks"][0]["edge"] >= out["picks"][-1]["edge"]


def test_college_has_no_report_note():
    out = CF.screen([_row("A", "g1", 0.6, -110)], {("a", "Shots on Goal"): _read()}, norm,
                    lambda p: "Out", has_report=False)
    assert out["picks"][0]["news"].startswith("no injury report")


def test_record_kind_is_graded():
    import pick_ledger as PL
    import inspect
    assert "capper" in inspect.signature(PL.grade_day).parameters["kinds"].default


def test_a_scheduled_run_that_starts_over_an_hour_late_skips_itself():
    """Dec 11: GitHub started the Dec 10 6:15 PM run at 7:02 AM the next morning. A run that late skips itself."""
    from datetime import datetime, timezone
    import capper_filter as CF
    on_time = datetime(2026, 12, 11, 23, 22, tzinfo=timezone.utc)            # 6:22 PM ET, 7 min after 23:15
    assert round(CF.minutes_late("15 23 * * *", on_time)) == 7
    stray = datetime(2026, 12, 11, 12, 2, tzinfo=timezone.utc)               # 7:02 AM ET, the next morning
    assert CF.minutes_late("15 23 * * *", stray) > CF.LATE_MIN
    weekend = datetime(2026, 12, 12, 16, 5, tzinfo=timezone.utc)             # Saturday 11:05 AM ET
    assert round(CF.minutes_late("50 15 * * 6,0", weekend)) == 15
    assert CF.minutes_late("not a cron") is None


def test_the_weekend_morning_run_is_scheduled():
    src = open(".github/workflows/capper-filter.yml").read()
    assert '"50 15 * * 6,0"' in src and "steps.filter.outputs.ran == 'true'" in src
