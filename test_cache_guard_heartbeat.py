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


def test_history_keeps_a_point_every_five_minutes_with_the_peak_between(monkeypatch):
    saved = {}
    use = iter([900.0, 1800.0, 1000.0, 1000.0, 1000.0])
    monkeypatch.setattr(CG, "rss_mb", lambda: next(use))
    monkeypatch.setattr(CG, "detail", lambda: {"sessions": 3, "active_sessions": 2, "threads": 40,
                                               "cache_mb_total": 11.0, "module_tables": [["line_history._INDEX_MEMO", 90000]]})
    for k in ("beat", "detail"):
        monkeypatch.setitem(CG._STATE, k, 0.0)
    monkeypatch.setitem(CG._STATE, "win_peak", 0.0)
    CG._STATE.pop("hist", None)
    get = lambda k, d=None: [{"at": "earlier", "rss": 1}] if k.startswith("memory_history") else d   # noqa: E731
    save = lambda k, v: saved.__setitem__(k, v)                                                       # noqa: E731
    assert CG.heartbeat(now=1000.0, save=save, audience="public", get=get)
    CG.heartbeat(now=1100.0, save=save, audience="public", get=get)          # the 1.8 GB spike between points
    assert CG.heartbeat(now=1400.0, save=save, audience="public", get=get)
    h = saved["memory_history:public"]
    assert h[0]["at"] == "earlier" and len(h) == 3                            # continues the saved series
    assert h[1]["rss"] == 900 and h[2]["peak"] == 1800 and h[2]["tables"][0][0] == "line_history._INDEX_MEMO"
    CG._STATE.pop("hist", None)


def test_module_tables_names_the_big_in_process_tables():
    import sys
    import types
    m = types.ModuleType("h2_fake_memo")
    m.__file__ = CG.__file__.replace("cache_guard.py", "h2_fake_memo.py")
    m._BIG = {"k": (1.0, list(range(5000)))}
    m._small = {"a": 1}
    sys.modules["h2_fake_memo"] = m
    try:
        t = dict((n, c) for n, c in CG.module_tables())
        assert t.get("h2_fake_memo._BIG", 0) >= 5000 and "h2_fake_memo._small" not in t
    finally:
        del sys.modules["h2_fake_memo"]


def test_note_run_attributes_growth_to_pages():
    CG._STATE["grow"] = {}
    CG.note_run("today", 1000, 1040)
    CG.note_run("today", 1040, 1030)
    CG.note_run("games", 1030, 1100)
    assert CG._STATE["grow"] == {"today": (2, 40.0), "games": (1, 70.0)}
    CG.note_run("x", None, 5)
    assert "x" not in CG._STATE["grow"]
    CG._STATE["grow"] = {}
