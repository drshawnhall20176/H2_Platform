from datetime import datetime, timezone
import football_weather as FW


def test_multiplier_buckets_and_indoor():
    assert FW.multiplier("Pass Yards", {"wind": 8, "temp": 60}) == 1.0
    assert FW.multiplier("Pass Yards", {"wind": 17, "temp": 60}) == 0.935
    assert round(FW.multiplier("Pass Yards", {"wind": 22, "temp": 30}), 4) == round(0.89 * 0.97, 4)
    assert FW.multiplier("Pass Yards", {"wind": 25, "temp": 10, "indoor": True}) == 1.0
    assert FW.multiplier("Solo Tackles", {"wind": 25}) == 1.0
    assert FW.multiplier("Rush Yards", {"wind": 21}) == 1.10
    assert "wind 17 mph" in FW.flag("Receiving Yards", {"wind": 17, "temp": 50})


def test_slate_and_match():
    sb = {"events": [{"date": "2026-11-08T18:00Z", "competitions": [{
        "venue": {"fullName": "Arrowhead", "indoor": False, "address": {"city": "Kansas City", "state": "MO"}},
        "competitors": [{"homeAway": "home", "team": {"abbreviation": "KC", "displayName": "Kansas City Chiefs"}},
                        {"homeAway": "away", "team": {"abbreviation": "NYJ", "displayName": "New York Jets"}}]}]}]}
    geo = {"results": [{"latitude": 39.1, "longitude": -94.6, "admin1": "Missouri"}]}
    fc = {"hourly": {"time": [f"2026-11-08T{h:02d}:00" for h in range(24)], "temperature_2m": [35.0] * 24,
                     "wind_speed_10m": [18.0] * 24}}

    def fetch(url, params):
        return sb if "scoreboard" in url else geo if "geocoding" in url else fc
    FW._CACHE.clear()
    sl = FW.slate("NFL", "2026-11-08", fetch=fetch)
    g = FW.for_game(sl, "KC", "NYJ")
    assert g and g["wind"] == 18.0 and g["temp"] == 35.0 and not g["indoor"]
    assert FW.for_game(sl, "BUF", "MIA") is None
    FW._CACHE.clear()


def test_failed_lookups_are_not_remembered():
    FW._CACHE.clear()
    calls = []

    def go():
        calls.append(1)
        return None
    FW._cached("k", go)
    FW._cached("k", go)
    assert len(calls) == 2
    FW._CACHE.clear()


def test_labels():
    assert FW.label({"indoor": True}) == "🏟️ Dome"
    assert FW.label({"wind": 6, "temp": 59, "code": 0}) == "☀️ Clear 59°F · 6 mph"
    assert FW.label({"wind": 17, "temp": 38, "code": 73}).endswith("⚠️") and "🌨️ Snow 38°F 🥶" in FW.label({"wind": 17, "temp": 38, "code": 73})
    assert FW.label(None) == "—"
    assert FW.label_for("NBA", "2026-11-08", "A @ B") == ""


# Dec 6 (owner): kickoff time beside each game's weather
def test_kickoff_et_from_slate_entry():
    import football_weather as FW
    assert FW.kickoff_et({"kickoff": "2026-12-05T21:00Z"}) == "4:00 PM ET"
    assert FW.kickoff_et({"kickoff": "2026-12-06T01:00Z"}) == "8:00 PM ET"
    assert FW.kickoff_et({}) == "" and FW.kickoff_et(None) == ""      # older saved slates carry no kickoff


def test_kickoff_for_matches_game_label(monkeypatch):
    import football_weather as FW
    sl = [{"home": {"georgia", "uga"}, "away": {"texas", "tex"}, "indoor": False, "kickoff": "2026-12-05T21:00Z"}]
    monkeypatch.setattr(FW, "slate", lambda sport, d: sl)
    assert FW.kickoff_for("NCAAF", "2026-12-05", "Texas @ Georgia") == "4:00 PM ET"
    assert FW.kickoff_for("NCAAF", "2026-12-05", "UCLA @ Indiana") == ""
    assert FW.kickoff_for("NBA", "2026-12-05", "Texas @ Georgia") == ""


def test_kickoff_sort_earliest_first():
    import components as C
    times = ["8:00 PM ET", "", "12:00 PM ET", "4:00 PM ET", "11:30 AM ET"]
    assert sorted(times, key=C._kickoff_sort) == ["11:30 AM ET", "12:00 PM ET", "4:00 PM ET", "8:00 PM ET", ""]
