"""Dec 1 (owner: "it should find and present options to me"): the executive assistant's inbox."""
from datetime import date

import pytest


class Store(dict):
    def get_(self, k, d=None):
        return self.get(k, d)

    def save_(self, k, v):
        self[k] = v
        return True


SNAPS = [{"book": "draftkings", "line": 20.5, "side": "over", "price": -120, "captured_at": "2026-12-01T10:00"},
         {"book": "draftkings", "line": 20.5, "side": "over", "price": -110, "captured_at": "2026-12-01T12:00"},
         {"book": "fanduel", "line": 20.5, "side": "over", "price": -105, "captured_at": "2026-12-01T11:00"},
         {"book": "betmgm", "line": 21.5, "side": "over", "price": +100, "captured_at": "2026-12-01T11:00"},
         {"book": "caesars", "line": 20.5, "side": "under", "price": +100, "captured_at": "2026-12-01T11:00"}]


def test_best_prices_same_line_side_latest_per_book():
    import options as OP
    got = OP.best_prices(SNAPS, 20.5, "Over")
    assert [(g["book"], g["price"]) for g in got] == [("fanduel", -105), ("draftkings", -110)]
    assert [g["book"] for g in OP.best_prices(SNAPS, 20.5, "Over", books=["draftkings"])] == ["draftkings"]


def test_bet_options_route_to_usable_books_and_respect_max():
    import options as OP
    import owner_card as OC
    rows = [{"call": OC.BET, "units": 1.0, "sport": "NBA", "pick": "A Points Over 20.5", "price": -110, "why": "x"},
            {"call": OC.PAPER, "units": 0.0, "sport": "NBA", "pick": "B"}]
    acc = {"draftkings": {"balance": 100, "max_bet": 4}, "fanduel": {"limited": True}}
    got = OP.bet_options(rows, acc, 10.0, lambda r: OP.best_prices(SNAPS, 20.5, "Over"))
    assert len(got) == 1
    ch = {c["key"]: c for c in got[0]["choices"]}
    assert ch["bet"]["book"] == "draftkings" and ch["bet"]["stake"] == 4 and "its max" in ch["bet"]["label"]
    assert ch["half"]["stake"] == 2.0 and "skip" in ch and got[0]["default"] == "bet"
    # no prices saved: the boards' price
    got = OP.bet_options(rows, {}, 10.0, lambda r: [])
    assert "boards' price" in got[0]["choices"][0]["label"]


def test_side_options_are_always_offered_when_the_finder_has_any():
    import options as OP
    board = {"singles": [{"sport": "NBA", "pick": "C Assists 9+", "Price": 780, "Honest chance": 0.14,
                          "EV per $1": 0.23, "time": "10:00 PM", "tested": True}] * 4,
             "parlays": [{"sport": "NBA", "game": "X @ Y", "legs": [{"pick": "a"}, {"pick": "b"}, {"pick": "c"}],
                          "american": 5000, "fair_american": 3000, "id": "t1", "time": "10:00 PM", "story": "s"}]}
    got = OP.side_options(board, {}, lambda r: [])
    assert sum(o["title"].startswith("🎯") for o in got) == OP.SIDE_SINGLES
    par = [o for o in got if o["title"].startswith("🎟️")][0]
    assert "+3000" in par["why"] and par["choices"][0]["parlay"] and par["default"] == "paper"


def test_book_housekeeping():
    import options as OP
    assert OP.book_options({}, {}, [], date(2026, 12, 1))[0]["id"] == "books|setup"
    acc = {"draftkings": {"balance": 50, "updated": "2026-11-20"}, "fanduel": {"balance": 20, "updated": "2026-12-01"}}
    pb = {"draftkings": {"clv_n": 25, "beat": 0.68}}
    promos = [{"name": "King of the Court", "book": "DraftKings", "sports": ["NBA"]}]
    ids = {o["id"] for o in OP.book_options(acc, pb, promos, date(2026, 12, 1))}
    assert {"books|stale", "books|limit|draftkings", "books|promo|King of the Court"} <= ids


def test_parse_picks_matches_board():
    import options as OP
    reads = [{"player": "Jalen Brunson", "market": "Points", "line": 26.5},
             {"player": "Jalen Brunson", "market": "Assists", "line": 7.5},
             {"player": "Joel Embiid", "market": "Rebounds", "line": 11.5},
             {"player": "Jalen Williams", "market": "Points", "line": 20.5}]
    got = OP.parse_picks("Brunson over 26.5 pts -115\nEmbiid u 11.5 reb\nWilliams o20.5 points\nrandom chatter", reads)
    assert got[0]["read"]["market"] == "Points" and got[0]["side"] == "Over" and got[0]["price"] == -115
    assert got[1]["read"]["player"] == "Joel Embiid" and got[1]["side"] == "Under" and got[1]["line"] == 11.5
    assert got[2]["read"]["player"] == "Jalen Williams"
    assert got[3]["read"] is None


def test_poll_and_judgment_and_answers():
    import market_guide as MG
    import options as OP
    import owner_card as OC
    import shutoff as SO
    poll = OP.poll_text([{"call": OC.BET, "sport": "NBA", "pick": "A"}, {"call": OC.SKIP, "sport": "NBA", "pick": "B"}],
                        "2026-12-01")
    assert "1️⃣ NBA · A" in poll and "· B" not in poll
    guide = [{"sport": "NBA", "market": "Rebounds", "status": MG.WATCH, "n": MG.PASS_N - 5, "w": 10, "l": 15,
              "roi": MG.PASS_ROI + 0.02, "moved": 20, "beat": 12},
             {"sport": "NHL", "market": "Saves", "status": MG.PASS, "n": 40, "roi": -0.2, "moved": 30, "beat": 18},
             {"sport": "NHL", "market": "Points", "status": MG.WATCH, "n": 10, "roi": 0.1}]
    dec = {"pause|NHL|Saves": {"kind": "pause", "decision": "override"}}
    j = OP.judgment_options(guide, dec, {})
    assert {o["id"] for o in j} == {"judgment|NBA|Rebounds", "judgment|NHL|Saves"}
    held = next(o for o in j if o["id"] == "judgment|NHL|Saves")
    assert "held on the close" in held["title"]
    st = Store()
    assert OP.answer("2026-12-01", held, held["choices"][0], get=st.get_, save=st.save_)
    assert st[SO.OWNER_KEY]["NHL|Saves"]["since"] == "2026-12-01"
    SO._CACHE.pop("owner", None)
    assert OP.load("2026-12-01", get=st.get_)["judgment|NHL|Saves"]["choice"] == "pause"
    assert OP.counts(j, OP.load("2026-12-01", get=st.get_))["judgment"] == 1


def test_checkin_lines_model_only():
    import options as OP
    st = Store()
    lines = OP.checkin_lines("2026-12-01", get=st.get_)
    assert any("Side bets" in ln for ln in lines) and any("Options for you" in ln for ln in lines)
    src = open("options.py").read()
    seg = src[src.index("def checkin_lines"):]
    assert "betlog" not in seg and "book_accounts" not in seg


def test_options_page_renders_and_is_office_only():
    from streamlit.testing.v1 import AppTest
    import office as OF
    import streamlit as st
    st.cache_data.clear()
    at = AppTest.from_file("views/81_Options.py", default_timeout=90).run()
    assert not at.exception, at.exception
    assert OF.is_office_page("81") and "81" in OF.FIRST_IN_SECTION
    assert '"Options for you"}' in open("streamlit_app.py").read()


def test_half_stakes_is_a_standing_choice_the_card_applies():
    import market_guide as MG
    import options as OP
    import owner_card as OC
    st = Store()
    g = [{"sport": "NCAAMB", "market": "Spread", "status": MG.WATCH, "n": 164, "w": 80, "l": 84,
          "roi": MG.PASS_ROI + 0.03, "moved": 100, "beat": 49}]
    o = OP.judgment_options(g, {}, {})[0]
    half = next(c for c in o["choices"] if c["key"] == "half")
    OP.answer("2026-12-01", o, half, get=st.get_, save=st.save_)
    assert OP.half_markets(st.get_) == {"NCAAMB|Spread": {"since": "2026-12-01"}}
    again = OP.judgment_options(g, {}, {}, OP.half_markets(st.get_))[0]
    assert again["default"] == "half" and "half stakes since 2026-12-01" in again["why"]
    test = next(c for c in o["choices"] if c["key"] == "test")
    OP.answer("2026-12-02", o, test, get=st.get_, save=st.save_)
    assert OP.half_markets(st.get_) == {}
    # the card halves that market's stake
    row = {"sport": "NCAAMB", "pick": "X -3.5", "kind": "bet", "market": "Spread", "edge": 0.05, "price": -110}
    import focus_list as FL
    row["kind"] = FL.BET
    full = OC.build([row], g, {}, {}, half={})[0]
    halved = OC.build([row], g, {}, {}, half={f"NCAAMB|{OC.market_of(row)}": {"since": "2026-12-01"}})[0]
    assert halved["units"] == full["units"] / 2 and "Half stakes" in halved["why"]


def test_no_price_pick_gets_one_answer_everywhere():
    """Dec 1 (owner, Taylor Hendricks PRA Under 13.5): the card said 🃏 Bet, its verdict said not a bet, and the
    Owner's card said 🟡 Small test -- a pick with no sportsbook price yet."""
    import focus_list as FL
    import game_previews as GP
    import owner_card as OC
    import player_card as PC
    import props_money as PMS
    play = {"_earned": 0.50, "RealPrice": None}
    short = GP.earned_short(play)
    assert short and short["needed"] == PMS.PICKEM_NEED                  # judged at the pick'em break-even
    assert GP.prop_bet("NBA", GP.TESTED_ICONS[0] + " tag", play).startswith("🧪")        # not waved through as a 🃏 Bet
    v = PC.verdict({"Side": "Under", "Line": 13.5, "_earned": 0.50, "RealPrice": None}, "NBA")
    assert "not a bet" in v["text"] and "pick'em line needs" in v["text"]
    row = {"sport": "NBA", "pick": "T Pts+Reb+Ast Under 13.5", "kind": FL.BET, "price": None, "market": "Pts+Reb+Ast",
           "edge": None}
    c = OC.call(row, {}, {}, {})
    assert c["call"] == OC.PAPER and c["units"] == 0 and "No sportsbook price" in c["why"]
    priced = GP.earned_short({"_earned": 0.50, "RealPrice": -110})
    assert priced and abs(priced["needed"] - 110 / 210) < 1e-9


def test_owners_card_opens_a_chosen_card_once():
    src = open("views/79_Owners_Card.py").read()
    assert "on_change=_oc_chosen" in src and 'st.session_state.pop("_oc_open_now", None)' in src


def test_side_bets_stake_a_tenth_of_the_unit():
    import options as OP
    # Dec 2 (owner: 1% of bankroll is the unit): a $0.58 unit makes a side bet $0.10 (the books' minimum), a $20 unit $2
    assert OP.side_stake(0.58) == 0.10 and OP.side_stake(20) == 2.0 and OP.side_stake(None) == OP.SINGLE_STAKE
    board = {"singles": [{"sport": "NBA", "pick": "A 4+ Threes", "Honest chance": 0.11, "Price": 1120,
                          "EV per $1": 0.3}], "parlays": []}
    got = OP.side_options(board, {}, lambda r: [], unit=20)
    assert got[0]["choices"][0]["stake"] == 2.0 and "0.1 unit" in got[0]["choices"][0]["label"]
