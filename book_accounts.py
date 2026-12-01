"""
book_accounts.py -- the owner's sportsbook accounts (Dec 1, owner: industry item 4).

Professionals manage their "outs": which books will still take their action, for how much, and what each account has
earned. The owner keeps, per book (KEY): balance, the most it will take on a prop, whether it has limited him (and
when), and notes. Joined with the Bet Log: bets, profit, return and the closing-line record at each book, and the promo
bets (category BOOST). usable() is the list Best prices routes to when "Only books I can bet" is on: not limited, and
with money in it when a balance is entered.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

KEY = "books:accounts"
FIELDS = ("balance", "max_bet", "limited", "limited_on", "notes")


def load(get=None) -> Dict[str, Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return dict(get(KEY, None) or {})
    except Exception:                                           # noqa: BLE001
        return {}


def save_all(accounts: Dict[str, Dict], save=None, get=None, today: Optional[str] = None) -> bool:
    """Saves the accounts; an account whose numbers changed is stamped "updated" today (Dec 1: Options for you flags
    balances left alone for a week)."""
    if save is None or get is None:
        import model_store as MS
        save, get = save or MS.save_setting, get or MS.get_setting
    if today is None:
        from datetime import datetime
        import pytz
        today = datetime.now(pytz.timezone("US/Eastern")).date().isoformat()
    try:
        before = dict(get(KEY, None) or {})
    except Exception:                                           # noqa: BLE001
        before = {}
    clean = {}
    for k, v in (accounts or {}).items():
        if not k:
            continue
        c = {f: v.get(f) for f in FIELDS if v.get(f) not in (None, "")}
        old = before.get(k) or {}
        same = all(old.get(f) == c.get(f) for f in FIELDS)
        c["updated"] = old.get("updated") if same and old.get("updated") else today
        clean[k] = c
    return bool(save(KEY, clean))


def key_of(book: Optional[str]) -> str:
    """An Odds API book key from a key or a display name ("DraftKings" -> "draftkings")."""
    import odds_api as O
    b = O.canonical_book(book)
    if b in O.ALL_BOOKS:
        return b
    by_label = {str(v).lower(): k for k, v in O.ALL_BOOKS.items()}
    return by_label.get(str(book or "").strip().lower(), b)


def usable(accounts: Dict[str, Dict]) -> List[str]:
    out = []
    for k, v in (accounts or {}).items():
        if v.get("limited"):
            continue
        bal = v.get("balance")
        try:
            if bal is not None and float(bal) <= 0:
                continue
        except (TypeError, ValueError):
            pass
        out.append(k)
    return out


def per_book(bets: Iterable[Dict]) -> Dict[str, Dict]:
    """{book key: {"bets", "settled", "staked", "pnl", "roi", "clv_n", "beat", "promo_bets", "promo_pnl"}} from the Bet
    Log (single bets and parlay tickets; parlay legs are left out so a ticket counts once)."""
    import betlog as B
    rows = list(bets or [])
    headed = B.headed_tickets(rows)
    out: Dict[str, Dict] = {}
    for b in rows:
        if B.is_parlay_leg(b, headed):
            continue
        k = key_of(b.get("book")) or "unknown"
        a = out.setdefault(k, {"bets": 0, "settled": 0, "staked": 0.0, "pnl": 0.0, "clv_n": 0, "beat_n": 0,
                               "promo_bets": 0, "promo_pnl": 0.0})
        a["bets"] += 1
        pnl = B.bet_pnl(b)
        if pnl is not None:
            a["settled"] += 1
            a["staked"] += float(b.get("stake") or 0)
            a["pnl"] += pnl
        if str(b.get("category") or "").upper() == "BOOST":
            a["promo_bets"] += 1
            a["promo_pnl"] += pnl or 0.0
        c = B.clv_pct(b.get("entry_odds"), b.get("close_odds"))
        if c is not None:
            a["clv_n"] += 1
            a["beat_n"] += c > 0
    for a in out.values():
        a["roi"] = a["pnl"] / a["staked"] if a["staked"] else None
        a["beat"] = a["beat_n"] / a["clv_n"] if a["clv_n"] else None
    return out
