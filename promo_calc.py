"""
promo_calc.py -- what a promotion is worth (Nov 30, owner: capper item 6; the night's $2 FanDuel bonus bet and the
Pick6 "30% NBA winnings boost" were worked out by hand).

  * Profit boost: the boost multiplies the winnings (not the stake). EV per $1 = p * (b * (1 + boost)) - (1 - p),
    b = net payout per $1 at the original price.
  * Bonus bet (stake not returned): it pays only the winnings, so its cash value is p * b * stake -- longer prices
    keep more of it (the vig on the stake you never get back costs nothing). Conversion = value / stake.
  * Pick'em boost: an entry that pays `mult` x on a perfect card, boosted on the winnings by `boost`: each pick needs
    (1 / (1 + (mult - 1)(1 + boost)))^(1/n) to break even.
p is the chance the bet wins -- the fair (no-vig) chance from the books, or the platform's earned chance.
"""
from __future__ import annotations

from typing import Optional


def net(price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return a / 100 if a > 0 else 100 / -a


def boosted_price(price, boost: float) -> Optional[int]:
    """The American price after a profit boost (e.g. +150 with a 30% boost -> +195)."""
    b = net(price)
    if b is None:
        return None
    nb = b * (1 + boost)
    return int(round(nb * 100)) if nb >= 1 else int(round(-100 / nb))


def boost_ev(p: float, price, boost: float) -> Optional[float]:
    b = net(price)
    if b is None or not 0 < p < 1:
        return None
    return p * b * (1 + boost) - (1 - p)


def bonus_value(p: float, price, stake: float = 1.0) -> Optional[float]:
    """Cash value of a bonus bet of `stake` at `price` with win chance p (stake not returned)."""
    b = net(price)
    if b is None or not 0 < p < 1:
        return None
    return p * b * stake


def fair_chance(price, hold: float = 0.045) -> Optional[float]:
    """A rough fair chance from one price, taking out a typical hold (when no two-way market is at hand)."""
    b = net(price)
    if b is None:
        return None
    return (1 / (1 + b)) / (1 + hold)


def pickem_needed(mult: float, n: int, boost: float = 0.0) -> Optional[float]:
    if not mult or mult <= 1 or n < 1:
        return None
    payout = 1 + (mult - 1) * (1 + boost)
    return (1 / payout) ** (1 / n)
