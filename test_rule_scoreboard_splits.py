"""Dec 4 (owner): Overs only / without NHL / without 🩹 few-games -- tracked forward beside the full records."""
import discord_picks as DP
import official as OF
import rule_scoreboard as RS


def test_splits_track_beside_the_full_records(monkeypatch):
    off = [{"_day": "2026-12-04", "result": "win", "side": "Over", "sport": "NBA", "price": -122},
           {"_day": "2026-12-04", "result": "loss", "side": "Under", "sport": "NHL", "price": -122},
           {"_day": "2026-12-04", "result": "loss", "side": "Under", "sport": "NBA", "price": -122},
           {"_day": "2026-12-04", "side": "Over", "sport": "NBA"}]                       # open: not counted
    dp = [{"_day": "2026-12-04", "result": "win", "price": None, "app": "prizepicks", "flag": None},
          {"_day": "2026-12-04", "result": "loss", "price": -122, "flag": "🩹 Only 2 recent games"}]
    monkeypatch.setattr(OF, "rows_between", lambda a, b, get=None: off)
    monkeypatch.setattr(DP, "rows_between", lambda a, b, get=None: dp)
    out = RS.from_official_splits("2026-12-04", "2026-12-04")
    assert [len(out[k]) for k in ("official_all|ALL", "official_overs|ALL", "official_no_nhl|ALL")] == [3, 1, 2]
    assert len(out["discord_all|ALL"]) == 2 and len(out["discord_no_few|ALL"]) == 1
    assert out["discord_no_few|ALL"][0][2] > 1                                   # a flip is priced at its app's leg


def test_splits_stay_on_paper():
    for rule in ("official_all", "official_overs", "official_no_nhl", "discord_all", "discord_no_few"):
        assert rule not in RS.MANAGED and rule in RS.LABELS
        assert RS.stage(rule, "ALL", "2026-12-20", {}) == "Paper"
