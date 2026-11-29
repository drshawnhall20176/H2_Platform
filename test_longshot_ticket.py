"""longshot_ticket: the day's long-shot ticket from the scan (Nov 28)."""
import longshot_ticket as LT


def R(player, bet, market, price, h, b, game, time="8:10 PM", tested=True, flags=None, proj=5.0, main=5.0, ev=None):
    d = LT.dec(price)
    return {"Player": player, "Bet": bet, "Market": market, "Price": price, "Honest chance": h, "Book says": b,
            "EV per $1": (h * d - 1) if ev is None else ev, "Projection": proj, "Main line": main, "Flags": flags or [],
            "game": game, "time": time, "tested": tested, "pick": f"{player} {bet}"}


ROWS = [
    R("Desmond Bane", "6+ Assists", "Assists", 465, 0.26, 0.18, "Orlando Magic @ Washington Wizards", "5:10 PM"),
    R("Desmond Bane", "7+ Assists", "Assists", 920, 0.13, 0.10, "Orlando Magic @ Washington Wizards", "5:10 PM"),
    R("Desmond Bane", "6+ Threes Made", "Threes Made", 493, 0.36, 0.17, "Orlando Magic @ Washington Wizards", "5:10 PM",
      tested=False),
    R("Naz Reid", "5+ Assists", "Assists", 515, 0.26, 0.16, "Brooklyn Nets @ Charlotte Hornets", "6:10 PM"),
    R("Josh Giddey", "13+ Assists", "Assists", 574, 0.26, 0.15, "Indiana Pacers @ Chicago Bulls",
      flags=["questionable tonight — check news"]),
    R("Aaron Nesmith", "4+ Assists", "Assists", 476, 0.24, 0.17, "Indiana Pacers @ Chicago Bulls"),
    R("Marcus Smart", "4+ Assists", "Assists", 424, 0.30, 0.19, "Philadelphia 76ers @ Houston Rockets", "8:40 PM"),
    R("Marcus Smart", "5+ Assists", "Assists", 980, 0.20, 0.09, "Philadelphia 76ers @ Houston Rockets", "8:40 PM"),
    R("Kenrich Williams", "4+ Assists", "Assists", 473, 0.19, 0.17, "Oklahoma City Thunder @ Milwaukee Bucks"),
]


def test_tonights_scan_builds_the_hand_built_ticket():
    t = LT.build(ROWS)
    assert [l["Player"] for l in t["legs"]] == ["Desmond Bane", "Naz Reid", "Aaron Nesmith", "Marcus Smart"]
    assert all(l["tested"] for l in t["legs"])                  # Bane's threes (untested) and Giddey (questionable) out
    assert abs(t["model_p"] - 0.26 * 0.26 * 0.24 * 0.30) < 1e-9
    assert t["american"] > 100_000 and t["model_p"] > t["book_p"]
    assert len({l["game"] for l in t["legs"]}) == 4             # one per game; OKC-MIL's best is a 2-point gap


def test_the_bigger_payout_swap_is_the_rung_that_adds_the_most_value():
    t = LT.build(ROWS)
    b = t["bigger"]
    assert b["to"]["Player"] == "Marcus Smart" and b["to"]["Bet"] == "5+ Assists" and b["american"] > t["american"]


def test_too_few_games_means_no_ticket():
    assert LT.build(ROWS[:2]) is None
    three = LT.build([r for r in ROWS if r["Player"] != "Marcus Smart"])
    assert three is not None and len(three["legs"]) == 3


def test_the_model_and_book_must_agree_on_his_normal_night():
    rows = [dict(r) for r in ROWS]
    rows[3] = dict(rows[3], Projection=8.0, Main=None, **{"Main line": 4.5})   # model 8 vs book 4.5: a role bet
    assert "Naz Reid" not in [l["Player"] for l in LT.build(rows)["legs"]]


def test_the_first_ticket_of_the_day_is_kept():
    store = {}
    get, put = store.get, store.__setitem__
    t = LT.build(ROWS)
    assert LT.save_first("NBA", "2026-11-28", t, "10:00", get=get, put=lambda k, v: put(k, v) or True)
    later = LT.build([r for r in ROWS if r["Player"] != "Desmond Bane"])
    assert not LT.save_first("NBA", "2026-11-28", later, "16:00", get=get, put=lambda k, v: put(k, v) or True)
    assert store["lsticket:NBA:2026-11-28"]["legs"][0]["Player"] == "Desmond Bane"


def test_grading_and_the_record():
    store = {}
    t = LT.build(ROWS)
    LT.save_first("NBA", "2026-11-27", t, "10:00", get=store.get, put=lambda k, v: store.__setitem__(k, v) or True)
    hit_all = lambda legs: [dict(l, Hit="✅") for l in legs]
    g = LT.grade("NBA", "2026-11-27", get=store.get, put=store.__setitem__, grader=hit_all)
    assert g["result"] == "win"
    one_miss = lambda legs: [dict(l, Hit="✅" if i else "❌") for i, l in enumerate(legs)]
    store2 = {}
    LT.save_first("NBA", "2026-11-26", t, "10:00", get=store2.get, put=lambda k, v: store2.__setitem__(k, v) or True)
    assert LT.grade("NBA", "2026-11-26", get=store2.get, put=store2.__setitem__, grader=one_miss)["result"] == "loss"
    open_ = lambda legs: [dict(l, Hit=None) for l in legs]
    store3 = {}
    LT.save_first("NBA", "2026-11-25", t, "10:00", get=store3.get, put=lambda k, v: store3.__setitem__(k, v) or True)
    assert LT.grade("NBA", "2026-11-25", get=store3.get, put=store3.__setitem__, grader=open_)["result"] is None
    rec = LT.record([g, store2["lsticket:NBA:2026-11-26"], store3["lsticket:NBA:2026-11-25"]])
    assert rec["n"] == 2 and rec["won"] == 1 and rec["open"] == 1
    assert abs(rec["units"] - (t["dec"] - 1 - 1)) < 1e-9 and rec["legs"] == 8 and rec["legs_hit"] == 7
    wins = sum(LT.dec(l["Price"]) - 1 for l in t["legs"]) * 2 - (LT.dec(t["legs"][0]["Price"]) - 1)
    assert abs(rec["singles_units"] - (wins - 1)) < 1e-9


def test_the_discord_post_names_the_absences_and_both_odds():
    t = LT.build(ROWS)
    txt = LT.discord_post(t, "NBA", {"Orlando Magic @ Washington Wizards": ["Anthony Black (ORL)"]})
    assert "Anthony Black (ORL) out tonight" in txt and "Model: about 1 in" in txt and "the price: about 1 in" in txt
    assert "Desmond Bane 6+ Assists (+465)" in txt


def test_absences_list_who_is_out_in_each_legs_game():
    ents = [{"name": "Anthony Black", "team": "Orlando Magic", "abbr": "ORL", "status": "out"},
            {"name": "Someone", "team": "Washington Wizards", "abbr": "WSH", "status": "questionable"}]
    out = LT.absences("NBA", LT.build(ROWS)["legs"], entries=ents)
    assert out["Orlando Magic @ Washington Wizards"] == ["Anthony Black (ORL)"]


def test_the_scan_job_saves_a_ticket_only_from_games_not_started(monkeypatch):
    import long_shots_scan as LSS
    import model_store as MS
    import sports
    store = {}
    monkeypatch.setenv("ODDS_API_KEY", "k")
    monkeypatch.setattr(LSS, "SPORTS", ("NBA",))
    monkeypatch.setattr(sports, "in_season", lambda sp: True)
    monkeypatch.setattr(MS, "get_setting", lambda k, default=None: store.get(k, default))
    monkeypatch.setattr(MS, "save_setting", lambda k, v: store.__setitem__(k, v) or True)
    monkeypatch.setattr(LSS, "recheck", lambda saved, sport, status=None: saved)
    # this morning's scan saved every game; this rescan sees only the 8:10 / 8:40 games (the early ones started)
    store[LSS.KEY.format(sport="NBA", date="2026-11-28")] = {"at": "2026-11-28T00:00:00+00:00", "rows": ROWS}
    late = [r for r in ROWS if r["time"] in ("8:10 PM", "8:40 PM")]
    monkeypatch.setattr(LSS, "scan", lambda sp, day, api: {"at": "2026-11-28T23:00:00+00:00", "rows": list(late),
                                                            "top": [], "games": 3})
    import lab_long_shots as LLS
    monkeypatch.setattr(LLS, "run_scorers", lambda day, force=False: {})
    LSS.run("2026-11-28", force=True)
    assert "lsticket:NBA:2026-11-28" not in store            # two games left: under three legs, no ticket
    store.clear()
    monkeypatch.setattr(LSS, "scan", lambda sp, day, api: {"at": "2026-11-28T15:00:00+00:00", "rows": list(ROWS),
                                                            "top": [], "games": 5})
    LSS.run("2026-11-28", force=True)
    assert [l["Player"] for l in store["lsticket:NBA:2026-11-28"]["legs"]][0] == "Desmond Bane"


def test_the_saved_scan_keeps_every_tested_rung_past_the_cap():
    """Nov 29: on a 10-game NFL Sunday the 200-row cap left 34 rush-yard rungs (the tested market) of many more."""
    import long_shots_scan as LSS
    found = [{"Honest chance": 0.5 - i / 1000, "tested": i % 5 == 0, "Market": "Rec" if i < 300 else "Sacks"}
             for i in range(400)]
    rows = LSS.cap_rows(found, n=200)
    assert sum(r["tested"] for r in rows) == sum(r["tested"] for r in found)
    assert sum(1 for r in rows if not r["tested"] and r["Market"] == "Rec") == LSS.PER_MARKET
    assert sum(1 for r in rows if r["Market"] == "Sacks" and not r["tested"]) == LSS.PER_MARKET   # not crowded out


def test_nfl_long_shots_read_the_defense_but_never_ticket_it():
    """Nov 29 (owner: "what about defensive?"): sacks and tackles ladders are scanned, labelled new, kept off the ticket."""
    import long_shots as LS
    import long_shots_scan as LSS
    alt = LS.SPORTS["NFL"]["alt"]
    assert alt["player_sacks_alternate"] == "player_sacks"
    assert alt["player_tackles_assists_alternate"] == "player_tackles_assists"
    assert "Sacks" not in LSS.TESTED["NFL"]
    assert LSS.note({"sport": "NFL", "Market": "Sacks"}).startswith("🆕")
    assert LSS.note({"sport": "NFL", "Market": "Pass Yards"}).startswith("Other market")
    assert LSS.note({"sport": "NFL", "Market": "Rush Yards", "tested": True}).startswith("✅")
