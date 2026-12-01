"""
risk_desk.py -- the bookmaker's view of the room (Dec 1, owner: industry item 3).

A book watches where its liability is stacked, not single bets. This does the same for H2:
  * published(): tonight's picks the boards have shown (pick_ledger: 💰 props, the strongest list, 💰 game lines),
    grouped by game -- a STACK is STACK_N+ picks on one game leaning the same way (all Overs, all Unders), the
    correlated risk a single blowout or slow pace sinks together;
  * open_bets(): the owner's open Bet Log tickets -- money at risk and what it pays, by sport and game;
  * members(): what members logged they played (MEMBER_KEY), once member logging exists -- until then it's empty and
    the page says so.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

STACK_N = 3
MEMBER_KEY = "risk:member_bets:{day}"


def _direction(r: Dict) -> Optional[str]:
    side = r.get("side") or r.get("money_side")
    if side in ("Over", "Under"):
        return side
    return None


def published(day: str, sports_=("NBA", "NHL", "NFL", "NCAAF", "NCAAMB"), get=None) -> List[Dict]:
    """[{"game", "picks", "overs", "unders", "sports", "stack" (Over / Under / None), "items"}], most picks first."""
    import pick_ledger as PL
    seen, rows = set(), []
    targets = [("strong", "ALL")] + [(k, s) for s in sports_ for k in ("money", "games")]
    for kind, sp in targets:
        for r in PL.rows(kind, sp, day, get):
            k = PL.row_key(r)
            if k in seen:
                continue
            seen.add(k)
            rows.append(dict(r, _kind=kind))
    return group(rows)


def group(rows: Iterable[Dict]) -> List[Dict]:
    games: Dict[str, Dict] = {}
    for r in rows:
        g = r.get("game") or "?"
        a = games.setdefault(g, {"game": g, "picks": 0, "overs": 0, "unders": 0, "sports": set(), "items": []})
        a["picks"] += 1
        d = _direction(r)
        a["overs"] += d == "Over"
        a["unders"] += d == "Under"
        if r.get("sport"):
            a["sports"].add(r["sport"])
        a["items"].append(r.get("pick") or "")
    out = []
    for a in games.values():
        a["stack"] = "Over" if a["overs"] >= STACK_N else "Under" if a["unders"] >= STACK_N else None
        a["sports"] = ", ".join(sorted(a["sports"]))
        out.append(a)
    out.sort(key=lambda a: (a["stack"] is None, -a["picks"]))
    return out


def open_bets(bets: Iterable[Dict]) -> Dict:
    """{"n", "risk", "to_win", "by_game": [{"game", "sport", "n", "risk", "to_win"}]} for unsettled bets / tickets."""
    import betlog as B
    rows = list(bets or [])
    headed = B.headed_tickets(rows)
    games: Dict[tuple, Dict] = {}
    n = 0
    risk = win = 0.0
    for b in rows:
        if B.is_parlay_leg(b, headed) or B._result(b):
            continue
        stake = float(b.get("stake") or 0)
        try:
            pays = stake * (B.american_to_decimal(b.get("entry_odds")) - 1) if b.get("entry_odds") is not None else 0.0
        except Exception:                                       # noqa: BLE001
            pays = 0.0
        n += 1
        risk += stake
        win += pays
        k = (b.get("game") or ("Parlay" if B.is_parlay_header(b) else "?"), b.get("sport") or "")
        g = games.setdefault(k, {"game": k[0], "sport": k[1], "n": 0, "risk": 0.0, "to_win": 0.0})
        g["n"] += 1
        g["risk"] += stake
        g["to_win"] += pays
    return {"n": n, "risk": risk, "to_win": win,
            "by_game": sorted(games.values(), key=lambda g: -g["risk"])}


def members(day: str, get=None) -> List[Dict]:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return list((get(MEMBER_KEY.format(day=day), None) or {}).get("rows") or [])
    except Exception:                                           # noqa: BLE001
        return []
