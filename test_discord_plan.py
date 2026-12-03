"""Dec 3 (owner): one Discord card a day, a Tuesday weekly recap, and the alerts on the site (discord_plan.py)."""
from datetime import date, datetime, timezone

import discord_plan as DP


def test_only_the_daily_card_and_the_weekly_recap_post():
    assert DP.ALLOWED == {"hot_tickets", "weekly_recap"}
    for kind in ("alerts", "analyst_desk", "kotc", "community", "hot_recap"):
        assert not DP.allowed(kind)


def test_alerts_go_to_the_site_feed_not_discord(monkeypatch):
    import alerts as AL
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://example.invalid/hook")
    assert AL._send("x", post=lambda *a, **k: (_ for _ in ()).throw(AssertionError("posted"))) == "saved"
    data = {}
    get, put = (lambda k, d=None: data.get(k, d)), (lambda k, v: data.__setitem__(k, v))
    now = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
    AL.save_feed("2026-12-03", "💲 one", 1, 0, get, put, now)
    AL.save_feed("2026-12-03", "🚑 two", 0, 1, get, put, now)
    f = AL.feed("2026-12-03", get)
    assert [x["text"] for x in f] == ["💲 one", "🚑 two"] and f[1]["outs"] == 1


def test_the_quiet_posters_send_nothing(monkeypatch, capsys):
    import analyst_publisher as AP
    import community_post as CP
    seen = {}
    monkeypatch.setattr(AP, "run", lambda keys, **k: seen.update(k) or 0)
    assert AP.main(["--post", "--sports", "NBA"]) == 0
    assert seen["post"] is False and seen["lock"] is True                    # still locks and grades the record
    monkeypatch.setattr(CP, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
    assert CP.main(["auto"]) == 0 and "off" in capsys.readouterr().out


def test_weekly_recap_covers_tuesday_through_monday(monkeypatch):
    import official as OF
    import weekly_recap as WR
    assert WR.week_of(date(2026, 12, 8)) == (date(2026, 12, 1), date(2026, 12, 7))
    rows = [{"result": "win", "price": +120, "stake": 1.0, "lane": "core", "sport": "NBA", "pick": "A Points Over 20.5",
             "_day": "2026-12-03"},
            {"result": "loss", "price": -141, "stake": 1.0, "lane": "pickem", "sport": "NHL", "pick": "B SOG Under 2.5",
             "_day": "2026-12-04"}]
    asked = []
    monkeypatch.setattr(OF, "rows_between", lambda a, b, get=None: asked.append((a, b)) or rows)
    t = WR.text(date(2026, 12, 8), url="https://h2.example/")
    assert asked[0] == ("2026-12-02", "2026-12-07")                          # never before the baseline
    assert "Dec 1 – Dec 7" in t and "1–1 · +0.20 u · ROI +10.0%" in t
    assert "A Points Over 20.5 (+120)" in t and "https://h2.example/edge_reports" in t
    sent = []
    monkeypatch.setattr(WR, "text", lambda *a, **k: "recap")
    import analyst_ledger as AL
    claims = set()
    monkeypatch.setattr(AL, "claim_post", lambda k, s, d: (k, s, d) not in claims and not claims.add((k, s, d)))
    assert WR.run(post=True, today=date(2026, 12, 8), webhook="https://discord.com/api/webhooks/x", send=lambda u, json=None, **k: sent.append(1)
                  or type("R", (), {"status_code": 204, "text": ""})(), out=lambda *_: None) == 0
    WR.run(post=True, today=date(2026, 12, 8), webhook="https://discord.com/api/webhooks/x", send=lambda *a, **k: sent.append(2),
           out=lambda *_: None)
    assert sent == [1]                                                        # once a week


def test_edge_reports_page_renders(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import alerts as AL
    monkeypatch.setattr(AL, "feed", lambda day, get=None: [{"ts": "2026-12-03T20:00:00+00:00", "text": "💲 **NBA**",
                                                           "edges": 2, "outs": 0}])
    at = AppTest.from_file("views/85_Edge_Reports.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(m.label == "💲 Price edges" and m.value == "2" for m in at.metric)
