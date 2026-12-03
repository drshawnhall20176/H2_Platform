"""
alerts.py -- Discord alerts when something worth acting on appears (Nov 29, owner: "build 1-3 and 6").

The platform had no alerts of any kind; in this market the value is gone minutes after a price moves or a starter is
ruled out. Two alerts, each sent ONCE (the sent keys are kept in the model database), batched into one message a run:

  💲 Price edge   a sportsbook price ALERT_EV or more above the other books' fair price (ev_board.find), at one of the
                  major US books, MIN_BOOKS+ books behind the fair price, not a likely-stale price, game not started.
                  Read from the props offers the hourly board build saved (no Odds API credits); only offers saved in
                  the last FRESH_MIN minutes, so an alert never quotes an old price.
  🚑 Ruled out    a player newly listed out / doubtful on ESPN's injury report who has props posted today -- with the
                  teammates who gain the most when he sits (who_benefits.py), the minutes and shots that move first.
                  The first check of a day only notes who is already out (no flood of old news).

Runs inside the live-capture job (every 10 minutes, 11 AM-2 AM ET). Dec 3 (owner: the alerts were flooding the
channel): every batch is saved to the day's feed (FEED_KEY, shown on the 📡 Edge reports page) and goes to Discord only
when discord_plan allows "alerts" (it doesn't). The webhook then: DISCORD_ALERTS_WEBHOOK_URL, else DISCORD_WEBHOOK_URL.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

ALERT_EV = 0.04
MIN_BOOKS = 4
FRESH_MIN = 20
MAX_LINES = 8
SPORTS = ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB")
MAJOR_BOOKS = ("draftkings", "fanduel", "betmgm", "williamhill_us", "fanatics", "hardrockbet", "betrivers", "espnbet")
SENT_KIND = "alert_sent"
OUT_KEY = "alerts:out:{sport}:{day}"
FEED_KEY = "alerts:feed:{day}"
FEED_MAX = 200


def _fmt_price(p) -> str:
    try:
        return f"{int(float(p)):+d}"
    except (TypeError, ValueError):
        return "?"


def _started(r: Dict, now: datetime) -> bool:
    try:
        return datetime.fromisoformat(str(r.get("kickoff")).replace("Z", "+00:00")) <= now
    except (TypeError, ValueError):
        return False


def edge_alerts(sport: str, day: str, offers: List[Dict], now: datetime) -> List[Dict]:
    import ev_board as EV
    import sports
    names = {v: k for k, v in (getattr(sports.get(sport), "market_map", {}) or {}).items()}
    rows = EV.find(offers, sport, names, min_books=MIN_BOOKS, min_ev=ALERT_EV, books=MAJOR_BOOKS)
    return [r for r in rows if not r["stale"] and not _started(r, now)]


def edge_line(r: Dict) -> str:
    import odds_api as O
    return (f"• **{r['player']}** {r['side']} {r['line']:g} {r['market']} — {O.book_label(r['book'])} "
            f"**{_fmt_price(r['price'])}** (fair {_fmt_price(r['fair_price'])}, +{r['ev']:.0%} edge, "
            f"{r['n_books']} books) · {r.get('game') or ''}")


def newly_out(sport: str, day: str, entries: List[Dict], posted: set, get=None, put=None) -> List[Dict]:
    """Players listed out now who weren't at the last check, and who have props posted today. The first check of a
    day only records the list."""
    import injury_check as IC
    if get is None or put is None:
        import model_store as MS
        get, put = get or MS.get_setting, put or MS.save_setting
    k = OUT_KEY.format(sport=sport, day=day)
    prev = get(k, None)
    now_out = {IC._norm(e["name"]): e for e in entries or [] if e.get("status") == "out"}
    put(k, sorted(now_out))
    if prev is None:
        return []
    return [e for n, e in now_out.items() if n not in set(prev) and n in posted]


def out_line(sport: str, e: Dict, gainers: List[Dict]) -> str:
    s = f"• **{e['name']}** ({e.get('abbr') or e.get('team') or sport}) — {e.get('label') or 'out'}"
    if gainers:
        s += " · gains when he sits: " + ", ".join(
            f"{g['player']} ({g['what']})" for g in gainers[:3])
    return s


def save_feed(day: str, text: str, edges: int = 0, outs: int = 0, get=None, put=None,
              now: Optional[datetime] = None) -> None:
    """Adds one batch to the day's feed (newest last, capped at FEED_MAX)."""
    if get is None or put is None:
        import model_store as MS
        get, put = get or MS.get_setting, put or MS.save_setting
    k = FEED_KEY.format(day=day)
    feed = list(get(k, None) or [])
    feed.append({"ts": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"), "text": text,
                 "edges": edges, "outs": outs})
    put(k, feed[-FEED_MAX:])


def feed(day: str, get=None) -> list:
    if get is None:
        import model_store as MS
        get = MS.get_setting
    return list(get(FEED_KEY.format(day=day), None) or [])


def _send(text: str, post: Optional[Callable] = None) -> str:
    import discord_plan as DP
    if not DP.allowed("alerts"):
        return "saved"
    hook = os.environ.get("DISCORD_ALERTS_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK_URL")
    if not hook:
        print("[ALERT, not sent: no webhook]\n" + text)
        return "printed"
    import analyst_tools as AT
    AT.post_to_discord(hook, text, post=post)
    return "sent"


def run(day: str, now: Optional[datetime] = None, offers_for: Optional[Callable] = None,
        entries_for: Optional[Callable] = None, gainers_for: Optional[Callable] = None,
        claim: Optional[Callable] = None, get=None, put=None, post=None, sports_=SPORTS) -> Dict:
    """One check. Returns {"edges": n, "outs": n, "sent": "sent" | "printed" | None}."""
    import best_bets_data as BBD
    import ev_board as EV
    import injury_check as IC
    import sports
    now = now or datetime.now(timezone.utc)
    offers_for = offers_for or (lambda sp: BBD.saved_offers(sp, day, max_age_min=FRESH_MIN) or [])
    entries_for = entries_for or (lambda sp: IC.parse(IC._get_json(sp)))   # fresh each check, not the 5-minute cache
    if gainers_for is None:
        def gainers_for(sp, e):
            try:
                import who_benefits as WB
                return WB.for_absence(sp, e["name"], e.get("abbr") or e.get("team"))
            except Exception:                                   # noqa: BLE001
                return []
    if claim is None:
        import model_store as MS
        claim = lambda items: MS.add_blobs_once(SENT_KIND, items)   # noqa: E731 -- returns how many were new
    edges, outs = [], []
    for sp in sports_:
        try:
            if not sports.in_season(sp):
                continue
            offers = offers_for(sp)
            for r in edge_alerts(sp, day, offers, now):
                k = f"{day}|edge|{EV.key(day, r)}"
                if claim({k: "1"}):
                    edges.append((sp, r))
            posted = {IC._norm(o.get("player")) for o in offers or [] if o.get("player")}
            for e in newly_out(sp, day, entries_for(sp), posted, get, put):
                k = f"{day}|out|{sp}|{IC._norm(e['name'])}"
                if claim({k: "1"}):
                    outs.append((sp, e, gainers_for(sp, e)))
        except Exception as exc:                                # noqa: BLE001 -- one sport never stops the rest
            print(f"alerts {sp}: {type(exc).__name__}: {exc}")
    if not edges and not outs:
        return {"edges": 0, "outs": 0, "sent": None}
    parts = []
    for sp in sports_:
        mine = sorted([r for s, r in edges if s == sp], key=lambda r: -r["ev"])
        if mine:
            parts.append(f"💲 **{sp} price edges** — the books' fair price says these pay too much")
            parts += [edge_line(r) for r in mine[:MAX_LINES]]
            if len(mine) > MAX_LINES:
                parts.append(f"…and {len(mine) - MAX_LINES} more on the Best prices page")
        gone = [(e, g) for s, e, g in outs if s == sp]
        if gone:
            parts.append(f"🚑 **{sp} ruled out**")
            parts += [out_line(sp, e, g) for e, g in gone[:MAX_LINES]]
    parts.append("_Prices move fast — check yours before betting. Small, equal stakes; edges pay over many bets._")
    try:
        save_feed(day, "\n".join(parts), len(edges), len(outs), get, put, now)
    except Exception as exc:                                    # noqa: BLE001
        print(f"alerts: couldn't save the feed ({exc})")
    sent = None
    try:
        sent = _send("\n".join(parts), post)
    except Exception as exc:                                    # noqa: BLE001
        print(f"alerts: couldn't send ({exc})")
    return {"edges": len(edges), "outs": len(outs), "sent": sent}
