"""Dec 9: prop snapshots keep the projection from before the shrink toward the line."""
import model_store as MS


def test_snapshot_keeps_raw_projection(tmp_path):
    db = str(tmp_path / "m.db")
    row = {"player": "A", "pid": 1, "projection": 10.2, "projection_raw": 12.0, "line": 9.5, "side": "Over",
           "p_final": 0.55}
    rec = MS.snapshot_record("NBA", "2026-12-09", "X @ Y", row, "Rebounds")
    assert rec["projection"] == 10.2 and rec["projection_raw"] == 12.0
    MS.save([rec], db_path=db)
    got = MS.load_snapshots("NBA", ["2026-12-09"], db_path=db)
    assert got and got[0]["projection_raw"] == 12.0


def test_unshrunk_row_saves_projection_as_raw():
    rec = MS.snapshot_record("NHL", "2026-12-09", "X @ Y", {"player": "B", "projection": 2.4, "line": 1.5,
                                                           "side": "Over", "p_final": 0.6}, "Shots on Goal")
    assert rec["projection_raw"] == 2.4
