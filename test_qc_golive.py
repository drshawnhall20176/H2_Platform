"""Dec 8 pre go-live QC: one time header, one date look, one record window label, the sport bar under the title."""
import pandas as pd

import components as C
import table_style as TS


def test_times_and_dates_read_the_same_everywhere():
    f, cfg = TS.tidy_times(pd.DataFrame([{"Starts": "7:00 PM ET", "Date": "2026-12-07", "Game": "A @ B"}]), None)
    assert f.iloc[0]["Starts"] == "7:00 PM" and f.iloc[0]["Date"] == "Mon Dec 7"
    assert cfg["Starts"]["label"] == TS.TIME_LABEL == "Time (ET)"
    g, cfg2 = TS.tidy_times(pd.DataFrame([{"When": "Tue", "Book": "DK"}]), None)       # a schedule's "When" stays
    assert "When" not in (cfg2 or {})
    e, cfg3 = TS.tidy_times(pd.DataFrame([{"Tip (ET)": "7:00 PM ET", "✓": False}]), None, editable=True)
    assert e.iloc[0]["Tip (ET)"] == "7:00 PM ET" and cfg3["Tip (ET)"]["label"] == "Time (ET)"   # tick grid: header only


def test_every_record_names_its_window_the_same_way():
    assert C.since_label() == "total, since 11/1"
    assert C.since_label("2026-12-02") == "total, since 12/2"
    assert C.since_days("2026-12-08") == 37


def test_the_sport_bar_is_drawn_once_under_the_title():
    seen = []
    C.AFTER_HEADER.clear()
    C.AFTER_HEADER.append(lambda: seen.append(1))
    C.page_header("🧪", "Title", "Sub")
    C.page_header("🧪", "Title again", "Sub")
    assert seen == [1] and not C.AFTER_HEADER
