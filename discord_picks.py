"""
discord_picks.py -- 📣 Discord picks (beta): the process the owner and Deezy ran by hand on Dec 2, made repeatable (Dec 3,
owner: "Everything begins with and stays with the picks in the official record, so that is the source of truth ...
we can make those on the members site have a sandbox to play in").

For each player on today's OFFICIAL record (official.py), one 📣 pick at most, decided only from public numbers -- the
model's chance and the player's recent games (never My Coach's grade: that one reads the owner's own bets):

  KEEP   the official pick, when his last TREND_N games back it (at least KEEP_RATE cleared at its line)
  FLIP   the other side of the same line, when the trend fights the pick and clearly backs the other side
         (last TREND_N at FLIP_RATE+ for it, and FLIP_ALL_RATE+ over every game we have)
  SWAP   his best other prop the model has at SWAP_CHANCE+ whose trend also backs it (TREND_N at SWAP_RATE+)
  SKIP   none of the above -- no forced picks

The 📣 picks have their OWN graded record (pick_ledger kind "discord", first sighting wins, before the game), kept
apart from the official record: flips and swaps are our judgment, not the model's, and only a separate record can show
whether they beat it. The members' page shows winners AND losers -- the honesty is what's being sold.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional, Sequence

KIND = "discord"
TREND_N = 10
MIN_GAMES = 5
KEEP_RATE = 0.5
FLIP_RATE = 0.6
FLIP_ALL_RATE = 0.55
SWAP_CHANCE = 0.60
SWAP_RATE = 0.6
BIG_GAP = 0.10                    # Dec 5 (owner): a model chance 10+ points above the book's is likelier a model error
COIN_HI = 0.6                     # Dec 3 (owner): a keep backed by 50-59% of his games is a coin flip -- a suggested pass
SPORTS = ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")
CAPTURE_EVERY = 300
_last = {"t": 0.0}
ICON = "📣"
WHY = {"keep": "Official pick; his recent games back it",
       "flip": "His recent games back the other side of the official line",
       "swap": "His other prop: the model has it at 60%+ and his recent games back it"}


def _norm(name) -> str:
    import props_engine as PE
    return PE.norm_name(str(name or ""))


def rate(values: Sequence, line, side: str, n: Optional[int] = TREND_N) -> Optional[float]:
    """Share of his recent games (newest first, the last n; all when n is None) that went `side` of `line`. Dec 3: a
    whole-number pick'em line (Shots on Goal 2) can tie -- the apps void a tied pick -- so a game landing exactly on it
    counts for neither side and is left out (the props engine reads a whole line as an alt "N+" rung, which would count
    a tie as an Over)."""
    try:
        ln = float(line)
    except (TypeError, ValueError):
        return None
    vals = [float(v) for v in (values or []) if v is not None]
    vals = vals[:n] if n else vals
    if ln == int(ln):
        vals = [v for v in vals if v != ln]
    if len(vals) < MIN_GAMES:
        return None
    return sum((v > ln) if side == "Over" else (v < ln) for v in vals) / len(vals)


def games(values: Sequence, line, n: Optional[int] = TREND_N) -> int:
    """How many of his recent games count for the trend (ties on a whole-number line left out)."""
    try:
        ln = float(line)
    except (TypeError, ValueError):
        return 0
    vals = [float(v) for v in (values or []) if v is not None]
    vals = vals[:n] if n else vals
    return len([v for v in vals if not (ln == int(ln) and v == ln)])


def flag(trend: Optional[float], n_games: int) -> Optional[str]:
    """Dec 3 (owner): label what the trend can't vouch for -- few recent games (just back from injury, a new role), or
    a keep his games split nearly evenly on (a coin flip: a suggested pass)."""
    if trend is None:
        return (f"🩹 Only {n_games} recent game{'s' if n_games != 1 else ''} -- just back or a new role; this is the "
                "model alone")
    if trend < COIN_HI:
        return f"🪙 Coin flip on his recent games ({round(trend * n_games)} of {n_games}) -- suggested pass"
    return None


def _other(side: str) -> str:
    return "Under" if side == "Over" else "Over"


def _chance(r: Dict) -> Optional[float]:
    c = r.get("earned") if r.get("earned") is not None else r.get("chance")
    try:
        return None if c is None else float(c)
    except (TypeError, ValueError):
        return None


def gap(chance, price) -> Optional[float]:
    """Model chance minus the price's implied chance (None when either is missing)."""
    try:
        c, a = float(chance), float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return c - (100 / (a + 100) if a > 0 else -a / (-a + 100))


def _price_of(p: Dict):
    if p.get("price") is not None:
        return p.get("price")
    try:
        import official as OF
        return OF.leg_price(p["app"]) if p.get("app") else None
    except Exception:                                           # noqa: BLE001
        return None


def big_gap(p: Dict) -> bool:
    """Dec 5 (owner: "no need to continue carrying failing edges through Christmas"): the model 10+ points above the
    book -- on the official record Dec 2-4 those went 3-6 while 4-10 point edges hit 55-69%. The sharp market is usually
    right when it disagrees that much, so the 📣 picks don't keep or swap to one (the official record still carries it:
    it is the control, measured unchanged)."""
    g = gap(p.get("earned") if p.get("earned") is not None else p.get("chance"), _price_of(p))
    return g is not None and g > BIG_GAP


def decide(pick: Dict, reads: Sequence[Dict]) -> Dict:
    """One official pick + the model's reads for that sport -> {"action": keep/flip/swap/skip, "row": the 📣 pick or
    None, "why": text, "trend": rate}. Reads: the day's model reads (todays_best.load_reads) -- values newest first."""
    me = _norm(pick.get("player"))
    mine = [r for r in reads or [] if _norm(r.get("player")) == me]
    same = next((r for r in mine if r.get("market") == pick.get("market")), None)
    values = (same or {}).get("values") or []
    side, line = pick.get("side"), pick.get("line")
    base = {k: pick.get(k) for k in ("sport", "player", "pid", "game", "kickoff", "time", "app", "book")}
    base["from_pick"] = pick.get("pick")
    r10 = rate(values, line, side)
    flagged = big_gap(pick)
    if not flagged and (r10 is None or r10 >= KEEP_RATE):       # no trend to argue with, or it agrees: the record stands
        why = WHY["keep"] if r10 is not None else "Official pick (no recent games to check)"
        g = games(values, line)
        row = dict(base, market=pick.get("market"), side=side, line=line, price=pick.get("price"),
                   chance=pick.get("chance"), action="keep", why=why, trend=r10, games=g, flag=flag(r10, g),
                   pick=f"{pick.get('player')} {pick.get('market')} {side} {float(line):g}")
        return {"action": "keep", "row": row, "why": why, "trend": r10}
    o10, oall = rate(values, line, _other(side)), rate(values, line, _other(side), None)
    if o10 is not None and oall is not None and o10 >= FLIP_RATE and oall >= FLIP_ALL_RATE:
        g = games(values, line)
        row = dict(base, market=pick.get("market"), side=_other(side), line=line, price=None, chance=None,
                   action="flip", why=WHY["flip"], trend=o10, games=g, flag=flag(o10, g),
                   pick=f"{pick.get('player')} {pick.get('market')} {_other(side)} {float(line):g}")
        return {"action": "flip", "row": row, "why": WHY["flip"], "trend": o10}
    best = None
    for r in mine:
        if r.get("market") == pick.get("market") or r.get("side") not in ("Over", "Under") or r.get("line") is None:
            continue
        ch = _chance(r)
        t = rate(r.get("values") or [], r.get("line"), r.get("side"))
        if big_gap(r):
            continue
        if ch is not None and ch >= SWAP_CHANCE and t is not None and t >= SWAP_RATE and (best is None or ch > best[0]):
            best = (ch, t, r)
    if best:
        ch, t, r = best
        g = games(r.get("values") or [], r.get("line"))
        row = dict(base, market=r.get("market"), side=r.get("side"), line=r.get("line"), price=r.get("price"),
                   book=r.get("book"), app=None, chance=ch, action="swap", why=WHY["swap"], trend=t, games=g,
                   flag=flag(t, g),
                   pick=f"{pick.get('player')} {r.get('market')} {r.get('side')} {float(r['line']):g}")
        return {"action": "swap", "row": row, "why": WHY["swap"], "trend": t}
    if flagged:
        return {"action": "skip", "row": None, "trend": r10,
                "why": "🚩 Big gap: the model is 10+ points above the book — likelier a model error than an edge"}
    return {"action": "skip", "row": None, "why": "His recent games don't back the pick, the other side or another prop",
            "trend": r10}


def build(official_rows: Iterable[Dict], reads_for: Callable[[str], Sequence[Dict]]) -> List[Dict]:
    """One decision per player on the official record (his strongest official pick decides), in record order."""
    by_player: Dict[tuple, Dict] = {}
    for p in official_rows or []:
        if p.get("result") or p.get("side") not in ("Over", "Under") or p.get("line") is None or not p.get("player"):
            continue
        k = (p.get("sport"), _norm(p.get("player")))
        if k not in by_player or (p.get("chance") or 0) > (by_player[k].get("chance") or 0):
            by_player[k] = p
    cache: Dict[str, Sequence[Dict]] = {}
    out = []
    for (sp, _), p in by_player.items():
        if sp not in cache:
            cache[sp] = reads_for(sp) or []
        out.append(dict(decide(p, cache[sp]), official=p))
    return out


def capture(day: str, decisions: Sequence[Dict], now: Optional[datetime] = None, add=None, get=None) -> int:
    """Adds today's 📣 picks to their own ledger: before the game, one per player, first decision wins."""
    import official as OF
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    add = add or PL.add
    by: Dict[str, List[Dict]] = {}
    for d in decisions:
        r = d.get("row")
        if not r or r.get("sport") not in SPORTS:
            continue
        k = OF.kickoff(day, r)
        if k is None or now >= k:
            continue
        have = {_norm(x.get("player")) for x in PL.rows(KIND, r["sport"], day, get)}
        if _norm(r.get("player")) in have:                     # one 📣 pick per player, the first one stands
            continue
        by.setdefault(r["sport"], []).append(dict(r, lane=KIND, kind=KIND))
    return sum(add(KIND, sp, day, rs, now) for sp, rs in by.items())


def capture_today(day: str, now: Optional[datetime] = None, force: bool = False) -> int:
    """Called after the official capture (official.capture_today): today's open official picks -> 📣 picks. Throttled,
    never raises."""
    if not force and time.time() - _last["t"] < CAPTURE_EVERY:
        return 0
    _last["t"] = time.time()
    try:
        import official as OF
        import today_visual as TV
        rows = [r for r in OF.rows_between(day, day) if not r.get("result")]
        if not rows:
            return 0
        # the reads the player cards already hold (cached 10 minutes, ruled-out players dropped) -- no second copy
        return capture(day, build(rows, lambda sp: TV.all_props(sp, day)), now)
    except Exception:                                           # noqa: BLE001
        return 0


def rows_between(start: str, end: str, get=None) -> List[Dict]:
    from datetime import date, timedelta
    import pick_ledger as PL
    out = []
    d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
    while d0 <= d1:
        ds = d0.isoformat()
        for sp in SPORTS:
            out += [dict(r, _day=ds, sport=r.get("sport") or sp) for r in PL.rows(KIND, sp, ds, get)]
        d0 += timedelta(days=1)
    return out


def summarize(rows: Iterable[Dict]) -> Dict:
    """W-L, hit rate, open, and the same by action (keep / flip / swap)."""
    rows = list(rows)

    def agg(rs):
        w = sum(r.get("result") == "win" for r in rs)
        l_ = sum(r.get("result") == "loss" for r in rs)
        v = sum(r.get("result") in ("void", "push") for r in rs)
        return {"n": len(rs), "w": w, "l": l_, "void": v, "open": len(rs) - w - l_ - v,
                "hit": w / (w + l_) if w + l_ else None}
    return dict(agg(rows), by={a: agg([r for r in rows if r.get("action") == a]) for a in ("keep", "flip", "swap")},
                label={c: agg([r for r in rows if label_of(r) == c]) for c in LABELS})


LABELS = {"backed": "📈 Trend-backed", "coin": "🪙 Coin flip (suggested pass)", "few": "🩹 Few recent games"}


def label_of(r: Dict) -> str:
    """Dec 3 (owner: "keep a record of these categories ... to see how coin flips do"): backed / coin / few."""
    f = str(r.get("flag") or "")
    return "coin" if f.startswith("🪙") else "few" if f.startswith("🩹") else "backed"
