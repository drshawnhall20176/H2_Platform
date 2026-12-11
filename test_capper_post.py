"""Dec 11: the Capper Filter's Discord posts (capper_post.py) -- the 4:00 card leads with the record, a later run
posts only what changed, and nothing posts twice."""
from datetime import datetime, timezone

import capper_post as CP

NOW = datetime(2026, 12, 11, 21, 2, tzinfo=timezone.utc)           # 4:02 PM ET


def _play(player, side="Under", line=1.5, market="Threes Made", price=140, edge=0.024,
          ko="2026-12-12T00:10:00Z", game="Pacers @ Wizards"):
    return {"player": player, "side": side, "line": line, "market": market, "price": price, "book": "BetMGM",
            "edge": edge, "kickoff": ko, "game": game}


def _run(at, label, nba=(), nhl=()):
    return {"at": at, "label": label, "leagues": {"NBA": {"picks": list(nba)}, "NHL": {"picks": list(nhl)}}}


Y_ROWS = [{"pick": "Ayo Dosunmu Under 2.5 Threes Made", "price": -162, "result": "win", "clv_mark": "beat"},
          {"pick": "Aaron Nesmith Under 1.5 Threes Made", "price": 140, "result": "loss", "clv_mark": "beat"},
          {"pick": "Vince Dunn Under 1.5 Shots on Goal", "price": 115, "result": "loss", "clv_mark": "beat"}]


def test_units_at_the_posted_price():
    assert CP.units("win", -162) == 100 / 162 and CP.units("win", 140) == 1.4
    assert CP.units("loss", 140) == -1.0 and CP.units("void", 140) == 0.0


def test_record_counts_losses_and_the_close():
    rec = CP.record("2026-12-10", graded_fn=lambda d, g: Y_ROWS if d == "2026-12-10" else [])
    assert (rec["w"], rec["l"], rec["beat"], rec["lost"]) == (1, 2, 3, 0)
    line = CP.record_line(rec)
    assert "1–2" in line and "beat the closing line on 3 of 3" in line
    assert "starts" in CP.record_line(CP.record("2026-12-09", graded_fn=lambda d, g: []))


def test_card_leads_with_the_record_then_yesterday_then_plays():
    run = _run("2026-12-11T21:00:00+00:00", "4:00 PM ET", nba=[_play("Jalen Brunson", side="Over", line=26.5,
                                                                      market="Points", price=-105)])
    rec = CP.record("2026-12-10", graded_fn=lambda d, g: Y_ROWS)
    text = CP.card_text("2026-12-11", run, rec, "2026-12-10", Y_ROWS)
    i_rec, i_y, i_play = text.index("Capper Filter record"), text.index("Thu Dec 10"), text.index("Jalen Brunson")
    assert i_rec < i_y < i_play
    assert "❌ Aaron Nesmith" in text and "beat the close" in text
    assert "21+" in text


def test_a_day_with_nothing_through_says_so():
    text = CP.card_text("2026-12-11", _run("x", "4:00 PM ET"), CP.record("2026-12-09", graded_fn=lambda d, g: []),
                        "2026-12-10", [])
    assert "nothing cleared the filter" in text


def test_update_posts_only_what_changed_and_nothing_when_nothing_did():
    a, b, c = _play("A One", game="G1"), _play("B Two", game="G2"), _play("C Three", game="G3")
    first = _run("2026-12-11T21:00:00+00:00", "4:00 PM ET", nba=[a, b])
    posted = CP.run_plays(first)
    keys = [CP.play_key(p) for p in posted]
    same = _run("2026-12-11T23:15:00+00:00", "6:15 PM ET", nba=[a, b])
    assert CP.update_text("2026-12-11", same, keys, posted) == ""
    changed = _run("2026-12-11T23:15:00+00:00", "6:15 PM ET", nba=[a, c])
    text = CP.update_text("2026-12-11", changed, keys, posted)
    assert "Added" in text and "C Three" in text and "Dropped" in text and "B Two" in text
    assert "still counts on the record" in text and "A One" not in text


def test_a_game_starting_is_not_a_drop():
    early = _play("Early Tip", ko="2026-12-11T23:30:00Z", game="G9")          # 6:30 PM ET, inside the 6:15 buffer
    first = _run("2026-12-11T21:00:00+00:00", "4:00 PM ET", nba=[early])
    later = _run("2026-12-11T23:15:00+00:00", "6:15 PM ET")
    assert CP.update_text("2026-12-11", later, [CP.play_key(p) for p in CP.run_plays(first)],
                          CP.run_plays(first)) == ""


def test_posting_claims_once_and_splits_long_cards(monkeypatch):
    import capper_filter as CF
    runs = [_run("2026-12-11T21:00:00+00:00", "4:00 PM ET",
                 nba=[_play(f"Player {i}", game=f"G{i}") for i in range(30)])]
    monkeypatch.setattr(CF, "runs", lambda day, get=None: runs)
    monkeypatch.setattr(CP, "graded", lambda day, get=None: [])
    sent, claims, store = [], set(), {}
    monkeypatch.setattr(CP, "_get_setting", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(CP, "_save_setting", lambda k, v: store.__setitem__(k, v))

    def claim(kind, sport, day, now=None):
        if (kind, sport, day) in claims:
            return False
        claims.add((kind, sport, day))
        return True

    class R:
        status_code = 204
    send = lambda url, json, timeout: sent.append(json["content"]) or R()   # noqa: E731
    hook = "https://discord.com/api/webhooks/1/x"
    posted = lambda kind, sport, day: (kind, sport, day) in claims          # noqa: E731
    assert CP.run(post=True, now=NOW, webhook=hook, send=send, claim=claim, release=lambda *a: None,
                  posted=posted, out=lambda s: None) == 0
    assert len(sent) >= 2 and all(len(s) <= 2000 for s in sent)
    n = len(sent)
    CP.run(post=True, now=NOW, webhook=hook, send=send, claim=claim, release=lambda *a: None, posted=posted,
           out=lambda s: None)
    assert len(sent) == n                                                   # never twice
    runs.append(_run("2026-12-11T23:15:00+00:00", "6:15 PM ET",
                     nba=[_play(f"Player {i}", game=f"G{i}") for i in range(30)] + [_play("New Guy", game="G99")]))
    CP.run(post=True, now=NOW, webhook=hook, send=send, claim=claim, release=lambda *a: None, posted=posted,
           out=lambda s: None)
    assert len(sent) == n + 1 and "UPDATE" in sent[n] and "New Guy" in sent[n] and "Dropped" not in sent[n]
