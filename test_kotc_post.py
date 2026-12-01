"""Dec 1 (owner): the King of the Court post for the Discord, and its receipt."""


class Store(dict):
    def get_(self, k, d=None):
        return self.get(k, d)

    def save_(self, k, v):
        self[k] = v
        return True


def _rows():
    names = ["A Star", "B Big", "C Guard", "D Wing", "E Forward", "F Bench", "G Sixth", "H Rookie"]
    ch = [0.09, 0.08, 0.07, 0.06, 0.05, 0.03, 0.02, 0.01]
    ceil = [60, 55, 52, 50, 48, 54, 58, 70]
    return [{"Player": n, "Team": "T", "Opp": "O", "Game": "O @ T", "King chance": c, "Adj PRA": 40 - i,
             "Ceiling (90th)": cl} for i, (n, c, cl) in enumerate(zip(names, ch, ceil))]


def test_snapshot_picks_post_and_grade():
    import kotc as K
    st = Store()
    info = {(r["Player"], "T"): {"pid": 100 + i} for i, r in enumerate(_rows())}
    assert K.save_snapshot("2026-12-01", _rows(), info, st.get_, st.save_, now=1000.0)
    assert not K.save_snapshot("2026-12-01", _rows(), info, st.get_, st.save_, now=1500.0)   # within 30 minutes
    snap = st[K.SNAP_KEY.format(day="2026-12-01")]
    p = K.picks(snap)
    assert [r["Player"] for r in p["top"]] == ["A Star", "B Big", "C Guard"]
    assert p["sleeper"]["Player"] == "G Sixth"                     # H Rookie is under the 1.5% floor
    txt = K.post_text("Tue Dec 1", snap)
    assert "1. A Star" in txt and "Sleeper:** G Sixth" in txt and "Drop your pick" in txt and "21+" in txt
    results = {100 + i: {"pts": 20, "reb": 5, "ast": 5} for i in range(8)}
    results[106] = {"pts": 40, "reb": 15, "ast": 10}               # the sleeper wins it
    results[999] = {"pts": 10, "reb": 2, "ast": 1}
    g = K.grade("2026-12-01", results, st.get_, st.save_)
    assert g["winner"] == "G Sixth" and g["winner_pra"] == 65 and g["sleeper"]["finish"] == 1 and not g["top5_won"]
    assert K.grade("2026-12-01", results, st.get_, st.save_) is None   # graded once
    nxt = K.post_text("Tue Dec 8", snap, K.last_graded("2026-12-08", get=st.get_))
    assert "Last time: G Sixth took the crown with 65 PRA" in nxt
    assert not K.save_snapshot("2026-12-01", _rows(), info, st.get_, st.save_, now=99999.0)  # graded: frozen


def test_wired_into_page_options_and_morning_job():
    assert "KOTC.save_snapshot(date_str, _k, player_info)" in open("views/10_Hot_Hand_Engine.py").read()
    assert "KOTC.post_text(" in open("views/81_Options.py").read()
    assert "python kotc.py grade" in open(".github/workflows/daily-review.yml").read()
