import rule_scoreboard as RS


def _store(d):
    return lambda k, default=None: d.get(k, default)


def test_longshot_legs_ticket_and_defense():
    store = {"lsticket:NFL:2026-11-28": {"dec": 120.0, "result": "loss", "legs": [
        {"Hit": "✅", "Price": 400, "Market": "Sacks"},
        {"Hit": "❌", "Price": 300, "Market": "Receptions"},
        {"Hit": None, "Price": 250, "Market": "Receptions"}]}}
    out = RS.from_longshots("2026-11-29", days=3, get=_store(store))
    assert len(out["longshot_single|NFL"]) == 2
    assert out["longshot_def|NFL"] == [["2026-11-28", 1, 5.0, None]]
    assert out["longshot_ticket|NFL"] == [["2026-11-28", 0, 120.0, None]]


def test_pickem_lines_priced_at_break_even():
    store = {"pkboard:prizepicks:2026-11-27": {"graded": {"picks": [[1, 0.5], [0, 0.5427]]}}}
    out = RS.from_pickem("2026-11-29", days=3, get=_store(store))
    assert out["pickem_entry|PrizePicks"][0] == ["2026-11-27", 1, 2.0, None]
    assert len(out["pickem_entry|PrizePicks"]) == 2


def test_build_scores_extra_rules_as_paper():
    rec = RS.build({}, [], "2026-11-29", close_gap=[], stages={},
                   extra={"longshot_single|NBA": [["2026-11-28", 1, 9.0, None], ["2026-11-27", 0, 8.0, None]]})
    r = next(x for x in rec["rules"] if x["key"] == "longshot_single|NBA")
    assert r["stage"] == "Paper" and r["label"] == "🎯 Long shots as singles" and r["m"]["n"] == 2


def test_pickem_summary_keeps_entry_grade_picks():
    import pickem_slip as PKS
    g = [{"basis": "books", "chance": 0.6, "needed": 0.5427, "hit": True},
         {"basis": "books", "chance": 0.4, "needed": 0.5427, "hit": False},
         {"basis": "model", "chance": 0.7, "needed": 0.5427, "hit": True}]
    assert PKS.summarize(g)["picks"] == [[1, 0.5427]]
