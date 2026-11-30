"""Nov 30: the Retrospective skips rewriting a day when this process just wrote the same graded rows."""
import grading_history as GH


def test_should_record_once_per_rows():
    GH._RECORDED_MEMO.clear()
    plays = [{"PlayerId": 1, "Market": "pts", "Hit": True}]
    assert GH.should_record("2026-11-29", "NBA", plays)
    assert not GH.should_record("2026-11-29", "NBA", plays)
    assert GH.should_record("2026-11-29", "NBA", [dict(plays[0], Hit=False)])     # a change writes
    assert GH.should_record("2026-11-28", "NBA", plays)                          # another day writes
