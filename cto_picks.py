"""
🧠 CTO Picks (Dec 7, owner: "On the owners site only have a tab called CTO picks where you and I can track your picks and
track over time (adds a fun element and make you have skin in the game)"). Owner Office only.

A CTO pick is a Bet Log ticket or single whose ticket name or notes start with "CTO" -- logged through the Bet Log like
any other bet, so the existing grader settles it. Paper picks (is_real_bet off) count toward the CTO's record too;
the money columns show what was actually staked.
"""
from typing import Dict, List, Optional

import betlog as BL

TAG = "CTO"
SINCE = "2026-12-06"          # the page counts from here


def is_cto(b: Dict) -> bool:
    t = str(b.get("ticket") or "").strip()
    n = str(b.get("notes") or "").strip()
    return t.upper().startswith(TAG) or n.upper().startswith(TAG)


def _day(b: Dict) -> str:
    return str(b.get("slate_date") or b.get("ts_placed") or "")[:10]


def _res(b: Dict) -> str:
    return BL._result(b)


def split(bets: List[Dict]) -> Dict[str, List[Dict]]:
    """{"cto": the CTO's money rows, "owner": the owner's other money rows since SINCE} -- headers and singles only
    (a parlay's legs carry no money)."""
    rows = [b for b in BL.money_bets(bets) if _day(b) >= SINCE]
    return {"cto": [b for b in rows if is_cto(b)], "owner": [b for b in rows if not is_cto(b)]}


def tally(rows: List[Dict], day: Optional[str] = None) -> Dict:
    """{w, l, p, open, staked, pnl, roi, n} -- one row per ticket or single. A Flex entry that paid back part of its
    stake still counts as a loss in W-L; its money is what it paid."""
    xs = [b for b in rows if day is None or _day(b) == day]
    w = sum(_res(b) == "win" for b in xs)
    l = sum(_res(b) == "loss" for b in xs)
    p = sum(_res(b) in ("push", "void") for b in xs)
    settled = [b for b in xs if _res(b)]
    pnl = sum(BL.bet_pnl(b) or 0.0 for b in settled)
    staked = sum(float(b.get("stake") or 0.0) for b in settled)
    return {"w": w, "l": l, "p": p, "open": len(xs) - len(settled), "n": len(xs), "staked": staked,
            "pnl": round(pnl, 2), "roi": (pnl / staked) if staked else None, "units": None}


def legs_of(bets: List[Dict], ticket: str) -> List[Dict]:
    return [b for b in BL.group_tickets(bets).get(ticket, []) if not BL.is_parlay_header(b)]


def leg_record(bets: List[Dict], rows: List[Dict]) -> Dict:
    """Every leg of the CTO's tickets, plus his singles, as picks: {w, l, p, open}. How often the reads were right,
    whatever the tickets paid."""
    picks: List[Dict] = []
    for b in rows:
        if BL.is_parlay_header(b):
            picks += legs_of(bets, BL._ticket(b))
        else:
            picks.append(b)
    return {"w": sum(_res(b) == "win" for b in picks), "l": sum(_res(b) == "loss" for b in picks),
            "p": sum(_res(b) in ("push", "void") for b in picks), "open": sum(not _res(b) for b in picks),
            "n": len(picks)}
