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
