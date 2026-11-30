"""Nov 30: the card warm-up runs in the background at most once per WARM_EVERY and never raises."""
import card_warm as CW


def test_kick_once_per_window(monkeypatch):
    ran = []
    monkeypatch.setattr(CW, "warm", lambda: ran.append(1) or 1)
    CW._STATE.update(at=0.0, running=False)
    assert CW.kick(now=1000.0)
    for _ in range(200):
        if not CW._STATE["running"]:
            break
        import time
        time.sleep(0.01)
    assert ran == [1]
    assert not CW.kick(now=1000.0 + CW.WARM_EVERY - 1)
    assert CW.kick(now=1000.0 + CW.WARM_EVERY + 1)


def test_warm_survives_failures(monkeypatch):
    import today_visual as TV
    monkeypatch.setattr(CW, "_sports", lambda: ["NBA"])
    monkeypatch.setattr(TV, "all_props", lambda sp: (_ for _ in ()).throw(RuntimeError("x")))
    assert CW.warm() >= 1


def test_section_does_nothing_without_profile():
    import live_profile as LP
    with LP.section("player card"):
        x = 1
    assert x == 1
