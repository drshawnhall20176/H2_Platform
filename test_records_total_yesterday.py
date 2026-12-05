"""Dec 5 (owner): pick pages show the total record and yesterday's beside it."""


def test_record_pair_shows_total_and_yesterday():
    from streamlit.testing.v1 import AppTest

    def page():
        import components as C
        C.record_pair({"w": 10, "l": 8, "units": 1.5}, {"w": 2, "l": 1, "units": 0.8}, "2026-12-04")
        C.record_pair({"w": 3, "l": 4}, {}, "2026-12-04", total_label="Record (30 days)")
    at = AppTest.from_function(page)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    vals = [(m.label, m.value) for m in at.metric]
    assert ("Record (total)", "10–8") in vals and ("Yesterday (Fri Dec 4)", "2–1") in vals
    assert ("Record (30 days)", "3–4") in vals and ("Yesterday (Fri Dec 4)", "—") in vals


def test_tracked_groups_add_up(monkeypatch):
    import components as C
    import picks_performance as PP
    rows = {"money": [{"day": "2026-12-04", "result": "win", "units": 0.9, "dec": 1.9},
                      {"day": "2026-12-03", "result": "loss", "units": -1.0, "dec": 1.9}],
            "games": [{"day": "2026-12-04", "result": "loss", "units": -1.0, "dec": 1.9}], "cand": []}
    monkeypatch.setattr(PP, "ledger_picks", lambda kind, sp, a, b, get=None: rows.get(kind, []))
    C.tracked_groups_record.clear()
    g = {x["label"]: x for x in C.tracked_groups_record("2026-12-04")}
    money = next(v for k, v in g.items() if "props" in k)
    assert (money["total"]["w"], money["total"]["l"], money["yday"]["w"], money["yday"]["l"]) == (1, 1, 1, 0)


def test_the_pick_pages_carry_it():
    for f, needle in (("views/64_Test_List.py", "C.tracked_groups_pair("), ("views/79_Owners_Card.py", "C.tracked_groups_pair("),
                      ("views/68_Pocket_Plays.py", "C.record_pair("), ("views/80_Long_Shot_Finder.py", "C.record_pair("), ("views/53_Long_Shots.py", "C.record_pair(")):
        assert needle in open(f).read(), f


def test_long_shots_record_grades_each_day_once(monkeypatch):
    import long_shots_scan as LSS
    store, graded_days = {}, []
    monkeypatch.setattr(LSS, "load", lambda sp, d, live=None: {"top": [{"Player": "A", "Price": 400, "Honest chance": .2},
                                                                     {"Player": "B", "Price": 300, "Honest chance": .25}]}
                        if sp == "NBA" else None)

    def grade(rows, sp, d):
        graded_days.append(d)
        return [dict(rows[0], Hit="✅"), dict(rows[1], Hit="❌")]
    get, save = store.get, store.__setitem__
    r = LSS.record("2026-12-05", ("NBA", "NHL"), days=2, get=get, save=save, grade=grade)
    core = lambda d: {k: d[k] for k in ("w", "l", "units")}                       # noqa: E731
    assert core(r["yday"]) == {"w": 1, "l": 1, "units": 2.0} and core(r["total"]) == {"w": 2, "l": 2, "units": 4.0}
    assert round(r["yday"]["be"], 3) == round(0.25 + 0.2, 3)                      # +300 and +400 break-evens
    LSS.record("2026-12-05", ("NBA", "NHL"), days=2, get=get, save=save, grade=grade)
    assert sorted(graded_days) == ["2026-12-03", "2026-12-04"]                 # saved: never graded twice


def test_hit_rate_beside_what_the_prices_need():
    from streamlit.testing.v1 import AppTest

    def page():
        import components as C
        C.hit_vs_need([{"result": "win", "price": -124}] * 51 + [{"result": "loss", "price": -124}] * 45)
    at = AppTest.from_function(page)
    at.run()
    m = {x.label: x.value for x in at.metric}
    assert m["Hit rate"] == "53.1%" and m["Needs to win"] == "55.4%"
    assert any("can still lose money" in c.value for c in at.caption)


def test_same_game_legs_are_called_out():
    import pickem_slip as PKS
    slip = [{"player": "Barlow", "game": "76ers @ Hawks"}, {"player": "Wiggins", "game": "76ers @ Hawks"},
            {"player": "Kyrie", "game": "Spurs @ Mavericks"}]
    assert [len(g) for g in PKS.same_game(slip)] == [2]
    note = PKS.same_game_note(slip)
    assert "Barlow + Wiggins (76ers @ Hawks)" in note and "win or lose together" in note
    assert PKS.same_game_note(slip[1:]) is None


def test_lineup_badge():
    import injury_check as IC
    st = {"A": "questionable", "B": "out"}
    f = lambda sp, n: st.get(n)                                                   # noqa: E731
    assert IC.lineup_badge("NBA", "A", f).startswith("⏰") and IC.lineup_badge("NBA", "B", f).startswith("🚑")
    assert IC.lineup_badge("NBA", "C", f) == "" and IC.lineup_badge(None, "A", f) == ""
