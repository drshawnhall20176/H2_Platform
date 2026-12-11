"""Dec 11 (owner: "the fair live projections are non-descript and can be easily missed"): the Live Games card shows
the projected final and the fair live spread / total as tiles, each beside the book's live line."""


def _helpers():
    src = open("views/54_Live_Games.py").read()
    ns = {}
    exec(src[src.index("def book_lines"):src.index("def _bets_table")], ns)
    return ns["book_lines"], ns["fair_tiles"]


BETS = [{"bet": "Dubai Basketball -16.5"}, {"bet": "Dubai Basketball to win"}, {"bet": "Over 170.5"},
        {"bet": "Under 170.5"}, {"bet": "Besiktas Fuzul Istanbul +16.5"}]
G = {"home": "Dubai Basketball", "away": "Besiktas Fuzul Istanbul"}


def test_book_lines_read_the_live_bets():
    book_lines, _ = _helpers()
    assert book_lines(BETS, "Dubai Basketball") == (-16.5, 170.5)
    assert book_lines(BETS, "Besiktas Fuzul Istanbul") == (16.5, 170.5)       # the same line, from the other side
    assert book_lines([], "x") == (None, None)


def test_tiles_show_the_fair_numbers_beside_the_book():
    _, fair_tiles = _helpers()
    t = fair_tiles(G, {"bets": BETS, "fair_spread": -19, "fair_total": 171}, 95, 76)
    assert [x["value"] for x in t] == ["95–76", "-19", "171"]
    assert "· Dubai Basketball · book Dubai Basketball -16.5" in t[1]["label"] and "book 170.5" in t[2]["label"]
    t = fair_tiles(G, {"bets": [], "fair_spread": 4.5, "fair_total": 150}, 70, 74)   # away favored, no live line
    assert t[0]["value"] == "74–70" and "Besiktas" in t[0]["label"].split("·")[1].split(" over ")[0]
    assert t[1]["value"] == "-4.5" and "Besiktas Fuzul Istanbul" in t[1]["label"] and "book" not in t[1]["label"]


def test_next_up_shows_an_eastern_time_not_the_raw_utc_stamp():
    """Dec 11: the international games listed '2026-12-11T16:00:00Z' under Time (ET)."""
    from datetime import datetime
    import pytz
    import components as C
    import live_lead as LL
    et = pytz.timezone("America/New_York")
    g = {"home": "Dubai", "away": "Besiktas", "kickoff": "2026-12-11T19:15:00Z"}
    rows = LL.next_up([g], lambda g: None, lambda g, p: None, lambda g: C._kick_dt(g.get("kickoff")),
                      et.localize(datetime(2026, 12, 11, 12, 0)))
    assert rows[0]["Start"] == "2:15 PM"
    g2 = dict(g, detail="Sat, December 13th at 7:00 PM EST")                 # the US feeds' own text is kept
    assert LL.next_up([g2], lambda g: None, lambda g, p: None, lambda g: C._kick_dt(g.get("kickoff")),
                      et.localize(datetime(2026, 12, 11, 12, 0)))[0]["Start"] == g2["detail"]
