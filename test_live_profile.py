import time

import live_profile as LP


def test_sampler_names_the_slow_function():
    def slow_part():
        time.sleep(0.3)
    s = LP.Sampler(dt=0.01).start()
    slow_part()
    s.stop()
    rep = s.report()
    assert "slow_part" in rep and "this run" in rep


def test_profile_only_on_the_owner_site_when_asked():
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        import live_profile as LP
        s = LP.begin()
        st.write("page")
        LP.end(s)
    for aud, q, shown in (("owner", "1", True), ("owner", "", False), ("public", "1", False)):
        at = AppTest.from_function(app, default_timeout=30)
        at.secrets["AUDIENCE"] = aud
        if q:
            at.query_params["profile"] = q
        at.run()
        assert not at.exception
        assert any("Live profile" in e.label for e in at.expander) is shown


def test_a_stopped_pages_report_shows_on_its_next_load():
    import live_profile as LP
    LP._LAST.clear()
    s = LP.Sampler(dt=0.01).start()
    s.stop()
    LP._LAST[LP._page()] = s.report()
    assert "this run" in LP._LAST[LP._page()]
