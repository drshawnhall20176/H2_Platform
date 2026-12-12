"""
official.py -- the official card and its baseline record (Dec 2, owner: "I need a baseline for use today that we can
begin to measure against ... a believable baseline that we can track a real P/L and ROI off of beginning with 11am
NCAA MB games. Once we get to this point we can snap the baseline and archive prior performance as historical record").

What makes it believable:
  * ONE list: every pick the site presents as a bet with a stake -- Today's 🛡️ Core and 💲 Value lanes when their lane
    stakes them, and every pick'em line that clears the one pick'em bar (pick_gate.pickem_bar: 60% and break-even) on
    any app's board. Nothing else counts, and nothing is left out because it lost.
  * Captured the FIRST time it is shown, before its game starts, at the price and book (or app) shown then
    (pick_ledger, kind "official": first sighting wins, never overwritten, nothing added after the start).
  * A fixed stake per pick: Core 1 unit, Value ½ unit, pick'em 1 unit.
  * Graded from the final box scores by the nightly ledger job; a player who doesn't play is a void.
  * Pick'em legs have no price of their own: each is scored at the price that makes the app's 3-pick power entry break
    even (Pick6 5x -> each leg needs 58.5% -> -141; PrizePicks / Underdog 6x -> 55.0% -> -122). The page says so.
  * Starts with the first game at or after BASELINE (11:00 AM ET, Dec 2). Everything before it is the archive
    (archive()), frozen the first time it is read.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence

KIND = "official"
BASELINE = datetime(2026, 12, 2, 16, 0, tzinfo=timezone.utc)          # 11:00 AM ET, Dec 2
BASELINE_DAY = "2026-12-02"
SPORTS = ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")
STAKE = {"core": 1.0, "value": 0.5, "pickem": 1.0}
UNIT_DOLLARS = 100
ENTRY_N = 3                                                     # pick'em legs are scored against a 3-pick power entry
ARCHIVE_KEY = "OFFICIAL:archive"
ARCHIVE_FROM, ARCHIVE_TO = "2026-11-21", "2026-12-01"
CAPTURE_EVERY = 120                                             # seconds between captures in one process
_last = {"t": 0.0}


def _f(x) -> Optional[float]:
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def leg_price(app: str) -> Optional[int]:
    """The price a pick'em leg is scored at: the one that breaks the app's 3-pick power entry even."""
    import pickem as PK
    import props_engine as PE
    mult = ((PK.APPS.get(app) or {}).get("power") or {}).get(ENTRY_N)
    return PE.american(PK.breakeven(mult, ENTRY_N)) if mult else None


def kickoff(day: str, r: Dict) -> Optional[datetime]:
    if r.get("kickoff"):
        try:
            k = datetime.fromisoformat(str(r["kickoff"]).replace("Z", "+00:00"))
            return k if k.tzinfo else k.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    import pick_ledger as PL
    return PL.kick(day, r.get("time"))


def eligible(day: str, r: Dict, now: datetime) -> bool:
    """Shown before its start, and starting at or after the baseline."""
    k = kickoff(day, r)
    return k is not None and k >= BASELINE and now < k


def _book_row(r: Dict, lane: str) -> Dict:
    pick = r.get("pick") or f"{r.get('player')} {r.get('market')} {r.get('side')} {r.get('line')}"
    return dict(r, pick=pick, lane=lane, stake=STAKE[lane], kind=KIND)


def _pickem_row(x: Dict, app: str) -> Optional[Dict]:
    side = {"More": "Over", "Less": "Under"}.get(x.get("side"), x.get("side"))
    price = leg_price(app)
    if side not in ("Over", "Under") or price is None or x.get("app_line") is None:
        return None
    line = float(x["app_line"])
    return {"sport": x.get("sport"), "player": x.get("player"), "pid": x.get("pid"), "market": x.get("market"),
            "side": side, "line": line, "price": price, "book": app, "app": app, "pickem_only": True,
            "chance": x.get("chance"), "game": x.get("game"), "kickoff": x.get("kickoff"), "time": x.get("time"),
            "pick": f"{x.get('player')} {x.get('market')} {side} {line:g} ({app})",
            "lane": "pickem", "stake": STAKE["pickem"], "kind": KIND}


def capture(day: str, core: Sequence[Dict] = (), value: Sequence[Dict] = (), pickem: Dict[str, Sequence[Dict]] = None,
            now: Optional[datetime] = None, add: Optional[Callable] = None) -> int:
    """Adds today's official picks to the ledger (first sighting wins). Returns how many were new."""
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    add = add or PL.add
    rows: List[Dict] = [_book_row(r, "core") for r in core or ()] + [_book_row(r, "value") for r in value or ()]
    for app, legs in (pickem or {}).items():
        rows += [x for x in (_pickem_row(leg, app) for leg in legs or ()) if x]
    by: Dict[str, List[Dict]] = {}
    for r in rows:
        if r.get("sport") in SPORTS and eligible(day, r, now):
            by.setdefault(r["sport"], []).append(r)
    import tracking_gate as TG                                  # Dec 12 (owner): a paused league is tracked, not counted
    return sum(add(TG.TRACK_KIND if TG.is_tracking(sp) else KIND, sp, day,
                   [dict(r, kind=TG.TRACK_KIND) for r in rs] if TG.is_tracking(sp) else rs, now)
               for sp, rs in by.items())


def capture_today(day: str, rows: Sequence[Dict], today_ev: Sequence[Dict], core_rec: Dict, value_rec: Dict,
                  parse_time: Optional[Callable] = None, now: Optional[datetime] = None, force: bool = False) -> int:
    """Today's page calls this on every render (every visitor and the keep-warm bot): what the lanes stake and every
    pick'em line clearing the bar -- for every sport and app, whatever this visitor has filtered. Never raises."""
    if not force and time.time() - _last["t"] < CAPTURE_EVERY:
        return 0
    _last["t"] = time.time()
    try:
        import customer_today as CT
        import lanes as LA
        import pick_ledger as PL
        import pickem as PK
        import pickem_slip as PKS
        import staking as SK
        now = now or datetime.now(timezone.utc)
        core = [r for r in LA.core_picks(rows, started=lambda r: PL.started(day, r, now))
                if LA.stake_for("core", core_rec, SK.units(r.get("earned") or r.get("chance"), r.get("price")))]
        value = [dict(r, pick=f"{r.get('player')} {r.get('market')} {r.get('side')} {r.get('line')}")
                 for r in today_ev or [] if not PL.started(day, {"kickoff": r.get("kickoff")}, now)
                 and LA.stake_for("value", value_rec, SK.units(r.get("fair"), r.get("price")))]
        pk = {}
        for app, cfg in PK.APPS.items():
            mult = (cfg.get("power") or {}).get(ENTRY_N)
            if not mult:
                continue
            latest = (PKS.board(app, day) or {}).get("latest") or []
            pk[app] = CT.pickem_edges(latest, PK.breakeven(mult, ENTRY_N), now=now, parse_time=parse_time, n=500,
                                      one_per_game=False)
        n = capture(day, core, value, pk, now)
        try:                                                    # Dec 3: the 📣 Discord picks grow from the record
            import discord_picks as DP
            DP.capture_today(day, now)
        except Exception:                                       # noqa: BLE001
            pass
        return n
    except Exception:                                           # noqa: BLE001 -- the record never costs a page
        return 0


# --------------------------------------------------------------------------- the record
def pnl(r: Dict) -> Optional[float]:
    """Units won or lost at the pick's stake and price; None while ungraded, 0 for a push or void."""
    res = r.get("result")
    stake = _f(r.get("stake")) or 1.0
    if res in ("push", "void"):
        return 0.0
    if res not in ("win", "loss"):
        return None
    import props_engine as PE
    d = PE.decimal(r.get("price"))
    if not d:
        return None
    return stake * (d - 1) if res == "win" else -stake


def rows_between(start: str, end: str, get=None) -> List[Dict]:
    import pick_ledger as PL
    out = []
    d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
    while d0 <= d1:
        ds = d0.isoformat()
        for sp in SPORTS:
            for r in PL.rows(KIND, sp, ds, get):
                out.append(dict(r, _day=ds, sport=r.get("sport") or sp))
        d0 += timedelta(days=1)
    return out


def summarize(rows: Iterable[Dict]) -> Dict:
    """{"n", "w", "l", "p", "void", "open", "staked", "units", "roi", "dollars", "by": {group: {...}}, "daily"}."""
    rows = list(rows)

    def agg(rs):
        w = sum(r.get("result") == "win" for r in rs)
        l_ = sum(r.get("result") == "loss" for r in rs)
        p = sum(r.get("result") == "push" for r in rs)
        v = sum(r.get("result") == "void" for r in rs)
        settled = [r for r in rs if r.get("result") in ("win", "loss") and pnl(r) is not None]
        staked = sum(_f(r.get("stake")) or 1.0 for r in settled)
        units = sum(pnl(r) for r in settled)
        return {"n": len(rs), "w": w, "l": l_, "p": p, "void": v, "open": len(rs) - w - l_ - p - v,
                "staked": staked, "units": units, "roi": units / staked if staked else None,
                "dollars": units * UNIT_DOLLARS}
    out = agg(rows)
    by: Dict[str, Dict] = {}
    for key in ("lane", "sport"):
        for g in sorted({str(r.get(key) or "?") for r in rows}):
            by[f"{key}:{g}"] = agg([r for r in rows if str(r.get(key) or "?") == g])
    daily, cum = [], 0.0
    for d in sorted({r["_day"] for r in rows if r.get("_day")}):
        u = sum(pnl(r) or 0.0 for r in rows if r.get("_day") == d)
        cum += u
        daily.append({"day": d, "units": u, "cumulative": cum})
    return dict(out, by=by, daily=daily)


def record(today: Optional[str] = None, get=None) -> Dict:
    """The baseline record: every official pick from BASELINE_DAY to today."""
    import props_engine as PE
    end = today or PE._et_today()
    rows = rows_between(BASELINE_DAY, end, get)
    return dict(summarize(rows), rows=rows)


# --------------------------------------------------------------------------- the archive (before the baseline)
def build_archive(get=None) -> Dict:
    """What the site's own records said for ARCHIVE_FROM..ARCHIVE_TO: the 💰 props and game-line ledgers and the
    strongest-picks list (pick_ledger.since_record), the lanes and the pick'em boards. Frozen once saved."""
    import pick_ledger as PL
    out = {"from": ARCHIVE_FROM, "to": ARCHIVE_TO, "snapped": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "ledgers": []}
    targets = [("strong", "ALL", "Strongest picks, every sport")]
    targets += [("money", s, f"💰 {s} props") for s in SPORTS] + [("games", s, f"💰 {s} game lines") for s in SPORTS]
    for kind, sp, label in targets:
        try:
            r = PL.since_record(kind, sp, ARCHIVE_FROM, ARCHIVE_TO, get)
        except Exception:                                       # noqa: BLE001
            r = None
        if r:
            out["ledgers"].append({"label": label, "n": r["n"], "w": r["hits"], "l": r["misses"],
                                   "units": round(r["units"], 2), "roi": r.get("roi"),
                                   "beat_rate": r.get("beat_rate")})
    try:
        import pickem as PK
        import pickem_slip as PKS
        end = date.fromisoformat(ARCHIVE_TO) + timedelta(days=1)
        days = (end - date.fromisoformat(ARCHIVE_FROM)).days
        for app in PK.APPS:
            t = PKS.record(app, end, days=days)
            if t.get("n"):
                out["ledgers"].append({"label": f"Pick'em board ({app}), every line", "n": t["n"], "w": t["hits"],
                                       "l": t["n"] - t["hits"], "units": None, "roi": None, "beat_rate": None})
    except Exception:                                           # noqa: BLE001
        pass
    return out


def archive(get=None, save=None) -> Dict:
    """The frozen archive: built and saved the first time it is asked for, read back unchanged after that."""
    import model_store as MS
    get = get or MS.get_setting
    have = get(ARCHIVE_KEY, None)
    if have and have.get("ledgers") is not None:
        return have
    a = build_archive()
    try:
        (save or MS.save_setting)(ARCHIVE_KEY, a)
    except Exception:                                           # noqa: BLE001
        pass
    return a
