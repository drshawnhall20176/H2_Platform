"""Dec 11 (owner): the Live Calculator -- the Live Games math on typed-in numbers, for leagues with no feed."""
import live_calc as LC

FIBA = list(LC.FORMATS)[0]


def _read():
    # Besiktas @ BC Dubai, Dec 11: Q2 6:22, Dubai 34-22, pre-game Dubai -7.6, total 171.6
    return LC.read(FIBA, -7.6, 171.6, 22, 34, 2, LC.clock_minutes("6:22"))


def test_clock_reading():
    assert round(LC.clock_minutes("6:22"), 3) == 6.367 and LC.clock_minutes("45") == 0.75
    assert LC.clock_minutes("") is None and LC.clock_minutes("x:1") is None


def test_the_read_starts_from_the_pre_game_line_not_the_pace():
    rd = _read()
    h = LC.headline(rd, "Dubai", "Besiktas")
    assert h["leader"] == "Dubai" and 0.9 < h["win_home"] < 0.95
    assert h["fair_spread"] == -17.0 and h["fair_total"] == 169.0     # pace alone would say ~164
    assert round(h["home_final"]) == 93 and round(h["away_final"]) == 76


def test_bets_mark_worth_a_look_at_the_live_pages_bar():
    rows = LC.bets(_read(), "Dubai", "Besiktas", home_spread=-13.5, home_spread_price=-120, away_spread_price=-110,
                   total=170.5, over_price=-111, under_price=-120, home_ml=-1300, away_ml=700)
    assert rows[0]["bet"] == "Dubai -13.5" and rows[0]["signal"].startswith("🟢")
    assert [r["signal"].startswith("🟢") for r in rows].count(True) == 1
    assert {r["bet"] for r in rows} >= {"Under 170.5", "Over 170.5", "Besiktas +13.5", "Dubai to win"}
    assert LC.bets(_read(), "Dubai", "Besiktas", total=170.5, over_price=-50) == []      # a broken price is dropped


def test_a_typo_sized_gap_is_flagged():
    h = LC.headline(_read(), "Dubai", "Besiktas")
    assert LC.gap_warning(h, -13.5, 170.5) is None
    assert "Check what you typed" in LC.gap_warning(h, 4.5, 170.5)


def test_bet_fields_log_as_intl_tracked_live_calc():
    b = LC.bets(_read(), "Dubai", "Besiktas", home_spread=-13.5, home_spread_price=-120)[0]
    f = LC.bet_fields(b, "Dubai", "Besiktas", "2026-12-11", 1.5, True, "draftkings", FIBA, "Besiktas 22–Dubai 34")
    assert f["sport"] == "INTL" and f["market"] == "Spread" and f["side"] == "Dubai" and f["line"] == -13.5
    assert f["entry_odds"] == -120 and f["notes"].startswith("live-calc:FIBA") and f["game"] == "Besiktas @ Dubai"
    import betlog as B
    assert set(f) <= set(B._FIELDS)


def test_the_page_is_owner_office_only():
    import office as OF
    assert OF.is_office_page("90")
    assert '"Live Calculator"}' in open("streamlit_app.py").read()          # in owner_only_titles


def test_the_page_runs(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import live_calc as LC
    store = {}
    monkeypatch.setattr(LC, "load_slots", lambda day, get=None: dict((store.get(LC.SLOTS_KEY) or {}).get("slots") or {}))
    at = AppTest.from_file("views/90_Live_Calculator.py", default_timeout=60)
    at.secrets["AUDIENCE"] = "owner"
    at.run()
    assert not at.exception and len(at.tabs) == LC.SLOTS
    for k, v in (("lc1_away", "Besiktas"), ("lc1_home", "Dubai"), ("lc1_clock", "6:22")):
        at.text_input(key=k).input(v)
    for k, v in (("lc1_pre_spread", -7.6), ("lc1_pre_total", 171.6), ("lc1_away_score", 22), ("lc1_home_score", 34),
                 ("lc1_period", 2), ("lc1_ls", -13.5), ("lc1_hsp", -120), ("lc1_asp", -110)):
        at.number_input(key=k).set_value(v)
    at.run()
    assert not at.exception
    assert any("PROJECTED FINAL" in m.value for m in at.markdown)
    assert at.tabs[1].label == "2 · Besiktas @ Dubai" and at.tabs[0].label == "Game 1"


def test_a_games_pre_game_half_is_saved_for_the_day_and_cleared():
    store = {}
    get = lambda k, d=None: store.get(k, d)                                    # noqa: E731
    save = lambda k, v: store.__setitem__(k, v)                                # noqa: E731
    pre = {"fmt": FIBA, "away": "Besiktas", "home": "Dubai", "pre_spread": -7.6, "pre_total": 171.6,
           "away_score": 22}                                                   # the live half isn't saved
    LC.save_slot("2026-12-11", 2, pre, get, save)
    LC.save_slot("2026-12-11", 0, {"away": "A", "home": "B"}, get, save)
    got = LC.load_slots("2026-12-11", get)
    assert got["2"] == {k: pre[k] for k in LC.PRE_FIELDS} and set(got) == {"0", "2"}
    assert LC.load_slots("2026-12-12", get) == {}                              # a new day starts empty
    LC.save_slot("2026-12-11", 2, None, get, save)
    assert set(LC.load_slots("2026-12-11", get)) == {"0"}
    LC.save_slot("2026-12-11", 0, {"fmt": FIBA}, get, save)                    # only a format left: nothing to keep
    assert LC.load_slots("2026-12-11", get) == {}
    assert LC.tab_label(0, None, "B") == "Game 1" and LC.tab_label(3, "A", "B") == "4 · A @ B"
