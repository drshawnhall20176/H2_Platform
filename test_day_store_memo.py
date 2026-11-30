from datetime import datetime, timezone

import day_store as DS


def test_a_fresh_section_is_read_once_and_copied(monkeypatch):
    """Nov 30: Model Record re-downloaded its big sections on every visit."""
    import model_store as MS
    reads = []
    now = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(MS, "get_setting", lambda k, d=None: reads.append(k) or {"at": "2026-11-30T14:30:00+00:00",
                                                                                   "v": {"rows": [1, 2]}})
    monkeypatch.setattr(MS, "save_setting", lambda k, v: True)
    DS._MEMO.clear()
    a = DS.get("report_card", "2026-11-30", lambda: {"rows": []}, now=now)
    a["rows"].append(3)                                                  # a caller changes its copy
    b = DS.get("report_card", "2026-11-30", lambda: {"rows": []}, now=now)
    assert b == {"rows": [1, 2]} and len(reads) == 1
    DS._MEMO.clear()
