"""Oct 30: the Postgame Review -- kickoff snapshots, ESPN box-score grading, miss causes, suggestions, approvals."""
import json
from pathlib import Path

import model_store as MS
import model_tuning as MT
import postgame as PG
import props_engine as PE

SUMMARY = json.loads((Path(__file__).parent / "test_fixtures" / "espn_nfl_summary_401873023.json").read_text())
BOARD = {"events": [{"id": "401873023", "competitions": [{"competitors": [
    {"team": {"abbreviation": "GB", "displayName": "Green Bay Packers", "id": "9"}},
    {"team": {"abbreviation": "CAR", "displayName": "Carolina Panthers", "id": "29"}}]}]}]}


def fetch(url, params=None):
    return BOARD if url.endswith("scoreboard") else SUMMARY


def snap(player, team, market, proj, line, side, opp=None, flags=(), use=None, chance=0.55, gap=None, slot="WR1"):
    return {"sport": "NFL", "slate_date": "2026-10-29", "game": "CAR @ GB", "team": team,
            "opp": "GB" if team == "CAR" else "CAR", "player": player, "market": market, "slot": slot,
            "projection": proj, "proj_opp": opp, "line": line, "side": side, "chance": chance, "use_tag": use,
            "flags": json.dumps(list(flags)), "gap": gap}


def test_box_score_reads_every_stat_the_markets_need():
    box = PG.football_box(SUMMARY)
    love = box["teams"]["GB"]["jordan love"]
    assert (love["pass_cmp"], love["pass_att"], love["pass_yds"], love["pass_td"], love["sacked"]) == (30, 41, 288, 3, 0)
    young = box["teams"]["CAR"]["bryce young"]
    assert young["sacked"] == 6 and young["pass_yds"] == 209
    jacobs = box["teams"]["GB"]["josh jacobs"]
    assert (jacobs["rush_att"], jacobs["rush_yds"], jacobs["rec"], jacobs["tgt"], jacobs["rec_td"]) == (21, 39, 6, 6, 1)
    assert box["teams"]["CAR"]["ryan fitzgerald"]["kick_pts"] == 7 and box["teams"]["CAR"]["ryan fitzgerald"]["fg_made"] == 2
    assert box["teams"]["GB"]["evan williams"]["tkl"] == 10 and box["teams"]["GB"]["lukas van ness"]["sacks"] == 1
    assert box["score"] == {"GB": 27, "CAR": 19} and box["final"]


def test_grading_hits_misses_voids_and_causes():
    snaps = [snap("Jordan Love", "GB", "Pass Attempts", 38.2, 35.5, "Over", opp=38.2),
             snap("MarShawn Lloyd", "GB", "Rush Attempts", 7.8, 5.5, "Over", opp=7.8,
                  flags=["↓ Josh Jacobs back: volume from games with him active"], slot="RB2"),
             snap("Chuba Hubbard", "CAR", "Receptions", 2.4, 2.5, "Under", opp=3.0, slot="RB1"),
             snap("Tetairoa McMillan", "CAR", "Receiving Yards", 86.9, 74.5, "Over", opp=9.3),
             snap("Josh Jacobs", "GB", "Rush Yards", 45.8, 58.5, "Over", opp=12.0, slot="RB1"),
             snap("Nobody Here", "GB", "Receptions", 3.0, 2.5, "Over", opp=4.0),
             snap("Ryan Fitzgerald", "CAR", "Kicking Points", 5.2, 6.5, "Under", slot="K")]
    res = PG.fetch_results("NFL", "2026-10-29", [(s["team"], s["opp"]) for s in snaps], fetch=fetch)
    g = {r["player"] + r["market"]: r for r in PG.grade(snaps, res)}
    assert g["Jordan LovePass Attempts"]["result"] == "hit" and g["Jordan LovePass Attempts"]["actual"] == 41
    assert g["MarShawn LloydRush Attempts"]["cause"] == PG.CAUSE_ROLE                     # 3 carries vs 7.8, flagged
    assert g["Chuba HubbardReceptions"]["cause"] == PG.CAUSE_VOLUME                       # 8 targets vs 3
    assert g["Tetairoa McMillanReceiving Yards"]["cause"] == PG.CAUSE_PLAYER              # 11 targets came, 58 yards
    assert g["Josh JacobsRush Yards"]["cause"] == PG.CAUSE_PLAYER                         # MORE carries, still missed
    assert g["Nobody HereReceptions"]["result"] == "void"
    assert g["Ryan FitzgeraldKicking Points"]["result"] == "miss" and g["Ryan FitzgeraldKicking Points"]["margin"] == -8
    assert PG.model_record(PG.grade(snaps[:1], res)) == (1, 1)


def test_unfinished_game_stays_pending():
    live = json.loads(json.dumps(SUMMARY))
    live["header"]["competitions"][0]["status"]["type"]["completed"] = False
    res = PG.fetch_results("NFL", "2026-10-29", [("GB", "CAR")],
                           fetch=lambda u, p=None: BOARD if u.endswith("scoreboard") else live)
    assert PG.grade([snap("Jordan Love", "GB", "Pass Attempts", 38, 35.5, "Over")], res)[0]["result"] == "pending"


def test_use_record_and_suggestions():
    rows = []
    for i in range(20):                       # pass attempts running 20% over the projections
        rows.append({"sport": "NFL", "market": "Pass Attempts", "slot": "QB", "projection": 30.0, "actual": 36.0,
                     "result": "hit", "model_hit": True, "use_tag": PE.USE_PARLAY, "chance": 0.62, "gap": None,
                     "cause": None, "line": 29.5})
    sug = PG.suggestions(rows)
    t = [s for s in sug if s["kind"] == "tuning"]
    assert t and t[0]["market"] == "Pass Attempts" and t[0]["factor"] == 1.1 and t[0]["slot"] == ""
    assert PG.suggestions(rows[:10]) == []                                              # too few to act on
    assert PG.use_record(rows)[0]["Hit rate"] == 1.0
    bad = [dict(r, result="miss", model_hit=False, actual=30.0) for r in rows]
    assert any("Tighten" in s["text"] for s in PG.suggestions(bad))


def test_snapshot_store_upserts_and_tuning_round_trip(tmp_path, monkeypatch):
    db = str(tmp_path / "m.db")
    row = {"player": "Jordan Love", "pid": "00-1", "projection": 38.2, "line": 35.5, "side": "Over", "p_final": 0.6,
           "over_price": -110, "under_price": -110, "opp": 38.2, "slot": "QB", "flags": ["x"], "ev": 0.05, "lean": "Over"}
    rec = MS.snapshot_record("NFL", "2026-10-29", "CAR @ GB", row, "Pass Attempts", "GB", "CAR", kickoff="2099-01-01T00:00:00Z")
    assert rec["chance"] == 0.6 and rec["use_tag"] and rec["cushion"] > 0
    assert MS.save([rec], db) == 1
    assert MS.save([dict(rec, projection=40.0)], db) == 1                                # same key: updated, not added
    got = MS.load_snapshots("NFL", None, db)
    assert len(got) == 1 and got[0]["projection"] == 40.0
    assert MS.save([dict(rec, kickoff="2000-01-01T00:00:00Z")], db) == 0                 # after kickoff: never saved
    assert MS.snapshot_record("NFL", "d", "g", dict(row, line=None), "Pass Attempts") is None
    monkeypatch.setattr(MS, "DB_PATH", db)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert MS.approve_tuning("NFL", "Pass Attempts", 1.06, "results ran high", db_path=db)
    MT.clear_cache()
    assert abs(MT.factor("NFL", "Pass Attempts", "QB") - 1.06) < 1e-9 and MT.factor("NFL", "Receptions") == 1.0
    tid = MS.list_tuning(db_path=db)[0]["id"]
    assert MS.retire_tuning(tid, db_path=db)
    MT.clear_cache()
    assert MT.factor("NFL", "Pass Attempts") == 1.0


def test_postgame_page_grades_a_slate_and_needs_no_approval(monkeypatch):
    from streamlit.testing.v1 import AppTest
    snaps = [snap("Jordan Love", "GB", "Pass Attempts", 30.0, 29.5, "Over", opp=30.0, use=PE.USE_PARLAY, slot="QB")
             for _ in range(1)]
    # Nov 6: an adjustment needs two slates running the same way, so the QBs span two dates
    many = [dict(snaps[0], player=f"QB{i}", slate_date=("2026-10-29" if i % 2 else "2026-10-30")) for i in range(16)]
    monkeypatch.setattr(MS, "snapshot_dates", lambda sport, db_path=None: ["2026-10-29", "2026-10-30"])
    monkeypatch.setattr(MS, "load_snapshots", lambda sport=None, dates=None, db_path=None: snaps + many)
    monkeypatch.setattr(MS, "list_tuning", lambda active_only=True, db_path=None: [])
    box = PG.football_box(SUMMARY)
    for i in range(16):
        box["teams"]["GB"][f"qb{i}"] = {"pass_att": 41.0}
    monkeypatch.setattr(PG, "fetch_results", lambda sport, d, games, fetch=None: {("GB", "CAR"): box})
    at = AppTest.from_file(str(Path(__file__).parent / "views" / "41_Postgame_Review.py"), default_timeout=30)
    at.session_state["sport"] = "NFL"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    txt = " ".join(m.value for m in at.markdown)
    assert "Was the Use tag right?" in txt and "Pass Attempts: results ran" in txt
    assert not any(b.label == "Approve" for b in at.button)
    assert any("Nothing for you to approve" in c.value for c in at.caption)


def test_college_snapshots_match_on_school_name_not_just_abbreviation():
    # Oct 31: college snapshots carry CFBD school names ("Baylor"); ESPN keys the box by abbreviation ("BAY").
    # Only UCF (name == abbreviation) used to match, so 66 of 81 props from Oct 30 were voided.
    summary = json.loads((Path(__file__).parent / "test_fixtures" / "espn_ncaaf_summary_401856844_trimmed.json")
                         .read_text())
    board = {"events": [{"id": "401856844", "competitions": [{"competitors": [
        {"team": {"abbreviation": "UCF", "displayName": "UCF Knights", "location": "UCF", "id": "2116"}},
        {"team": {"abbreviation": "BAY", "displayName": "Baylor Bears", "location": "Baylor", "id": "239"}}]}]}]}

    def cfb_fetch(url, params=None):
        return board if url.endswith("scoreboard") else summary

    def s(player, team, market, proj, line, side):
        return {"sport": "NCAAF", "slate_date": "2026-10-30", "game": "Baylor @ UCF", "team": team,
                "opp": "UCF" if team == "Baylor" else "Baylor", "player": player, "market": market, "slot": "WR1",
                "projection": proj, "proj_opp": None, "line": line, "side": side, "flags": "[]"}
    snaps = [s("D.J. Lagway", "Baylor", "Pass Yards", 314.2, 256.5, "Over"),
             s("Caden Knighten", "Baylor", "Rush Attempts", 9.1, 6.5, "Over"),
             s("Gavin Freeman", "Baylor", "Receiving Yards", 96.4, 81.5, "Over"),
             s("Duke Watson", "UCF", "Rush Attempts", 12.1, 14.5, "Under")]
    res = PG.fetch_results("NCAAF", "2026-10-30", [(x["team"], x["opp"]) for x in snaps], fetch=cfb_fetch)
    g = {r["player"]: r for r in PG.grade(snaps, res)}
    assert g["D.J. Lagway"]["result"] == "hit" and g["D.J. Lagway"]["actual"] == 319     # "D.J." == "DJ"
    assert g["Caden Knighten"]["result"] == "hit" and g["Caden Knighten"]["actual"] == 7
    assert g["Gavin Freeman"]["actual"] == 114
    assert g["Duke Watson"]["result"] == "hit" and g["Duke Watson"]["margin"] == -32


def test_odds_archive_keeps_pre_kickoff_lines_for_past_dates(tmp_path):
    # Oct 31: a past date used to show no lines (the books' feed drops played games). Good pre-kickoff fetches are
    # archived and read back for that date; empty / error / in-game fetches never overwrite them.
    db = str(tmp_path / "m.db")
    got = {"offers": [{"player": "Wayne Harris", "line": 6.5}], "lines": {"total": 51.5}, "error": None}
    assert MS.save_odds("NCAAF", "2026-10-30", "Sacramento State", "Kent State", ("player_receptions",), got,
                        kickoff="2099-01-01T00:00:00Z", db_path=db)
    back = MS.load_odds("NCAAF", "2026-10-30", "Sacramento State", "Kent State", ["player_receptions"], db_path=db)
    assert back["offers"][0]["line"] == 6.5 and back["lines"]["total"] == 51.5 and back["archived_ts"]
    assert not MS.save_odds("NCAAF", "2026-10-30", "Sacramento State", "Kent State", ("player_receptions",),
                            dict(got, offers=[{"line": 9.5}]), kickoff="2000-01-01T00:00:00Z", db_path=db)
    assert not MS.save_odds("NCAAF", "2026-10-30", "Sacramento State", "Kent State", ("player_receptions",),
                            {"error": "The books haven't listed this game yet"}, db_path=db)
    again = MS.load_odds("NCAAF", "2026-10-30", "Sacramento State", "Kent State", ("player_receptions",), db_path=db)
    assert again["offers"][0]["line"] == 6.5                                             # untouched
    assert MS.load_odds("NCAAF", "2026-10-30", "Sacramento State", "Kent State", ("player_rush_yds",), db_path=db) is None


def test_star_out_under_misses_are_blamed_on_the_bump_not_the_player():
    # Oct 31: Bane, Suggs out, Under 19.5, minutes 33.1 -> 39 (+18%: under the 25% volume bar) -> was "Player".
    bane = {"result": "miss", "side": "Under", "proj_opp": 33.1, "actual_opp": 39.0,
            "flags": json.dumps(["↑ usage bump (Jalen Suggs out)"])}
    assert PG.cause(bane, 7) == PG.CAUSE_USAGE and PG.CAUSE_USAGE in PG.MODEL_CAUSES
    assert PG.cause(dict(bane, actual_opp=33.0), 7) == PG.CAUSE_PLAYER          # got his minutes, just shot well
    assert PG.cause(dict(bane, side="Over", actual_opp=30.0), 7) != PG.CAUSE_USAGE
    assert PG.cause(dict(bane, result="hit"), 7) is None


def test_star_out_rows_are_tagged_for_the_bet_log():
    assert PE.is_star_out({"flags": ["↑ usage bump (Egor Demin out)"]})
    assert PE.is_star_out({"absorbs": True, "flags": []})
    assert not PE.is_star_out({"flags": ["form incl. last season"]})


def test_nhl_box_reads_shots_from_S_not_the_SOG_label_and_grades():
    # Oct 31: NHL joins the review. ESPN's "SOG" label is SHOOTOUT goals; shots on goal is "S" (shotsTotal).
    summary = json.loads((Path(__file__).parent / "test_fixtures" / "espn_nhl_summary_401892612_trimmed.json")
                         .read_text())
    box = PG.hockey_box(summary)
    barron = box["teams"]["28"]["morgan barron"]
    assert (barron["g"], barron["a"], barron["pts"], barron["sog"], barron["blk"]) == (1, 0, 1, 3, 1)
    assert abs(barron["toi"] - 15.067) < 0.01 and "scratched guy" not in box["teams"]["28"]
    assert (box["teams"]["28"]["nico daws"]["saves"], box["teams"]["28"]["nico daws"]["sa"]) == (33, 37)
    assert box["score"] == {"26": 5, "28": 2} and box["final"]
    board = {"events": [{"id": "401892612", "competitions": [{"competitors": [
        {"team": {"abbreviation": "FLA", "displayName": "Florida Panthers", "id": "26"}},
        {"team": {"abbreviation": "WPG", "displayName": "Winnipeg Jets", "id": "28"}}]}]}]}
    seen = {}

    def nhl_fetch(url, params=None):
        seen.setdefault(url.rsplit("/", 1)[-1], params)
        return board if url.endswith("scoreboard") else summary
    snaps = [{"sport": "NHL", "slate_date": "2026-10-30", "game": "WPG @ FLA", "team": "28", "opp": "26",
              "player": "Morgan Barron", "market": "Shots on Goal", "slot": "F", "projection": 1.6, "proj_opp": 14.0,
              "line": 1.5, "side": "Over", "flags": "[]"},
             {"sport": "NHL", "slate_date": "2026-10-30", "game": "WPG @ FLA", "team": "28", "opp": "26",
              "player": "Nico Daws", "market": "Saves", "slot": "G", "projection": 26.0, "proj_opp": 29.0,
              "line": 27.5, "side": "Under", "flags": "[]"}]
    res = PG.fetch_results("NHL", "2026-10-30", [("28", "26")], fetch=nhl_fetch)
    g = {r["player"]: r for r in PG.grade(snaps, res)}
    assert g["Morgan Barron"]["result"] == "hit" and g["Morgan Barron"]["actual"] == 3
    assert g["Nico Daws"]["result"] == "miss" and g["Nico Daws"]["actual_opp"] == 37 and g["Nico Daws"]["margin"] == -3
    assert PG.fetch_results("NCAAMB", "2026-11-03", [("a", "b")], fetch=nhl_fetch) == {}
    assert seen["scoreboard"]["dates"] == "20261030"


def test_college_basketball_scoreboard_asks_for_all_of_division_one():
    seen = []
    PG.fetch_results("NCAAMB", "2026-11-03", [("Duke", "Army")],
                     fetch=lambda url, params=None: seen.append(params) or {"events": []})
    assert seen[0]["groups"] == 50 and PG.FAMILY["NCAAMB"] == "basketball"


def test_lock_record_counts_only_most_probable_and_prices_them():
    import postgame as PG
    import props_engine as PE
    rows = [{"result": "hit", "chance": 0.65, "cushion": 0.2, "gap": None, "price": -150},
            {"result": "miss", "chance": 0.62, "cushion": 0.16, "gap": None, "price": -120},
            {"result": "hit", "chance": 0.66, "cushion": 0.3, "gap": "big", "price": -110},     # books far off: not a lock
            {"result": "hit", "chance": 0.55, "cushion": 0.3, "gap": None, "price": -110}]      # under 60%: not a lock
    r = PG.lock_record(rows)
    assert r["Use"] == PE.MOST_PROBABLE and r["Graded"] == 2 and r["Hits"] == 1
    assert abs(r["Profit per $1"] - ((100 / 150) - 1) / 2) < 1e-9
    assert PG.lock_record(rows[2:]) is None


def _g(use, side, ev, price, hit, **kw):
    base = dict(sport="NFL", market="Receptions", actual=1.0, projection=1.0)
    base.update(kw)
    return dict(base, use_tag=use, side=side, ev=ev, price=price, chance=0.55, result="hit" if hit else "miss")


def test_single_advice_does_not_raise_bar_when_bigger_edges_did_worse():
    """Nov 6: NFL 🎯 singles at +3-5% earned money; +5%+ lost. Don't advise raising the bar -- point at Overs."""
    import postgame as PG, props_engine as PE
    g = ([_g(PE.USE_SINGLE, "Under", 0.04, -110, i % 3 != 0) for i in range(20)]
         + [_g(PE.USE_SINGLE, "Over", 0.08, -110, i % 4 == 0) for i in range(20)])
    out = [s for s in PG.suggestions(g) if "single" in s["text"].lower() or "Single" in s["text"]]
    assert out and "+3% -> +5%" not in out[0]["text"] and "Over singles are the drain" in out[0]["text"]


def test_single_advice_raises_bar_when_bigger_edges_earned_more():
    import postgame as PG, props_engine as PE
    g = ([_g(PE.USE_SINGLE, "Under", 0.04, -110, i % 3 == 0) for i in range(20)]
         + [_g(PE.USE_SINGLE, "Under", 0.08, -110, i % 2 == 0 and i % 5 != 0) for i in range(20)])
    txt = " ".join(s["text"] for s in PG.suggestions(g))
    assert "+3% -> +5%" in txt


def test_gap_advice_needs_profit_not_just_hit_rate():
    """Short Unders 'right' 65% at -200 lose money: no 'give the model more vote'."""
    import postgame as PG
    gaps = [dict(sport="NHL", market="Goals", actual=0.0, gap="big-low-count", model_hit=i % 20 < 13, projection=1.0, line=2.5, side="Under", price=-200,
                 result="hit" if i % 20 < 13 else "miss") for i in range(40)]
    out = [s for s in PG.suggestions(gaps) if "far from the projection" in s["text"]]
    assert out and out[0]["kind"] == "info" and "more vote" not in out[0]["text"]


def _t(date, proj, act):
    return dict(sport="NFL", market="Rush Yards", slot="QB", slate_date=date, projection=proj, actual=act,
                result="hit", line=proj)


def test_tuning_needs_two_slates_that_agree():
    """Nov 6: one big Sunday can't produce an adjustment on its own."""
    import postgame as PG
    one = [_t("2026-11-01", 40.0, 25.0) for _ in range(40)] + [_t("2026-11-02", 40.0, 45.0) for _ in range(3)]
    assert not [s for s in PG.suggestions(one) if s["kind"] == "tuning"]
    two = [_t("2026-11-01", 40.0, 25.0) for _ in range(30)] + [_t("2026-11-02", 40.0, 28.0) for _ in range(30)]
    assert [s for s in PG.suggestions(two) if s["kind"] == "tuning"]


def test_display_name_combos_grade():
    import postgame as PG
    box = {"pts": 12, "reb": 9, "ast": 4, "blk": 1, "stl": 2, "tov": 3}
    assert PG.stat_value("NBA", "Reb+Ast", box) == 13.0
    assert PG.stat_value("NBA", "Blocks+Steals", box) == 3.0
    assert PG.stat_value("NBA", "Turnovers", box) == 3.0
    assert PG.stat_value("NBA", "RA", box) == 13.0
    assert PG.stat_value("NBA", "Nonsense", box) is None


def test_los_angeles_clippers_matches_espns_la_clippers():
    """Nov 30 audit: ESPN names them "LA Clippers"; the boards say "Los Angeles Clippers"."""
    import postgame as PG
    la = PG._aliases({"displayName": "LA Clippers", "shortDisplayName": "Clippers", "abbreviation": "LAC",
                      "location": "LA", "name": "Clippers", "id": "12"})
    gs = PG._aliases({"displayName": "Golden State Warriors", "shortDisplayName": "Warriors", "abbreviation": "GS",
                      "location": "Golden State", "name": "Warriors", "id": "9"})
    assert PG._is("los angeles clippers", la) and PG._is("golden state warriors", gs)
    assert PG._is("lac", la) and not PG._is("los angeles lakers", la) and not PG._is("la", gs)
    board = {"events": [{"id": "1", "competitions": [{"competitors": [
        {"team": {"displayName": "Golden State Warriors", "name": "Warriors", "abbreviation": "GS", "location": "Golden State", "id": "9"}},
        {"team": {"displayName": "LA Clippers", "name": "Clippers", "abbreviation": "LAC", "location": "LA", "id": "12"}}]}]}]}
    fetch = lambda url, params=None: board if url.endswith("scoreboard") else {}       # noqa: E731
    out = PG.fetch_results("NBA", "2026-11-29", [("Los Angeles Clippers", "Golden State Warriors")], fetch=fetch)
    assert ("Los Angeles Clippers", "Golden State Warriors") in out


def test_college_nicknames_never_match_on_their_own():
    import postgame as PG
    az = PG._aliases({"displayName": "Arizona Wildcats", "name": "Wildcats", "abbreviation": "ARIZ", "location": "Arizona"})
    assert not PG._is("kentucky wildcats", az, nick=False) and PG._is("kentucky wildcats", az)


def test_box_scores_are_fetched_side_by_side():
    """Nov 30: Postgame Review spent 41 s fetching box scores one after another."""
    import threading
    import time
    import postgame as PG
    board = {"events": [{"id": str(i), "competitions": [{"competitors": [
        {"team": {"displayName": f"Home {i}", "name": f"H{i}", "abbreviation": f"H{i}", "id": f"h{i}"}},
        {"team": {"displayName": f"Away {i}", "name": f"A{i}", "abbreviation": f"A{i}", "id": f"a{i}"}}]}]}
        for i in range(6)]}
    live, peak = [0], [0]
    lock = threading.Lock()

    def fetch(url, params=None):
        if url.endswith("scoreboard"):
            return board
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        time.sleep(0.05)
        with lock:
            live[0] -= 1
        return {}
    games = [(f"Away {i}", f"Home {i}") for i in range(6)]
    out = PG.fetch_results("NBA", "2026-11-29", games, fetch=fetch)
    assert set(out) == set(games) and peak[0] > 1


def test_postgame_page_reads_a_settled_day_saved_and_saves_a_newly_graded_one(monkeypatch):
    """Nov 30: a settled day's grades are saved once and read back after that -- no snapshots or box scores for it."""
    from streamlit.testing.v1 import AppTest
    snaps = [dict(snap("Jordan Love", "GB", "Pass Attempts", 30.0, 29.5, "Over", opp=30.0, use=PE.USE_PARLAY, slot="QB"),
                  slate_date="2026-10-30")]
    loaded, saved = [], {}
    monkeypatch.setattr(MS, "snapshot_dates", lambda sport, db_path=None: ["2026-10-30", "2026-10-29"])
    monkeypatch.setattr(MS, "load_snapshots", lambda sport=None, dates=None, db_path=None: (loaded.append(list(dates or [])), snaps)[1])
    monkeypatch.setattr(MS, "list_tuning", lambda active_only=True, db_path=None: [])
    pre = [dict(snaps[0], slate_date="2026-10-29", actual=40.0, result="hit", model_hit=True)]
    monkeypatch.setattr(MS, "get_settings", lambda keys, db_path=None: {k: pre for k in keys if k.endswith(":2026-10-29")})
    monkeypatch.setattr(MS, "save_setting", lambda k, v, db_path=None: saved.__setitem__(k, v) or True)
    box = PG.football_box(SUMMARY)
    monkeypatch.setattr(PG, "fetch_results", lambda sport, d, games, fetch=None: {("GB", "CAR"): box})
    real_grade = PG.grade
    monkeypatch.setattr(PG, "grade", lambda sn, res: [dict(r, result="hit") for r in real_grade(sn, res)])
    at = AppTest.from_file(str(Path(__file__).parent / "views" / "41_Postgame_Review.py"), default_timeout=30)
    at.session_state["sport"] = "NFL"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert all("2026-10-29" not in d for d in loaded)            # the saved day was never re-graded
    assert any(k.endswith(":NFL:2026-10-30") for k in saved)      # the newly graded, settled day was saved
