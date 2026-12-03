"""
league.py -- the capper league (Dec 1, owner: industry item 5): Deezy, the analysts and the best members scored the
same way as the model -- one unit a pick at the price they took, and whether it beat the closing line.

A capper's pick is entered from tonight's board (a prop the model read: player, market, line, game time) with the side
and price HE took, before the game starts; it is then locked like every other ledger row (pick_ledger.add: first entry
wins, nothing rewritten) and graded by the same morning job (pick_ledger.grade_day grades kind "league" for every
capper in CAPPERS_KEY). The model's own lists sit in the same table as benchmarks.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

CAPPERS_KEY = "league:cappers"
KIND = "league"
START = "2026-12-01"


def slug(name: str) -> str:
    return "C_" + re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")


def cappers(get=None) -> List[str]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return list(get(CAPPERS_KEY, None) or [])
    except Exception:                                           # noqa: BLE001
        return []


def add_capper(name: str, get=None, save=None) -> bool:
    name = str(name or "").strip()
    if not name:
        return False
    if get is None or save is None:
        import model_store as MS
        get, save = get or MS.get_setting, save or MS.save_setting
    cur = list(get(CAPPERS_KEY, None) or [])
    if any(slug(c) == slug(name) for c in cur):
        return True
    cur.append(name)
    return bool(save(CAPPERS_KEY, cur))


def add_pick(capper: str, day: str, read: Dict, side: str, price, line=None, now: Optional[datetime] = None,
             get=None, save=None) -> str:
    """"ok", "started" (the game is under way: refused), "dupe" (he already has this pick) or "bad"."""
    import pick_ledger as PL
    now = now or datetime.now(timezone.utc)
    try:
        price = int(float(price))
        line = float(read.get("line") if line is None else line)
    except (TypeError, ValueError):
        return "bad"
    if side not in ("Over", "Under") or -100 < price < 100:
        return "bad"
    if PL.started(day, read, now):
        return "started"
    row = {"sport": read.get("sport"), "player": read.get("player"), "pid": read.get("pid"),
           "market": read.get("market"), "side": side, "line": line, "price": price, "game": read.get("game"),
           "time": read.get("time"), "book": "capper", "capper": capper,
           "pick": f"{read.get('player')} {read.get('market')} {side} {line:g}"}
    return "ok" if PL.add(KIND, slug(capper), day, [row], now, get, save) else "dupe"


def _sum(acc: Dict, r: Optional[Dict]) -> None:
    if not r:
        return
    for f in ("hits", "misses", "units", "priced", "clv_beat", "clv_lost"):
        acc[f] = acc.get(f, 0) + (r.get(f) or 0)


def _finish(name: str, acc: Dict, kind: str) -> Optional[Dict]:
    n = acc.get("hits", 0) + acc.get("misses", 0)
    if not n:
        return None
    moved = acc.get("clv_beat", 0) + acc.get("clv_lost", 0)
    return {"name": name, "kind": kind, "n": n, "w": acc["hits"], "l": acc["misses"], "units": acc["units"],
            "roi": acc["units"] / acc["priced"] if acc.get("priced") else None,
            "beat": acc.get("clv_beat", 0) / moved if moved else None, "moved": moved}


def standings(today: date, days: int = 30, get=None, include_model: bool = True) -> List[Dict]:
    """[{"name", "kind" (Capper / H2 model), "n", "w", "l", "units", "roi", "beat", "moved"}], best beat-the-close
    first (then units). Graded slates only."""
    import pick_ledger as PL
    start = max(today - timedelta(days=days), date.fromisoformat(PL.SINCE))
    entrants = [(c, [(KIND, slug(c))], "Capper") for c in cappers(get)]
    if include_model:
        entrants += [("H2 💰 picks", [("money", s) for s in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")], "H2 model"),
                     ("H2 strongest list", [("strong", "ALL")], "H2 model"),
                     ("H2 game lines", [("games", s) for s in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")], "H2 model")]
    out = []
    for name, ledgers, kind in entrants:
        acc: Dict = {}
        d = start
        while d < today:
            for k, sp in ledgers:
                _sum(acc, PL.record(k, sp, d.isoformat(), get))
            d += timedelta(days=1)
        fin = _finish(name, acc, kind)
        if fin:
            out.append(fin)
    out.sort(key=lambda r: (-(r["beat"] if r["beat"] is not None else -1), -r["units"]))
    return out


def picks(capper: str, day: str, get=None) -> List[Dict]:
    import pick_ledger as PL
    return PL.rows(KIND, slug(capper), day, get)
