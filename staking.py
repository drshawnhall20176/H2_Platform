"""
staking.py -- how much to bet (Nov 30, owner: capper item 2, "a '1 unit' label doesn't tell a capper how much to risk").

Quarter Kelly on the chance the platform trusts (the earned chance, or the fair chance for a price edge): full Kelly
stakes (b*p - q) / b of the bankroll, where b is the net payout per $1 and q = 1 - p; a quarter of that keeps the
swings survivable when the chance is a few points off (Kelly overbets fast when p is too high -- and the Nov 30 audit
found the shown chances ran 2-12 points high before the shown-pick correction). In units of 1% of the bankroll,
rounded to a quarter unit, capped at MAX_UNITS; 0 = no bet at this price.
"""
from __future__ import annotations

from typing import Optional

FRACTION = 0.25
MAX_UNITS = 2.0
STEP = 0.25


def payout(price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return a / 100 if a > 0 else 100 / -a


def kelly(p, price) -> Optional[float]:
    """Full-Kelly share of the bankroll (can be negative: the price is too short)."""
    b = payout(price)
    try:
        p = float(p)
    except (TypeError, ValueError):
        return None
    if b is None or not 0 < p < 1:
        return None
    return (b * p - (1 - p)) / b


def units(p, price, fraction: float = FRACTION, cap: float = MAX_UNITS) -> Optional[float]:
    """Suggested stake in units (1 unit = 1% of the bankroll): quarter Kelly, to the nearest quarter unit."""
    k = kelly(p, price)
    if k is None:
        return None
    u = max(0.0, k * fraction * 100)
    u = min(cap, round(u / STEP) * STEP)
    return u


def text(p, price) -> str:
    u = units(p, price)
    if u is None:
        return ""
    if u <= 0:
        return "Stake: none at this price"
    return f"Stake: {u:g} unit{'s' if u != 1 else ''} (quarter Kelly — 1 unit = 1% of your bankroll)"
