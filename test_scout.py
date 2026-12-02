"""Dec 2 (owner): the always-on scout for entry points (scout.py)."""
from datetime import date, datetime, timezone

import scout as SC

NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)


def _event():
    def bm(key, over, under, point=20.5):
        return {"key": key, "markets": [{"key": "player_points", "outcomes": [
            {"name": "Over", "description": "A Player", "point": point, "price": over},
            {"name": "Under", "description": "A Player", "point": point, "price": under}]}]}
    return {"id": "e1", "home_team": "H", "away_team": "V", "commence_time": "2026-12-03T00:00:00Z",
            "bookmakers": [bm("novig", -105, -105), bm("draftkings", -115, -105), bm("fanduel", -112, -108),
                           bm("betmgm", -115, -105), bm("williamhill_us", +115, -140),   # Caesars: stale Over
                           {"key": "prizepicks", "markets": [{"key": "player_points", "outcomes": [
                               {"name": "Over", "description": "A Player", "point": 19.5},
                               {"name": "Under", "description": "A Player", "point": 19.5}]}]}]}


def test_finds_exchange_stale_book_and_pickem_gaps():
    found = []
    for (player, market), by_line in SC.parse(_event()).items():
        found += SC.find(player, market, by_line)
    kinds = {(o["kind"], o["venue"], o["side"]) for o in found}
    assert ("vs_exchange", "williamhill_us", "Over") in kinds and ("stale_book", "williamhill_us", "Over") in kinds
    assert ("pickem_line", "prizepicks", "Over") in kinds                # 19.5 vs the books' 20.5
    assert not any(o["venue"] == "draftkings" for o in found)


def test_scan_logs_first_sightings_once_and_grade_and_report():
    store = {}
    get, save = (lambda k, d=None: store.get(k, d)), (lambda k, v: store.__setitem__(k, v))
    r1 = SC.scan("NBA", "k", now=NOW, fetch_events=lambda: [_event()], fetch_odds=lambda eid: _event(), get=get, save=save)
    r2 = SC.scan("NBA", "k", now=NOW, fetch_events=lambda: [_event()], fetch_odds=lambda eid: _event(), get=get, save=save)
    assert r1["new"] >= 3 and r2["new"] == 0
    store["pg_graded:v1:NBA:2026-12-02"] = [{"player": "A Player", "market": "Points", "actual": 25}]
    assert SC.grade("NBA", "2026-12-02", get=get, save=save)["graded"] >= 3
    rep = SC.report(date(2026, 12, 3), get=get)
    assert any(g["ground"] == "stale_book" and g["w"] == 1 for g in rep)
