"""Dec 3 (owner): 📣 Discord picks -- the official record's picks, trend-checked, with their own record."""
from datetime import datetime, timezone

import discord_picks as DP

NOW = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
PICK = {"sport": "NBA", "player": "Aday Mara", "market": "Pts+Ast", "side": "Over", "line": 10.5, "price": -122,
        "chance": 0.60, "app": "prizepicks", "game": "Nets @ Thunder", "kickoff": "2026-12-04T01:10:00Z",
        "pick": "Aday Mara Pts+Ast Over 10.5 (prizepicks)"}


def _read(market, values, side="Over", line=10.5, chance=0.55):
    return {"player": "Aday Mara", "market": market, "side": side, "line": line, "values": values, "chance": chance}


def test_keep_when_his_games_back_the_official_pick():
    d = DP.decide(PICK, [_read("Pts+Ast", [12, 14, 9, 11, 13, 8, 15, 12, 7, 11])])
    assert d["action"] == "keep" and d["row"]["side"] == "Over" and d["row"]["line"] == 10.5
    assert d["row"]["from_pick"] == PICK["pick"]


def test_flip_only_when_the_trend_clearly_backs_the_other_side():
    under = [8, 9, 7, 12, 6, 9, 10, 8, 9, 11, 7, 8]                  # 9 of 12 under 10.5
    d = DP.decide(PICK, [_read("Pts+Ast", under)])
    assert d["action"] == "flip" and d["row"]["side"] == "Under" and d["row"]["price"] is None
    split = [8, 12, 9, 13, 7, 11, 10, 14, 9, 12]                     # 5-5: keep (the record stands)
    assert DP.decide(PICK, [_read("Pts+Ast", split)])["action"] == "keep"


# last 10: 4 over / 6 under 10.5 (the Over is fought); the 10 before: all over -> 6 of 20 under (no flip)
MIXED = [9, 12, 8, 13, 9, 11, 10, 9, 8, 13] + [14, 15, 12, 13, 16, 12, 14, 13, 15, 12]


def test_swap_to_his_best_other_prop_the_model_and_his_games_back():
    reads = [_read("Pts+Ast", MIXED),
             _read("Rebounds", [9, 8, 10, 7, 9, 8, 11, 9, 10, 8], side="Over", line=6.5, chance=0.66),
             _read("Blocks", [3, 2, 4, 3, 2, 3, 1, 2, 3, 4], side="Over", line=1.5, chance=0.58)]   # under 60%: no
    d = DP.decide(PICK, reads)
    assert d["action"] == "swap" and d["row"]["market"] == "Rebounds" and d["row"]["line"] == 6.5
    assert d["row"]["app"] is None                                     # a book prop, graded from the box score
    flip_ok = [9, 12, 8, 13, 9, 11, 10, 9, 8, 7]                       # 7 of 10 under, all games too: flip
    assert DP.decide(PICK, [_read("Pts+Ast", flip_ok)] + reads[1:])["action"] == "flip"


def test_skip_when_nothing_holds_up_and_one_pick_per_player():
    assert DP.decide(PICK, [_read("Pts+Ast", MIXED)])["action"] == "skip"
    second = dict(PICK, market="Points", line=6.5, chance=0.65, pick="Aday Mara Points Over 6.5")
    out = DP.build([PICK, second, dict(PICK, player="Done Guy", result="win")], lambda sp: [])
    assert len(out) == 1 and out[0]["official"]["market"] == "Points"        # his strongest official pick decides


def test_capture_before_the_game_once_per_player(monkeypatch):
    import pick_ledger as PL
    data = {}
    monkeypatch.setattr(PL, "_get", lambda key, g=None: data.get(key, {}))
    monkeypatch.setattr(PL, "_save", lambda key, v, s=None: data.__setitem__(key, v))
    d = DP.decide(PICK, [])
    assert d["action"] == "keep"                                       # no recent games: the record stands
    assert DP.capture("2026-12-03", [d], now=NOW) == 1
    flip = dict(d, row=dict(d["row"], side="Under", action="flip"))
    assert DP.capture("2026-12-03", [flip], now=NOW) == 0              # the first 📣 pick for him stands
    late = dict(d, row=dict(d["row"], player="Late Guy", kickoff="2026-12-03T19:00:00Z"))
    assert DP.capture("2026-12-03", [late], now=NOW) == 0              # never after the start
    rows = DP.rows_between("2026-12-03", "2026-12-03")
    assert len(rows) == 1 and rows[0]["action"] == "keep" and rows[0]["lane"] == "discord"


def test_summary_by_how_it_was_chosen():
    s = DP.summarize([{"result": "win", "action": "keep"}, {"result": "loss", "action": "flip"},
                      {"result": "win", "action": "flip"}, {"action": "swap"}])
    assert (s["w"], s["l"], s["open"]) == (2, 1, 1) and s["by"]["flip"]["hit"] == 0.5


def test_discord_ledger_is_graded_nightly():
    import inspect
    import pick_ledger as PL
    assert "discord" in inspect.signature(PL.grade_day).parameters["kinds"].default


def test_page_renders_winners_and_losers(monkeypatch):
    from streamlit.testing.v1 import AppTest
    rows = [{"result": "win", "action": "keep", "player": "A Guy", "pick": "A Guy Points Over 10.5", "sport": "NBA",
             "game": "X @ Y", "market": "Points", "_day": "2026-12-02", "kickoff": "2026-12-03T00:10:00Z"},
            {"result": "loss", "action": "flip", "player": "B Guy", "pick": "B Guy Rebounds Under 6.5", "sport": "NBA",
             "game": "X @ Y", "market": "Rebounds", "_day": "2026-12-02", "kickoff": "2026-12-03T00:10:00Z"}]
    monkeypatch.setattr(DP, "rows_between", lambda a, b, get=None: rows)
    at = AppTest.from_file("views/86_Discord_Picks.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(m.label == "Record (total, since 12/3)" and m.value == "1–1" for m in at.metric)
    past = next(d.value for d in at.dataframe if "Pick" in d.value.columns)
    assert set(past["Result"]) == {"✅ Win", "❌ Loss"} and list(past.columns)[0] == "Result"


def test_a_whole_number_line_leaves_ties_out():
    # Dec 3, Zetterlund: Shots on Goal Under 2 -- three games of exactly 2 were counted as Overs, flipping the pick
    zet = [2, 3, 1, 1, 4, 0, 4, 2, 3, 2]
    assert DP.rate(zet, 2.0, "Over") == 4 / 7 and DP.rate(zet, 2.0, "Under") == 3 / 7
    pick = dict(PICK, player="Fabian Zetterlund", market="Shots on Goal", side="Under", line=2.0)
    reads = [{"player": "Fabian Zetterlund", "market": "Shots on Goal", "side": "Under", "line": 1.5, "values": zet}]
    assert DP.decide(pick, reads)["action"] == "skip"                  # 4 of 7 isn't the 60% a flip needs
    seth = [1, 1, 1, 3, 0, 1, 2, 4, 2, 0]
    assert DP.rate(seth, 2.0, "Under") == 6 / 8                        # Seth Jones: a keep either way
    assert DP.rate([1.0, 3.0, 2.0], 2.5, "Over") is None                # half lines unchanged; too few games -> None


def test_coin_flips_and_few_games_are_labelled():
    watson = [22, 14, 15, 21, 22, 18]                                  # PRA Under 19.5: 3 of 6
    pick = dict(PICK, player="Peyton Watson", market="Pts+Reb+Ast", side="Under", line=19.5)
    d = DP.decide(pick, [{"player": "Peyton Watson", "market": "Pts+Reb+Ast", "values": watson}])
    assert d["action"] == "keep" and d["row"]["flag"].startswith("🪙") and "suggested pass" in d["row"]["flag"]
    assert "3 of 6" in d["row"]["flag"]
    morant = dict(PICK, player="Ja Morant", market="Reb+Ast", line=8.5)
    d = DP.decide(morant, [{"player": "Ja Morant", "market": "Reb+Ast", "values": [7, 13]}])
    assert d["action"] == "keep" and d["row"]["flag"].startswith("🩹 Only 2 recent games")
    d = DP.decide(PICK, [_read("Pts+Ast", [12, 14, 9, 11, 13, 8, 15, 12, 7, 11])])
    assert d["row"]["flag"] is None and d["row"]["games"] == 10 and d["row"]["trend"] == 0.7


def test_record_by_trend_label():
    s = DP.summarize([{"result": "win", "action": "keep", "flag": None},
                      {"result": "loss", "action": "keep", "flag": "🪙 Coin flip on his recent games (3 of 6)"},
                      {"result": "win", "action": "keep", "flag": "🩹 Only 2 recent games"},
                      {"result": "loss", "action": "keep", "flag": "🪙 Coin flip"}])
    assert s["label"]["coin"]["l"] == 2 and s["label"]["coin"]["hit"] == 0.0
    assert s["label"]["few"]["w"] == 1 and s["label"]["backed"]["n"] == 1


def test_a_sidebar_sport_filters_the_page(monkeypatch):
    from streamlit.testing.v1 import AppTest
    rows = [{"result": "win", "action": "keep", "player": "A Guy", "pick": "A Guy Points Over 10.5", "sport": "NBA",
             "game": "X @ Y", "market": "Points", "_day": "2026-12-02", "kickoff": "2026-12-03T00:10:00Z"},
            {"result": "loss", "action": "keep", "player": "B Guy", "pick": "B Guy SOG Under 2", "sport": "NHL",
             "game": "X @ Y", "market": "Shots on Goal", "_day": "2026-12-02", "kickoff": "2026-12-03T00:10:00Z"}]
    monkeypatch.setattr(DP, "rows_between", lambda a, b, get=None: rows)
    at = AppTest.from_file("views/86_Discord_Picks.py", default_timeout=60)
    at.run()
    assert any(m.label == "Record (total, since 12/3)" and m.value == "1–1" for m in at.metric)       # a new visit: All sports
    at.session_state["cc_all"] = False
    at.session_state["sport"] = "NHL"
    at.run()
    assert any(m.label == "Record (total, since 12/3)" and m.value == "0–1" for m in at.metric)



def test_the_prior_day_sits_beside_the_total(monkeypatch):
    # Dec 4 (owner): "the record ... total and ... one next to it that shows the record from the prior day"
    from datetime import datetime, timedelta
    import pytz
    from streamlit.testing.v1 import AppTest
    y = (datetime.now(pytz.timezone("US/Eastern")) - timedelta(days=1)).strftime("%Y-%m-%d")
    base = {"action": "keep", "pick": "X Points Over 10.5", "sport": "NBA", "game": "X @ Y", "market": "Points",
            "kickoff": "2026-12-03T00:10:00Z"}
    rows = [dict(base, result="win", player="A", _day=y), dict(base, result="loss", player="B", _day=y),
            dict(base, result="win", player="C", _day="2026-12-02")]
    monkeypatch.setattr(DP, "rows_between", lambda a, b, get=None: rows)
    at = AppTest.from_file("views/86_Discord_Picks.py", default_timeout=60)
    at.session_state["cc_all"] = True
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    m = {x.label.split(" (")[0]: x.value for x in at.metric}
    assert m["Record"] == "2–1" and m["Yesterday"] == "1–1"


def test_a_big_gap_is_never_kept_or_swapped_to():
    # Dec 5 (owner: "no need to continue carrying failing edges through Christmas")
    big = dict(PICK, chance=0.70, price=-122)                          # 70% vs ~55% implied: 15 points
    d = DP.decide(big, [_read("Pts+Ast", [12, 14, 9, 11, 13, 8, 15, 12, 7, 11])])
    assert d["action"] == "skip" and d["why"].startswith("🚩")
    ok = dict(PICK, chance=0.62, price=-122)                           # 7 points: kept as before
    assert DP.decide(ok, [_read("Pts+Ast", [12, 14, 9, 11, 13, 8, 15, 12, 7, 11])])["action"] == "keep"
    reads = [_read("Pts+Ast", MIXED), _read("Rebounds", [9, 8, 10, 7, 9, 8, 11, 9, 10, 8], line=6.5, chance=0.80)]
    reads[1]["price"] = -110                                           # the only swap is a 28-point gap: no swap
    assert DP.decide(PICK, reads)["action"] == "skip"
