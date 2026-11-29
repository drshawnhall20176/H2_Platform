from datetime import datetime, timezone

import alerts as AL
import who_benefits as WB


def _box(players):
    return {k.lower(): dict(v, name=k, team="Knicks") for k, v in players.items()}


def test_split_finds_the_teammate_who_gains():
    star = {"MIN": "36", "FG": "10-20", "PTS": "28"}
    boxes = []
    for _ in range(4):
        boxes.append(_box({"Star": star, "Guard": {"MIN": "28", "FG": "5-11", "PTS": "13"},
                           "Wing": {"MIN": "30", "FG": "4-9", "PTS": "11"}}))
    for _ in range(3):
        boxes.append(_box({"Star": {"MIN": "0", "dnp": True}, "Guard": {"MIN": "35", "FG": "8-18", "PTS": "22"},
                           "Wing": {"MIN": "31", "FG": "4-10", "PTS": "12"}}))
    rows = WB.split(boxes, "Star")
    assert rows[0]["player"] == "Guard" and abs(rows[0]["d_fga"] - 7) < 1e-9 and rows[0]["n_without"] == 3
    g = WB.gainers(rows)
    assert g[0]["player"] == "Guard" and "+7 min" in g[0]["what"]
    assert all(x["player"] != "Wing" for x in g)               # +1 shot, +1 min: not a real gain


def test_too_few_games_without_says_nothing():
    star = {"MIN": "36", "FG": "10-20", "PTS": "28"}
    boxes = [_box({"Star": star, "Guard": {"MIN": "28", "FG": "5-11", "PTS": "13"}}) for _ in range(5)]
    boxes.append(_box({"Star": {"MIN": "0", "dnp": True}, "Guard": {"MIN": "36", "FG": "9-18", "PTS": "25"}}))
    assert WB.split(boxes, "Star") == []


def _offer(over, under):
    return {"market": "player_points", "player": "A Player", "point": 20.5, "over": over, "under": under,
            "home_team": "Knicks", "away_team": "Celtics", "commence_time": "2026-11-30T00:00:00Z", "event_id": "e"}


def test_run_sends_each_alert_once_and_skips_the_first_injury_check():
    now = datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)
    offers = [_offer({"draftkings": -110, "fanduel": -112, "betmgm": -110, "betrivers": -108, "williamhill_us": 125},
                     {"draftkings": -110, "fanduel": -108, "betmgm": -110, "betrivers": -112, "williamhill_us": -150})]
    sent, claimed, store = [], set(), {}

    def claim(items):
        new = [k for k in items if k not in claimed]
        claimed.update(new)
        return len(new)
    ents = [[{"name": "B Player", "status": "out", "abbr": "NYK", "label": "Out"}],
            [{"name": "B Player", "status": "out", "abbr": "NYK", "label": "Out"},
             {"name": "A Player", "status": "out", "abbr": "NYK", "label": "Out"}]]
    kw = dict(now=now, offers_for=lambda sp: offers, gainers_for=lambda sp, e: [{"player": "C", "what": "+5 min"}],
              claim=claim, get=lambda k, d=None: store.get(k, d), put=lambda k, v: store.__setitem__(k, v),
              sports_=("NBA",))
    import sports
    import pytest
    mp = pytest.MonkeyPatch()
    mp.setattr(sports, "in_season", lambda s: True)
    mp.setattr(AL, "_send", lambda text, post=None: sent.append(text) or "sent")
    try:
        r1 = AL.run("2026-11-29", entries_for=lambda sp: ents[0], **kw)
        assert r1["edges"] == 1 and r1["outs"] == 0                   # first check: injuries only noted
        r2 = AL.run("2026-11-29", entries_for=lambda sp: ents[1], **kw)
        assert r2["edges"] == 0 and r2["outs"] == 1                   # the edge isn't sent twice; A is newly out
        assert "Caesars" in sent[0] and "A Player" in sent[1] and "C (+5 min)" in sent[1]
    finally:
        mp.undo()
