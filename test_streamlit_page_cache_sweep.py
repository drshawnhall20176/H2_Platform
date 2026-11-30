def test_sweep_keeps_only_the_boards_this_run_used():
    """Nov 30: a visitor's session held the board of every page they had opened."""
    import streamlit_page_cache as PSC
    state = {"_psc_hot_hand_val": [1] * 10, "_psc_hot_hand_sig": "a", "_psc_hot_hand_at": 100.0,
             "_psc_nfl_hh_val": [2] * 10, "_psc_nfl_hh_sig": "b", "_psc_nfl_hh_at": 200.0, "other": 1}
    assert PSC.sweep(150.0, state) == 1
    assert "_psc_hot_hand_val" not in state and "_psc_hot_hand_sig" not in state
    assert state["_psc_nfl_hh_val"] == [2] * 10 and state["other"] == 1
    state["_psc_old_val"] = [3]                                    # a board saved before this change (no _at)
    assert PSC.sweep(150.0, state) == 1 and "_psc_old_val" not in state


def test_compute_once_marks_its_board_used():
    from streamlit.testing.v1 import AppTest

    def app():
        import streamlit as st
        import streamlit_page_cache as PSC
        st.session_state.setdefault("calls", 0)

        def build(d):
            st.session_state["calls"] += 1
            return [d]
        PSC.compute_once("x", build, "2026-11-30")
        PSC.sweep(0.0)
    at = AppTest.from_function(app, default_timeout=30)
    at.run()
    at.run()
    assert at.session_state["calls"] == 1 and at.session_state["_psc_x_val"] == ["2026-11-30"]
