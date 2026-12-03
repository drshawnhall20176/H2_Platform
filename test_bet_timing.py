from datetime import date

import bet_timing as BT


def test_table_and_tags():
    def rows_fn(kind, sp, ds):
        if kind != "money" or sp != "NBA" or ds != "2026-11-25":
            return []
        return ([{"sport": "NBA", "player": f"p{i}", "market": "Points", "side": "Over", "clv_mark": "beat"}
                 for i in range(15)]
                + [{"sport": "NBA", "player": f"q{i}", "market": "Points", "side": "Over", "clv_mark": "lost"}
                   for i in range(5)]
                + [{"sport": "NBA", "player": "x", "market": "Rebounds", "side": "Over", "clv_mark": "same"}])
    t = BT.table(date(2026, 11, 27), rows_fn=rows_fn)
    assert t == {("NBA", "Points"): (15, 5)}
    assert BT.tag_for("NBA", "Points", tbl=t).startswith("🕐 Bet early") and "15 of 20" in BT.tag_for("NBA", "Points", tbl=t)
    assert BT.tag(5, 15).startswith("⏳ No rush") and BT.tag(10, 9) is None and BT.tag(11, 9) is None
    assert BT.tag_for("NBA", "Rebounds", tbl=t) is None


def test_saved_table_round_trip():
    store = {}
    BT.table.__globals__["_MEMO"].clear()
    rows = {("NBA", "Points"): (15, 5)}
    store[BT.KEY] = {"rows": [[sp, mk, b, l] for (sp, mk), (b, l) in rows.items()]}
    assert BT.load(get=lambda k, d=None: store.get(k)) == rows
    assert BT.tag_for("NBA", "Points", tbl=rows).startswith("🕐")
