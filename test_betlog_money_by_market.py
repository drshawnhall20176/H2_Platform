import betlog as B


def _b(market, stake, odds, result):
    return {"market": market, "stake": stake, "entry_odds": odds, "result": result, "is_real_bet": True}


def test_money_by_market_sorts_by_profit_and_adds_a_total():
    bets = [_b("Points", 10, -300, "win"), _b("Points", 10, -300, "win"), _b("Points", 10, -300, "loss"),
            _b("Assists", 10, 150, "win")]
    rows = B.money_by_market(bets)
    assert [r["market"] for r in rows] == ["Assists", "Points", "All markets"]
    pts = rows[1]
    assert pts["wins"] == 2 and pts["losses"] == 1 and pts["profit"] < 0     # 67% hit rate, still lost money
    assert rows[-1]["settled"] == 4


def test_money_by_market_empty():
    assert B.money_by_market([]) == []
