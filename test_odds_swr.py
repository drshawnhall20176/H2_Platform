import time

import best_bets_data as BBD


def test_odds_show_at_once_and_refresh_behind(monkeypatch):
    BBD._clear_odds()
    calls = []

    def fetch():
        calls.append(1)
        return [{"n": len(calls)}]
    t0 = time.time()
    assert BBD._swr(("k",), fetch, now=t0) == [{"n": 1}]                        # first visit waits
    assert BBD._swr(("k",), fetch, now=t0 + 60) == [{"n": 1}] and calls == [1]   # fresh: no fetch
    BBD._ODDS[("k",)] = (t0 - 900, [{"n": 1}])                                   # 15 minutes old
    assert BBD._swr(("k",), fetch) == [{"n": 1}]                                 # shown at once...
    for _ in range(100):
        if len(calls) == 2 and not BBD._ODDS_REFRESHING:
            break
        time.sleep(0.01)
    assert BBD._ODDS[("k",)][1] == [{"n": 2}]                                    # ...refreshed behind
    BBD._ODDS[("k",)] = (t0 - 4000, [{"n": 2}])                                  # over half an hour: wait
    assert BBD._swr(("k",), fetch) == [{"n": 3}]
    BBD._clear_odds()


def test_clearing_streamlit_caches_also_clears_the_odds():
    import cache_guard as CG
    BBD._ODDS[("x",)] = (time.time(), [])
    CG.clear_module_caches()
    assert not BBD._ODDS


def test_pickem_record_reads_only_the_graded_summaries(monkeypatch):
    from datetime import date
    import model_store as MS
    import pickem_slip as PKS
    asked = []

    def field(keys, f):
        asked.append((len(keys), f))
        return {PKS.KEY.format(app="pick6", date="2026-11-29"): {"n": 10, "hits": 6, "avg_chance": 0.55,
                                                                 "cleared": [4, 3, 0.6]}}
    monkeypatch.setattr(MS, "settings_field", field)
    monkeypatch.setattr(MS, "get_setting", lambda *a, **k: (_ for _ in ()).throw(AssertionError("whole board read")))
    tot = PKS.record("pick6", date(2026, 11, 30))
    assert asked == [(30, "graded")] and tot["n"] == 10 and tot["hits"] == 6 and tot["days"] == 1
