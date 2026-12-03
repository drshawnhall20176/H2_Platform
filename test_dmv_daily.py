"""Dec 2 (owner): H2 DMV Daily -- the daily DMV desk report and its public archive (dmv_daily.py)."""
from datetime import datetime, timezone

import dmv_daily as DMV

NOW = datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)                  # 8 AM ET


def _team(abbr, name, home, score=None, winner=None):
    t = {"homeAway": "home" if home else "away", "team": {"abbreviation": abbr, "displayName": name}}
    if score is not None:
        t["score"] = {"value": float(score), "displayValue": str(score)}
    if winner is not None:
        t["winner"] = winner
    return t


def _event(eid, when, us, them, done, detail="Final"):
    return {"id": eid, "date": when, "competitions": [{
        "competitors": [us, them], "venue": {"fullName": "Capital One Arena"},
        "broadcasts": [{"media": {"shortName": "MNMT"}}],
        "status": {"type": {"completed": done, "state": "post" if done else "pre", "shortDetail": detail,
                            "detail": detail}}}]}


SCHED = {"team": {"recordSummary": "13-12-0", "standingSummary": "5th in Metropolitan Division"}, "events": [
    _event("1", "2026-11-29T00:00Z", _team("WSH", "Washington Capitals", False, 2, False),
           _team("NYR", "New York Rangers", True, 3, True), True, "Final/OT"),
    _event("2", "2026-12-02T00:00Z", _team("WSH", "Washington Capitals", True, 3, True),
           _team("VAN", "Vancouver Canucks", False, 0, False), True),
    _event("3", "2026-12-04T01:00Z", _team("WSH", "Washington Capitals", False),
           _team("EDM", "Edmonton Oilers", True), False, "Thu, December 3rd at 8:00 PM EST"),
]}
BOARD = {"events": [{"id": "3", "competitions": [{"odds": [{"provider": {"name": "DraftKings"},
                                                               "details": "EDM -1.5", "overUnder": 6.5}]}]}]}


def _get(url, params=None):
    if url.endswith("/schedule"):
        return SCHED
    if url.endswith("/scoreboard"):
        assert params == {"dates": "20261203"}                                 # the game's ET date, not UTC's
        return BOARD
    raise AssertionError(url)


def test_last_result_and_next_game_with_the_line():
    r = DMV.team_report(DMV.TEAMS[2], NOW, get=_get, injuries=[], news=[])
    assert r["record"] == "13-12-0" and r["standing"].startswith("5th")
    assert r["last"]["won"] is True and (r["last"]["us"], r["last"]["them"]) == ("3", "0") and r["last"]["home"]
    assert r["next"]["opp"] == "Edmonton Oilers" and not r["next"]["home"]
    assert r["next"]["line"] == "EDM -1.5 · O/U 6.5 (DraftKings)"
    md = DMV.team_markdown(r, NOW)
    assert "**Last:** Beat the Vancouver Canucks 3–0 (Tue Dec 1, home)" in md
    assert "**Next:** at Edmonton Oilers — Tomorrow, Dec 3, 8:00 PM ET · MNMT · Capital One Arena" in md
    assert "nobody listed" in md and "(writer: add yours here)" in md


def test_overtime_loss_and_injuries_and_news_by_team():
    sched = {"team": {}, "events": SCHED["events"][:1]}
    inj = [{"name": "Tom Wilson", "team": "Washington Capitals", "abbr": "WSH", "pos": "RW", "status": "out",
            "label": "Out"},
           {"name": "Someone Else", "team": "Edmonton Oilers", "abbr": "EDM", "pos": "C", "status": "out",
            "label": "Out"}]
    news = [{"headline": "Capitals recall a defenseman", "teams": ["Washington Capitals"], "athletes": [],
             "published": NOW, "url": "https://espn.com/x", "summary": ""},
            {"headline": "Oilers win again", "teams": ["Edmonton Oilers"], "athletes": [], "published": NOW,
             "url": "", "summary": ""}]
    r = DMV.team_report(DMV.TEAMS[2], NOW, get=lambda u, p=None: sched, injuries=inj, news=news)
    md = DMV.team_markdown(r, NOW)
    assert "Lost to the New York Rangers 2–3 (OT)" in md and "no game on the schedule" in md
    assert "Tom Wilson (RW) — Out" in md and "Someone Else" not in md
    assert "Capitals recall a defenseman ([ESPN](https://espn.com/x))" in md and "Oilers win" not in md


def test_an_unreachable_team_still_leaves_the_edition_whole():
    def boom(url, params=None):
        raise ConnectionError("down")
    d = DMV.draft("2026-12-02", now=NOW, get=boom, injuries={}, news={})
    assert d["title"] == "H2 DMV Daily — Wednesday, December 2, 2026"
    assert d["body"].count("couldn't be reached") == 4 and d["body"].count("### ") == 4


def test_publish_keeps_every_edition_and_marks_a_republish_updated():
    data = {}
    get, save = (lambda k, d=None: data.get(k, d)), (lambda k, v: data.__setitem__(k, v))
    ed = DMV.publish("2026-12-02", "", "body", "Dr. Shawn Hall", get, save, now=NOW)
    assert ed["title"].startswith("H2 DMV Daily") and "updated" not in ed
    DMV.publish("2026-12-03", "T", "b2", "Deezy", get, save, now=NOW)
    again = DMV.publish("2026-12-02", "T", "body v2", "Dr. Shawn Hall", get, save, now=NOW)
    assert again["updated"] and again["published"] == ed["published"]
    assert DMV.editions(get) == ["2026-12-03", "2026-12-02"] and data[DMV.BYLINE_KEY] == "Dr. Shawn Hall"
    try:
        DMV.publish("2026-12-04", "T", " ", "x", get, save)
        assert False, "an empty edition is never published"
    except ValueError:
        pass


def test_plain_text_keeps_links_readable():
    txt = DMV.plain_text({"title": "T", "byline": "B", "body": "### 🏒 Capitals\n- **Last:** [ESPN](https://e.com/a)"})
    assert txt.startswith("T\nBy B") and "ESPN <https://e.com/a>" in txt and "**" not in txt


def test_page_renders_the_latest_edition(monkeypatch):
    from streamlit.testing.v1 import AppTest
    eds = {"2026-12-01": {"day": "2026-12-01", "title": "H2 DMV Daily — Tuesday", "body": "### 🏒 Capitals\n- x",
                          "byline": "Dr. Shawn Hall", "published": "2026-12-01T13:00:00+00:00"}}
    monkeypatch.setattr(DMV, "editions", lambda get=None: list(eds))
    monkeypatch.setattr(DMV, "edition", lambda day, get=None: eds.get(day))
    monkeypatch.setattr(DMV, "draft", lambda day=None, **k: {"title": "Draft", "body": "draft body", "teams": []})
    monkeypatch.setattr(DMV, "_store", lambda get=None, save=None: ((lambda k, d=None: d), (lambda k, v: None)))
    at = AppTest.from_file("views/84_DMV_Daily.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("H2 DMV Daily — Tuesday" in m.value for m in at.markdown)
    assert any("Dr. Shawn Hall" in c.value for c in at.caption)
