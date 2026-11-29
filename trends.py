"""
trends.py -- the graded reads, kept compactly, and a finder over them (Nov 29, owner: "build ... 6").

The morning review already grades every saved pre-game read of the last 30 days (60 for football) each morning, then
throws the grades away. This keeps them: one blob per sport and day (kind "graded_reads", key "SPORT|YYYY-MM-DD"), a
compact list of rows, so a member can ask questions like "Unders on assists at 60%+ in the last two weeks" and see how
that kind of read actually did -- hit rate, the chance it stated, and the return at the prices it carried.

Row keys (short, to keep the store small): p player, m market, s side, l line, c chance, u use tag, pr price,
r result (1 hit / 0 miss; pushes and voids are left out), k cushion, t team, o opp.
"""
from __future__ import annotations

import json
from typing import Callable, Dict, Iterable, List, Optional

KIND = "graded_reads"


def compact(rows: Iterable[Dict]) -> List[Dict]:
    out = []
    for r in rows or []:
        if r.get("result") not in ("hit", "miss"):
            continue
        out.append({"p": r.get("player"), "m": r.get("market"), "s": r.get("side"), "l": r.get("line"),
                    "c": None if r.get("chance") is None else round(float(r["chance"]), 3), "u": r.get("use_tag"),
                    "pr": r.get("price"), "r": 1 if r["result"] == "hit" else 0,
                    "k": None if r.get("cushion") is None else round(float(r["cushion"]), 3),
                    "t": r.get("team"), "o": r.get("opp")})
    return out


def save_days(sport: str, graded_by_day: Dict[str, List[Dict]], save: Optional[Callable] = None) -> int:
    items = {}
    for d, rows in (graded_by_day or {}).items():
        c = compact(rows)
        if c:
            items[f"{sport}|{d}"] = json.dumps(c, default=str)
    if not items:
        return 0
    if save is None:
        import model_store as MS
        save = lambda it: MS.save_blobs(KIND, it)               # noqa: E731
    save(items)
    return len(items)


def load(sport: str, since: str, until: Optional[str] = None, get: Optional[Callable] = None) -> List[Dict]:
    """Every kept row for `sport` from `since` (and before `until`), each with its day "d"."""
    if get is None:
        import model_store as MS
        get = lambda s: MS.blobs_since(KIND, s)                 # noqa: E731
    out = []
    for k, v in (get(f"{sport}|{since}") or {}).items():
        sp, _, d = k.partition("|")
        if sp != sport or (until and d >= until):
            continue
        try:
            rows = json.loads(v)
        except (TypeError, ValueError):
            continue
        for r in rows:
            r["d"] = d
            out.append(r)
    return out


def _dec(price) -> float:
    try:
        a = float(price)
    except (TypeError, ValueError):
        a = -110.0
    if -100 < a < 100:
        a = -110.0
    return 1 + (a / 100 if a > 0 else 100 / -a)


def summary(rows: List[Dict]) -> Dict:
    """{"n", "hit", "said", "roi"} -- ROI at each read's own price (-110 where it had none)."""
    n = len(rows)
    if not n:
        return {"n": 0, "hit": None, "said": None, "roi": None}
    hits = sum(r["r"] for r in rows)
    said = [r["c"] for r in rows if r.get("c") is not None]
    units = sum((_dec(r.get("pr")) - 1) if r["r"] else -1.0 for r in rows)
    return {"n": n, "hit": hits / n, "said": sum(said) / len(said) if said else None, "roi": units / n}


def chance_band(c) -> str:
    if c is None:
        return "—"
    lo = int(c * 20) * 5                                        # 5-point bands
    return f"{lo}–{lo + 5}%"


def group(rows: List[Dict], by: Callable[[Dict], str], min_n: int = 1) -> List[Dict]:
    gs: Dict[str, List[Dict]] = {}
    for r in rows:
        gs.setdefault(str(by(r)), []).append(r)
    out = [{"group": k, **summary(v)} for k, v in gs.items() if len(v) >= min_n]
    out.sort(key=lambda x: -x["n"])
    return out


def filt(rows: List[Dict], markets=None, side=None, uses=None, chance=(0.0, 1.0), player=None,
         line=None) -> List[Dict]:
    out = []
    p = (player or "").strip().lower()
    for r in rows:
        if markets and r.get("m") not in markets:
            continue
        if side and side != "Both" and r.get("s") != side:
            continue
        if uses and (r.get("u") or "—") not in uses:
            continue
        c = r.get("c")
        if c is not None and not (chance[0] <= c <= chance[1]):
            continue
        if p and p not in str(r.get("p") or "").lower():
            continue
        if line and r.get("l") is not None and not (line[0] <= float(r["l"]) <= line[1]):
            continue
        out.append(r)
    return out
