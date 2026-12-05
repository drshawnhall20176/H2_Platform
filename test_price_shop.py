"""Dec 5 (owner): the official record at the best book price for the same line when each pick was posted."""
import price_shop as PSH

PICK = {"sport": "NBA", "_day": "2026-12-02", "player": "A Guy", "market": "Reb+Ast", "side": "Over", "line": 5.5,
        "price": -124, "result": "win", "first_seen": "2026-12-02T18:20:00+00:00"}


def _snap(price, line=5.5, side="over", at="2026-12-02T18:16:00"):
    return {"side": side, "line": line, "price": price, "captured_at": at, "book": "fanduel"}


def test_names_meet():
    assert PSH.canon("Reb+Ast") == PSH.canon("player_rebounds_assists") == "rebounds assists"
    assert PSH.canon("Pts+Reb+Ast") == PSH.canon("player_points_rebounds_assists")


def test_best_price_is_the_snapshot_when_posted_same_line_only():
    snaps = [_snap(-110), _snap(-105, at="2026-12-02T22:16:00"),       # later price: hindsight, not counted
             _snap(+120, line=6.5), _snap(-108, side="under")]
    assert PSH.best_price(PICK, snaps) == -110
    assert PSH.best_price(dict(PICK, line=5.0), snaps) is None         # a pick'em-only whole line: no book had it


def test_priced_keeps_the_better_of_own_and_book():
    idx = {("A Guy", "player_rebounds_assists"): [_snap(-110)]}
    got = PSH.priced([PICK, dict(PICK, player="B Guy")], index_for=lambda sp, d: idx)
    assert got[0]["best_price"] == -110 and got[0]["book_better"]
    assert got[1]["best_price"] == -124 and not got[1]["book_better"]


def test_rule_scoreboard_tracks_it_on_paper():
    import rule_scoreboard as RS
    assert "official_best_price" in RS.LABELS and "official_best_price" not in RS.MANAGED
