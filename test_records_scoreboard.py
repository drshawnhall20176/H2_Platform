"""Dec 5 (owner): every pick record in one Office table with stoplights."""


def test_scoreboard_lights_each_category(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import components as C
    import discord_picks as DP
    import long_shots_scan as LSS
    import official as OF
    import picks_performance as PP
    import pocket_sgp as PS
    yd = C.yesterday_et()
    off = [{"result": "win", "price": -110, "stake": 1.0, "_day": yd}] * 30 + \
          [{"result": "loss", "price": -110, "stake": 1.0, "_day": "2026-12-02"}] * 10
    monkeypatch.setattr(OF, "rows_between", lambda a, b, get=None: off)
    monkeypatch.setattr(DP, "rows_between", lambda a, b, get=None: [{"result": "loss", "price": -110, "_day": yd}])
    monkeypatch.setattr(PP, "ledger_picks", lambda kind, sp, a, b, get=None: [
        {"day": yd, "result": "loss", "units": -1.0, "dec": 1.9}] * 25 if kind == "money" else [])
    monkeypatch.setattr(C, "pocket_record", lambda d, days=30: {"x": {"n": 0, "w": 0, "units": 0.0}})
    monkeypatch.setattr(PS, "history", lambda d, **k: [])
    monkeypatch.setattr(LSS, "record", lambda d, *a, **k: {"total": {"w": 1, "l": 3, "units": 2.0},
                                                          "yday": {"w": 0, "l": 0, "units": 0.0}})
    at = AppTest.from_file("views/87_Records_Scoreboard.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    df = next(d.value for d in at.dataframe if "Overall" in d.value.columns)
    by = dict(zip(df["Category"], df["Overall"]))
    assert by["🏁 Official record"] == "🟢 Winning" and by["💰 Money props"] == "🔴 Losing"
    assert by["💎 Long Shots (members' page)"] == "🟡 Too few to call"
    yday = dict(zip(df["Category"], df["Yesterday"]))
    assert yday["🏁 Official record"] == "🟢 Up" and yday["📣 Discord picks (beta)"] == "🔴 Down"


def test_scoreboard_is_office_only():
    import office as OF
    assert OF.is_office_page("87") and OF.PAGES["87"] == "📒 MONEY"
    assert '"Records Scoreboard"}' in open("streamlit_app.py").read()


def test_needs_to_win_explains_a_red_light_on_a_winning_record(monkeypatch):
    # Dec 5 (owner: "how is the official record labeled as losing with a 51-45 record?")
    from streamlit.testing.v1 import AppTest
    import components as C
    import discord_picks as DP
    import long_shots_scan as LSS
    import official as OF
    import picks_performance as PP
    import pocket_sgp as PS
    yd = C.yesterday_et()
    off = [{"result": "win", "price": -124, "stake": 1.0, "_day": yd}] * 51 + \
          [{"result": "loss", "price": -124, "stake": 1.0, "_day": "2026-12-02"}] * 45
    monkeypatch.setattr(OF, "rows_between", lambda a, b, get=None: off)
    monkeypatch.setattr(DP, "rows_between", lambda a, b, get=None: [])
    monkeypatch.setattr(PP, "ledger_picks", lambda *a, **k: [])
    monkeypatch.setattr(C, "pocket_record", lambda d, days=30: {})
    monkeypatch.setattr(PS, "history", lambda d, **k: [])
    monkeypatch.setattr(LSS, "record", lambda d, *a, **k: {"total": {"w": 0, "l": 0, "units": 0.0, "be": 0.0},
                                                          "yday": {"w": 0, "l": 0, "units": 0.0, "be": 0.0}})
    at = AppTest.from_file("views/87_Records_Scoreboard.py", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    df = next(d.value for d in at.dataframe if "Overall" in d.value.columns)
    row = df[df["Category"] == "🏁 Official record"].iloc[0]
    assert row["Overall"] == "🔴 Losing" and round(row["Hit rate"], 3) == 0.531 and round(row["Needs to win"], 3) == 0.554
