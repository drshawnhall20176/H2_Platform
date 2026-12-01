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


def test_post_sends_once_and_refuses_stale_or_missing(monkeypatch):
    import analyst_ledger as AL
    import kotc as K
    st = Store()
    claimed = set()
    monkeypatch.setattr(AL, "posted", lambda k, s, d, db_path=None: (k, d) in claimed)
    monkeypatch.setattr(AL, "claim_post", lambda k, s, d, now=None, db_path=None: not ((k, d) in claimed or claimed.add((k, d))))
    monkeypatch.setattr(AL, "release_post", lambda k, s, d, db_path=None: claimed.discard((k, d)))
    sent, out = [], []
    hook = "https://discord.com/api/webhooks/x"

    class R:
        status_code = 204
        text = ""

    def send(url, json=None, timeout=None):
        sent.append(json["content"])
        return R()

    assert K.post("2026-12-01", hook, send, st.get_, now=5000.0, out=out.append) == 1        # no board
    info = {(r["Player"], "T"): {"pid": 100 + i} for i, r in enumerate(_rows())}
    K.save_snapshot("2026-12-01", _rows(), info, st.get_, st.save_, now=1000.0)
    assert K.post("2026-12-01", hook, send, st.get_, now=1000.0 + K.FRESH_S + 1, out=out.append) == 1   # stale
    assert K.post("2026-12-01", hook, send, st.get_, now=2000.0, out=out.append) == 0
    assert len(sent) == 1 and "King of the Court" in sent[0]
    assert K.post("2026-12-01", hook, send, st.get_, now=2100.0, out=out.append) == 0 and len(sent) == 1
    assert "already posted today" in out[-1]


def test_workflow_runs_on_kotc_days():
    wf = open(".github/workflows/kotc-post.yml").read()
    assert "python -u kotc.py post live" in wf and "DISCORD_WEBHOOK_URL" in wf and "playwright" in wf
    import kotc as K
    from datetime import date
    assert K.kotc_today(date(2026, 12, 1)) and not K.kotc_today(date(2026, 12, 2))
