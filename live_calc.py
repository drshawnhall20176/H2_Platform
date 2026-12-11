"""live_calc.py -- Dec 11 (owner: "the issue still remains how to check leagues that are not supported ... lets do it").

The Live Games page reads in-progress games from data feeds. Leagues with no feed (Turkey, Bulgaria, Slovenia women,
Algeria ...) get nothing there. This is the same live math (live_model.project: the pre-game line plus the score so
far, with the rest of the game played at the pre-game rate) run on numbers the owner types in: the pre-game spread
and total, the score, the period and the clock, and optionally the books' live lines. It gives the projected final,
the fair live spread / total, the win chance and, for each live line typed in, the model's chance and edge.

Why the pre-game line is required: the live edge is the market over-reacting to a run, and that can only be measured
against where the game started. Without it there is nothing independent to say -- stretching the current scoring pace
over the game (what outside write-ups do) leans Under almost every time and was tested worse (live_model.PACE_K).

These leagues aren't backtested, so everything here is TRACKING: owner-only, and logged bets are tagged "live-calc"
so their record can be judged before members ever see the tool. The page is views/90_Live_Calculator.py.
"""
from __future__ import annotations

from typing import Dict, List, Optional

import live_model as LM

# the game format -> live_model's league config (periods x minutes, spread / total noise)
FORMATS = {"FIBA / Europe / women's (4 × 10 min)": "FIBA", "NBA (4 × 12 min)": "NBA",
           "College men (2 × 20 min)": "NCAAMB"}
TAG = "live-calc"


def clock_minutes(text: str) -> Optional[float]:
    """'6:22' -> 6.367 minutes left in the period; '45' -> 45 seconds; None when it can't be read."""
    t = str(text or "").strip()
    try:
        if ":" in t:
            m, s = t.split(":", 1)
            return int(m or 0) + float(s or 0) / 60
        return float(t) / 60 if t else None
    except ValueError:
        return None


def read(fmt: str, pre_home_spread: float, pre_total: float, away: float, home: float, period: int,
         clock_left: float) -> Dict:
    """live_model.project from typed numbers. pre_home_spread is the home side's pre-game line (-7.5 = home favored by
    7.5); live_model wants the margin home minus away, so it's the spread's negative."""
    return LM.project(FORMATS.get(fmt, fmt), -float(pre_home_spread), float(pre_total), float(home), float(away),
                      int(period), float(clock_left))


def headline(rd: Dict, home: str, away: str) -> Dict:
    """Projected final, fair live spread (home side), fair live total and win chance, for the tiles."""
    fh, fa = (rd["total"] + rd["margin"]) / 2, (rd["total"] - rd["margin"]) / 2
    return {"home_final": fh, "away_final": fa, "fair_spread": LM.fair_spread(rd), "fair_total": LM.fair_total(rd),
            "win_home": rd["win_home"], "leader": home if rd["win_home"] >= 0.5 else away,
            "minutes_left": rd["minutes_left"]}


def _valid(price) -> bool:
    try:
        return price is not None and abs(float(price)) >= 100
    except (TypeError, ValueError):
        return False


def bets(rd: Dict, home: str, away: str, home_spread: Optional[float] = None, home_spread_price=None,
         away_spread_price=None, total: Optional[float] = None, over_price=None, under_price=None,
         home_ml=None, away_ml=None, min_edge: Optional[float] = None) -> List[Dict]:
    """Every live line typed in, both sides, with the model's chance and edge per $1. 🟢 Worth a look at the Live
    Games page's bar (live_signals.MIN_EDGE); the rest Pass. Sorted best edge first."""
    if min_edge is None:
        try:
            import live_signals as LS
            min_edge = LS.MIN_EDGE
        except Exception:                                       # noqa: BLE001
            min_edge = 0.05
    out = []

    def add(market, side, team, line, price, chance, label):
        if not _valid(price):
            return
        e = LM.edge(chance, float(price))
        out.append({"market": market, "side": side, "team": team, "line": line, "price": float(price),
                    "chance": chance, "edge": e, "bet": label,
                    "signal": "🟢 Worth a look" if e is not None and e >= min_edge else "🔴 Pass"})

    if home_spread is not None:
        hs = float(home_spread)
        p = LM.cover_chance(rd, hs, "home")
        add("Spread", "home", home, hs, home_spread_price, p, f"{home} {hs:+g}")
        add("Spread", "away", away, -hs, away_spread_price, 1 - p, f"{away} {-hs:+g}")
    if total is not None:
        t = float(total)
        p = LM.over_chance(rd, t)
        add("Total", "over", None, t, over_price, p, f"Over {t:g}")
        add("Total", "under", None, t, under_price, 1 - p, f"Under {t:g}")
    add("Moneyline", "home", home, None, home_ml, rd["win_home"], f"{home} to win")
    add("Moneyline", "away", away, None, away_ml, 1 - rd["win_home"], f"{away} to win")
    return sorted(out, key=lambda b: -(b["edge"] if b["edge"] is not None else -9))


def gap_warning(h: Dict, home_spread: Optional[float], total: Optional[float]) -> Optional[str]:
    """A typed pre-game line with the wrong sign, or a stale score, shows up as a huge gap to the books' live line."""
    msgs = []
    if home_spread is not None and abs(h["fair_spread"] - float(home_spread)) >= 10:
        msgs.append(f"the fair live spread ({h['fair_spread']:+g}) is {abs(h['fair_spread'] - float(home_spread)):.0f} "
                    "points from the book's")
    if total is not None and abs(h["fair_total"] - float(total)) >= 15:
        msgs.append(f"the fair live total ({h['fair_total']:g}) is {abs(h['fair_total'] - float(total)):.0f} points "
                    "from the book's")
    if not msgs:
        return None
    return ("Check what you typed: " + " and ".join(msgs) + ". A gap that big is usually a typo — the pre-game "
            "spread's sign (minus = the home team was favored), the home and away scores swapped, or the clock — "
            "not an edge.")


def bet_fields(b: Dict, home: str, away: str, day: str, stake: float, real: bool, book: str, fmt: str,
               state: str) -> Dict:
    """Bet Log fields for one live-calculator bet (same shape as a Game Lab bet: intl_picks.bet_fields). Settled by
    hand in the Bet Log -- these leagues have no feed to grade from."""
    import betlog as B
    return {"slate_date": day, "sport": "INTL", "game": f"{away} @ {home}",
            "player": b["team"] or "Game total", "market": b["market"],
            "side": b["team"] or str(b["side"]).title(), "line": b["line"], "entry_odds": float(b["price"]),
            "entry_odds_source": "manual", "model_prob": round(float(b["chance"]), 4), "stake": float(stake),
            "is_real_bet": bool(real), "book": book, "category": B.default_category("INTL", from_model=True),
            "notes": f"{TAG}:{FORMATS.get(fmt, fmt)} · {state}"}


# --------------------------------------------------------------------------- five games, pre-loaded (Dec 11)
# Owner: "right now I am only able to live calculate 1 game at a time ... could we have the ability to populate at least
# 5 games? that way we can preload the game data". Each game's pre-game half (format, teams, pre-game spread / total) is
# saved as it's typed, so a slate loaded before tip-off survives a reload or the Office locking; the live half (score,
# clock, live lines) changes every minute and stays on the page. A new day starts empty.
SLOTS = 5
PRE_FIELDS = ("fmt", "away", "home", "pre_spread", "pre_total")
SLOTS_KEY = "live_calc:slots"


def load_slots(day: str, get=None) -> Dict[str, Dict]:
    """{"0": {fmt, away, home, pre_spread, pre_total}, ...} saved for `day`; {} on another day or on any error."""
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        rec = get(SLOTS_KEY, None) or {}
    except Exception:                                           # noqa: BLE001 -- the page works without it
        return {}
    return dict(rec.get("slots") or {}) if rec.get("day") == day else {}


def save_slot(day: str, i: int, data: Optional[Dict], get=None, save=None) -> None:
    """Saves one game's pre-game half (None clears it). Other games saved today are kept."""
    try:
        import model_store as MS
        slots = load_slots(day, get)
        clean = {k: (data or {}).get(k) for k in PRE_FIELDS}
        if data is None or not any(v not in (None, "") for k, v in clean.items() if k != "fmt"):
            slots.pop(str(i), None)
        else:
            slots[str(i)] = clean
        (save or MS.save_setting)(SLOTS_KEY, {"day": day, "slots": slots})
    except Exception:                                           # noqa: BLE001
        pass


def tab_label(i: int, away: Optional[str], home: Optional[str]) -> str:
    return f"{i + 1} · {away} @ {home}" if away and home else f"Game {i + 1}"
