from datetime import datetime, timedelta, timezone

import best_bets_data as BBD


def test_fresh_saved_offers_are_read_back_and_stale_ones_refetched():
    store, calls = {}, []
    now = datetime(2026, 11, 29, 17, 0, tzinfo=timezone.utc)
    kw = dict(get=lambda k, d=None: store.get(k, d), put=lambda k, v: store.__setitem__(k, v))

    def fetch():
        calls.append(1)
        return [{"market": "Points", "player": "A", "point": 20.5}]
    a = BBD.pickem_offers("NBA", "2026-11-29", "k", fetch=fetch, now=now, **kw)
    b = BBD.pickem_offers("NBA", "2026-11-29", "k", fetch=fetch, now=now + timedelta(minutes=9), **kw)
    assert a == b and len(calls) == 1
    BBD.pickem_offers("NBA", "2026-11-29", "k", fetch=fetch, now=now + timedelta(minutes=11), **kw)
    assert len(calls) == 2


def test_empty_fetch_is_not_saved():
    store = {}
    out = BBD.pickem_offers("NBA", "2026-11-29", "k", fetch=lambda: [], get=lambda k, d=None: store.get(k, d),
                            put=lambda k, v: store.__setitem__(k, v))
    assert out == [] and store == {}
