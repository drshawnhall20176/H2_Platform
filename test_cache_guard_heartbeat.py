import cache_guard as CG


def test_heartbeat_saves_once_a_minute(monkeypatch):
    saved = []
    monkeypatch.setattr(CG, "rss_mb", lambda: 512.0)
    monkeypatch.setitem(CG._STATE, "beat", 0.0)
    assert CG.heartbeat(now=1000.0, save=lambda k, v: saved.append((k, v)), audience="public")
    assert not CG.heartbeat(now=1030.0, save=lambda k, v: saved.append((k, v)), audience="public")
    assert CG.heartbeat(now=1061.0, save=lambda k, v: saved.append((k, v)), audience="public")
    k, v = saved[0]
    assert k == "memory:public" and v["rss_mb"] == 512 and v["limit_mb"] == CG.limit_mb() and len(saved) == 2


def test_the_limit_is_lower_now():
    assert CG.limit_mb() <= 1000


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
