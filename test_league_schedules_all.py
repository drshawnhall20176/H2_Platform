"""Dec 4 (owner): League Schedules opens on All sports -- every league that plays that day."""
from datetime import datetime


def test_all_sports_shows_every_league_with_games(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import schedule_board as SB
    import sport_scope as SC
    game = lambda h, a: {"home": h, "away": a, "dt": datetime(2026, 12, 5, 0, 10)}     # noqa: E731
    fake = {"NBA": {"grouped": {"East": {None: [game("Knicks", "Nets")]}}, "other": [], "has_divisions": False},
            "NHL": {"grouped": {}, "other": [game("Caps", "Rangers")], "has_divisions": False},
            "NCAAMB": {"grouped": {}, "other": [], "has_divisions": False}}               # no games: left out
    monkeypatch.setattr(SB, "todays_schedule", lambda sp, d: fake.get(sp))
    assert SC.is_multi("league_schedules")
    at = AppTest.from_file("views/28_League_Schedules.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    # Dec 8: the page no longer draws its own sport buttons; the shared top sport bar (streamlit_app) does
    shown = " ".join(m.value for m in at.markdown)
    assert "Knicks" in shown and "Caps" in shown


def test_schedule_is_on_the_owner_site_only():
    # Dec 4 (owner): Today already shows each day's games -- Schedule leaves the members' sidebar
    import nav_layout as NL
    src = open("streamlit_app.py").read()
    assert "League Schedules" in NL.OWNER_SITE_ONLY and 'NL, "OWNER_SITE_ONLY"' in src and 'audience != "owner"' in src
