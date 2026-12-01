

def test_role_alerts_nov30():
    import who_benefits as WB
    rows = [{"player": "Backup Guard", "with": {"min": 18, "fga": 7, "pts": 8.0}, "without": {"min": 30, "fga": 13,
             "pts": 15.5}, "n_with": 10, "n_without": 5, "d_min": 12, "d_fga": 6, "d_pts": 7.5},
            {"player": "Priced In", "with": {"min": 20, "fga": 8, "pts": 9.0}, "without": {"min": 28, "fga": 12,
             "pts": 14.0}, "n_with": 10, "n_without": 5, "d_min": 8, "d_fga": 4, "d_pts": 5.0},
            {"player": "No Gain", "with": {"min": 30, "fga": 12, "pts": 15.0}, "without": {"min": 30, "fga": 12,
             "pts": 18.0}, "n_with": 10, "n_without": 5, "d_min": 0, "d_fga": 0, "d_pts": 3.0}]
    got = WB.role_alerts(rows, {"Backup Guard": 10.5, "Priced In": 13.5, "No Gain": 14.5}, "Star")
    assert [a["player"] for a in got] == ["Backup Guard"] and "15.5" in got[0]["text"] and "without Star" in got[0]["text"]
