import cache_guard as CG


def test_heartbeat_saves_once_a_minute(monkeypatch):
    saved = []
    monkeypatch.setattr(CG, "rss_mb", lambda: 512.0)
    monkeypatch.setitem(CG._STATE, "beat", 0.0)
    assert CG.heartbeat(now=1000.0, save=lambda k, v: saved.append((k, v)), audience="public")
    assert not CG.heartbeat(now=1030.0, save=lambda k, v: saved.append((k, v)), audience="public")
    assert CG.heartbeat(now=1061.0, save=lambda k, v: saved.append((k, v)), audience="public")
    beats = [(k, v) for k, v in saved if k == "memory:public"]
    k, v = beats[0]
    assert v["rss_mb"] == 512 and v["limit_mb"] == CG.limit_mb() and len(beats) == 2
    assert any(k == "memory_detail:public" for k, _ in saved)               # the detail under its own key


def test_the_limit_sits_above_normal_use():
    # Dec 2: above a served site's 1.2-1.4 GB and well under Streamlit Community Cloud's 2.7 GB
    assert 1600 < CG.limit_mb() <= 2200


def test_a_clear_that_does_not_help_backs_off(monkeypatch):
    """Nov 30: both sites sat near 2 GB; the clears didn't move them and only made every page cold."""
    monkeypatch.setitem(CG._STATE, "last", 0.0)
    monkeypatch.setitem(CG._STATE, "backoff_until", 0.0)
    monkeypatch.setattr(CG, "rss_mb", lambda: 2000.0)
    monkeypatch.setattr(CG, "clear_module_caches", lambda: 0)
    monkeypatch.setattr(CG, "trim", lambda *a: True)
    cleared = []
    assert CG.watchdog(now=10_000, rss=2000, clear=lambda: cleared.append(1))
    assert not CG.watchdog(now=10_100, rss=2000, clear=lambda: cleared.append(1))     # backing off
    assert CG.watchdog(now=10_000 + CG.BACKOFF_S + 1, rss=2000, clear=lambda: cleared.append(1))
    assert len(cleared) == 2


def test_detail_never_raises():
    d = CG.detail()
    assert isinstance(d, dict) and "module_caches" in d
