"""Dec 8: page views from the QC crawler (H2_QC set) are never counted as member usage."""
import usage as U


def test_qc_views_are_not_counted(monkeypatch):
    monkeypatch.setenv("H2_QC", "1")
    U.hit("public", "today", "s1", day="2099-01-01")
    assert "2099-01-01" not in U._PENDING
