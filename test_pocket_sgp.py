"""Dec 1 (owner's $2 Panthers-Bucs same-game parlay): the long-shot finder -- singles and same-game parlays from every
player's alt ladder."""
from datetime import date


def rung(player, team, market, n, price, chance, ev=None, tested=False, proj=None, main=None, flags=""):
    dec = 1 + (price / 100 if price > 0 else 100 / -price)
    return {"Player": player, "Team": team, "Market": market, "Bet": f"{n:g}+ {market}", "Price": float(price),
            "Honest chance": chance, "Book says": 1 / dec, "EV per $1": ev if ev is not None else chance * dec - 1,
            "Projection": proj if proj is not None else n * 0.8, "Main line": main if main is not None else n * 0.8,
            "Flags": flags, "tested": tested, "sport": "NFL", "game": "Carolina Panthers @ Tampa Bay Buccaneers",
            "time": "8:15 PM", "pick": f"{player} {n:g}+ {market}", "player": player, "market": market,
            "side": "Over", "line": n - 0.5, "_n": n}


ROWS = [
    rung("Bucky Irving", "TB", "Rush Yards", 160, 1400, 0.09, tested=True, proj=95, main=90),      # value anchor
    rung("Bucky Irving", "TB", "Anytime TD", 2, 450, 0.21, proj=0.8, main=0.5),                    # value, TD market
    rung("Bryce Young", "CAR", "Pass Yards", 270, 300, 0.22, ev=-0.10, proj=230, main=225),       # not value
    rung("Chuba Hubbard", "CAR", "Rush Yards", 70, -150, 0.64, proj=72, main=68),                  # support
    rung("Rico Dowdle", "CAR", "Rush Yards", 40, -200, 0.70, proj=45, main=44),                   # same team + market
    rung("Baker Mayfield", "TB", "Rush Yards", 20, -120, 0.58, proj=22, main=19.5),                # support
    rung("Mike Evans", "TB", "Receiving Yards", 60, -130, 0.62, proj=64, main=59.5,
         flags="questionable tonight — check news"),                                               # flagged: never
]


def test_same_game_parlay_is_built_like_his_ticket():
    import pocket_sgp as PS
    t = PS.parlay(ROWS)
    picks = [x["pick"] for x in t["legs"]]
    assert t["legs"][0]["role"] == "anchor" and t["legs"][0]["pick"] == "Bucky Irving 160+ Rush Yards"  # tested first
    assert "Bucky Irving 2+ Anytime TD" in picks                       # same player, yards + a TD leg: allowed
    assert "Baker Mayfield 20+ Rush Yards" in picks                    # a QB's scrambles beside the lead back: fine
    assert ("Chuba Hubbard 70+ Rush Yards" in picks) != ("Rico Dowdle 40+ Rush Yards" in picks)   # two backs: one
    assert not any("Evans" in p for p in picks)                        # flagged
    assert PS.MIN_LEGS <= len(t["legs"]) <= PS.MAX_LEGS
    p = 1.0
    for x in t["legs"]:
        p *= x["Honest chance"]
    assert abs(t["model_p"] - p) < 1e-9 and t["fair_american"] > 1000 and t["american"] > 0
    assert t["story"].startswith("Built on Bucky Irving 160+ Rush Yards")


def test_no_anchor_or_too_few_legs_means_no_ticket():
    import pocket_sgp as PS
    assert PS.parlay([r for r in ROWS if r["Price"] < 250]) is None
    assert PS.parlay(ROWS[:1]) is None


def test_singles_value_only_one_per_player():
    import pocket_sgp as PS
    s = PS.singles(ROWS)
    assert [r["pick"] for r in s] == ["Bucky Irving 160+ Rush Yards"]          # +200 or longer, worth it, once each
    assert PS.log_item(s[0])["line"] == 159.5 and PS.log_item(s[0])["notes_extra"] == "long-shot-finder"


def test_first_sighting_grading_and_record():
    import pocket_sgp as PS
    store = {}
    get = lambda k, d=None: store.get(k, d)
    put = lambda k, v: store.__setitem__(k, v) or True
    b1 = PS.board(ROWS)
    store[PS.KEY.format(sport="NFL", date="2026-11-30")] = PS.merge({}, b1, "t1")
    later = PS.merge(PS.load("NFL", "2026-11-30", get), {"singles": [dict(b1["singles"][0], Price=900.0)],
                                                         "parlays": [dict(b1["parlays"][0], american=1)]}, "t2")
    assert later["singles"][0]["Price"] == 1400.0 and later["parlays"][0]["american"] != 1      # first sighting kept

    def grader(rows):
        return [dict(r, Hit="❌" if r.get("Market") == "Rush Yards" and r.get("Player") == "Bucky Irving" else "✅")
                for r in rows]
    g = PS.grade("NFL", "2026-11-30", get=get, put=put, grader=grader)
    assert g["graded"] and g["parlays"][0]["result"] == "loss" and g["parlays"][0]["missed"] == 1
    rec = PS.record([g])
    assert rec["p_n"] == 1 and rec["p_near"] == 1 and rec["s_n"] == 1 and rec["s_units"] == -1


def test_scan_saves_ladder_and_board(monkeypatch):
    import long_shots_scan as LSS
    import pocket_sgp as PS
    store = {}
    monkeypatch.setattr(LSS, "recheck", lambda saved, sport, status=None: saved)
    out = PS.save_ladder_and_board("NFL", "2026-12-01", ROWS, "t", get=lambda k, d=None: store.get(k, d),
                                   put=lambda k, v: store.__setitem__(k, v) or True)
    assert out["rungs"] == len(ROWS) and out["parlays"] == 1 and out["singles"] == 1
    assert len(store[LSS.LADDER_KEY.format(sport="NFL", date="2026-12-01")]["rows"]) == len(ROWS)
    assert PS.ladder("NFL", "2026-12-01", get=lambda k, d=None: store.get(k, d))
