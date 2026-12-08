"""Dec 8: page views from the QC crawler (H2_QC set) are never counted as member usage."""
import usage as U


def test_qc_views_are_not_counted(monkeypatch):
    monkeypatch.setenv("H2_QC", "1")
    U.hit("public", "today", "s1", day="2099-01-01")
    assert "2099-01-01" not in U._PENDING


def test_headless_robots_are_not_members():
    ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/130.0.6723.31 Safari/537.36"
    assert U.is_robot(ua)
    assert not U.is_robot("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Version/18.1 Mobile Safari/604.1")
    assert not U.is_robot("")
