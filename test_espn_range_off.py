from datetime import date


def test_range_query_is_off_in_the_app_and_months_are_read(monkeypatch):
    import importlib
    import basketball_engine as BB
    src = open(BB.__file__).read()
    assert "\nRANGE_QUERY = False" in src
    monkeypatch.setattr(BB, "RANGE_QUERY", False)
    calls = []

    def fetch(url, params=None):
        calls.append(dict(params or {}))
        return {"events": []}
    BB.scoreboard_events_in_window("https://x/apis/site/v2/sports/basketball/nba", fetch,
                                   date(2026, 11, 1), date(2026, 11, 29))
    assert calls and all("-" not in str(c.get("dates")) for c in calls)     # never a START-END range
