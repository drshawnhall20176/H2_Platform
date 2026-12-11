"""Dec 11 (owner: "option 3 for sure ... the CTO is a competition of AI vs me"): the CTO's own model-led method, apart
from the Capper Filter's market-led one."""
import cto_method as CM

NORM = lambda s: s.lower()                                                     # noqa: E731
NO_NEWS = lambda p: None                                                       # noqa: E731


def _row(player, price, sharp, side="Under", line=2.5, market="Threes Made", game="G1"):
    return {"player": player, "market": market, "side": side, "line": line, "best_price": price, "best_book": "dk",
            "sharp": sharp, "game": game, "kickoff": "2026-12-12T00:10:00Z"}


def _read(chance, side="Under", line=2.5, proj=1.9):
    return {"side": side, "chance": chance, "line": line, "projection": proj}


def test_model_led_not_market_led():
    # +140 needs 41.7%. Model 48% (+6.3) with the sharp books at 41% (only 0.7 under) -> the CTO takes it.
    # The Capper Filter would not: the sharp books don't beat the break-even.
    rows = [_row("A", 140, 0.41)]
    res = CM.screen(rows, {("a", "Threes Made"): _read(0.48)}, NORM, NO_NEWS)
    assert [c["player"] for c in res["cands"]] == ["A"] and res["cands"][0]["edge"] == round(0.48 - 100 / 240, 4)
    import capper_filter as CF
    assert CF.screen(rows, {("a", "Threes Made"): _read(0.48)}, NORM, NO_NEWS)["picks"] == []


def test_a_strong_market_disagreement_or_a_thin_model_edge_is_out():
    reads = {("a", "Threes Made"): _read(0.48), ("b", "Threes Made"): _read(0.44)}
    rows = [_row("A", 140, 0.39), _row("B", 140, 0.45, game="G2")]   # A: sharp 2.7 under; B: model edge only 2.3
    res = CM.screen(rows, reads, NORM, NO_NEWS)
    assert res["cands"] == [] and res["stats"]["model_edge"] == 1 and res["stats"]["sharp_ok"] == 0


def test_model_read_must_be_for_the_same_line_and_news_must_be_clear():
    rows = [_row("A", 140, 0.43), _row("B", 140, 0.43, game="G2")]
    reads = {("a", "Threes Made"): _read(0.50, line=1.5), ("b", "Threes Made"): _read(0.50)}
    res = CM.screen(rows, reads, NORM, lambda p: "Questionable" if p == "B" else None)
    assert res["cands"] == [] and res["stats"]["model_read"] == 1


def test_choose_one_per_game_biggest_edge_first_capped():
    leagues = {"NBA": {"cands": [{"game": "G1", "edge": 0.09, "player": "x"}, {"game": "G1", "edge": 0.08, "player": "y"},
                                 {"game": "G2", "edge": 0.05, "player": "z"}]},
               "NHL": {"cands": [{"game": f"H{i}", "edge": 0.06 - i / 1000, "player": f"h{i}"} for i in range(9)]}}
    got = CM.choose(leagues)
    assert len(got) == CM.MAX_PICKS and got[0]["player"] == "x" and "y" not in {g["player"] for g in got}
    assert got[0]["sport"] == "NBA" and len({g["game"] for g in got}) == CM.MAX_PICKS


def test_submission_shape_passes_the_cto_validator():
    from datetime import datetime, timezone
    import cto_picks as CP
    p = dict(_row("A", 140, 0.43), sport="NBA", price=140, book="dk")
    sub = CM.submission("2026-12-11", [{k: p.get(k) for k in p} | {"side": "Under"}])
    rows, errs = CP.validate(sub, now=datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc))
    assert errs == [] and rows[(CP.KIND_SINGLE, "NBA")][0]["pick"] == "A Under 2.5 Threes Made"
