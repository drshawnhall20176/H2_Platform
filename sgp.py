"""
sgp.py -- same-game pair pricing (Nov 30, owner: capper item 4).

A same-game parlay's legs move together: a big night for a point guard is often a big night for his center (assists
become points). Books price SGPs with their own correlation guess; this measures it from the team's own games this
season. For two teammates' legs, each completed game both played says whether each leg would have cleared:
    lift = P(both) / (P(A) * P(B))        (counts smoothed by one game each way)
shrunk toward 1 (independence) by SHRINK games, so a few games barely move it. The pair's chance is then
    p_AB = p_A * p_B * lift,  clipped to what two chances allow (max(0, pA + pB - 1) .. min(pA, pB))
with p_A, p_B the legs' earned chances. Legs on opposing teams share few games this season -- they are priced as
independent, and the page says so.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

SHRINK = 15.0
MIN_SHARED = 6
# ESPN abbreviations, for the team's schedule
NBA_ABBR = {"Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN", "Charlotte Hornets": "CHA",
            "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE", "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN",
            "Detroit Pistons": "DET", "Golden State Warriors": "GS", "Houston Rockets": "HOU",
            "Indiana Pacers": "IND", "LA Clippers": "LAC", "Los Angeles Clippers": "LAC",
            "Los Angeles Lakers": "LAL", "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL",
            "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NO", "New York Knicks": "NY",
            "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI",
            "Phoenix Suns": "PHX", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC",
            "San Antonio Spurs": "SA", "Toronto Raptors": "TOR", "Utah Jazz": "UTAH", "Washington Wizards": "WSH"}


def abbr(team: str) -> Optional[str]:
    """ESPN abbreviation from a full name, an abbreviation, or a nickname ("Celtics")."""
    t = str(team or "").strip()
    if t in NBA_ABBR:
        return NBA_ABBR[t]
    if t.upper() in set(NBA_ABBR.values()):
        return t.upper()
    low = t.lower()
    hits = {v for k, v in NBA_ABBR.items() if low and (k.lower().endswith(" " + low) or low.endswith(k.split()[-1].lower()))}
    return hits.pop() if len(hits) == 1 else None


def cleared(v: Optional[float], line: float, side: str) -> Optional[bool]:
    if v is None:
        return None
    return v > line if side in ("Over", "More") else v < line


def shared_hits(boxes: Sequence[Dict], a: Dict, b: Dict, league: str = "NBA") -> List[tuple]:
    """[(hit A, hit B)] over the games both players played."""
    import live_props as LP
    na, nb = LP._norm(a["player"]), LP._norm(b["player"])
    out = []
    for bx in boxes or []:
        ra, rb = bx.get(na), bx.get(nb)
        if not ra or not rb or ra.get("dnp") or rb.get("dnp"):
            continue
        va, vb = LP.current(ra, a["market"], league), LP.current(rb, b["market"], league)
        ha, hb = cleared(va, float(a["line"]), a["side"]), cleared(vb, float(b["line"]), b["side"])
        if ha is None or hb is None:
            continue
        out.append((ha, hb))
    return out


def lift(pairs: Sequence[tuple]) -> Dict:
    n = len(pairs)
    if n < MIN_SHARED:
        return {"n": n, "lift": 1.0, "raw": None}
    a = (sum(h for h, _ in pairs) + 1) / (n + 2)
    b = (sum(h for _, h in pairs) + 1) / (n + 2)
    ab = (sum(1 for x, y in pairs if x and y) + a * b) / (n + 1)
    raw = ab / (a * b) if a * b > 0 else 1.0
    w = n / (n + SHRINK)
    return {"n": n, "lift": 1 + (raw - 1) * w, "raw": raw}


def joint(pa: float, pb: float, lift_: float) -> float:
    j = pa * pb * lift_
    return max(max(0.0, pa + pb - 1), min(j, min(pa, pb)))


def american(p: float) -> Optional[int]:
    if not 0 < p < 1:
        return None
    return int(round(-100 * p / (1 - p))) if p >= 0.5 else int(round(100 * (1 - p) / p))


def edge(p: float, price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    dec = 1 + (a / 100 if a > 0 else 100 / -a)
    return p * dec - 1


def team_of(boxes_by_team: Dict[str, Sequence[Dict]], player: str) -> Optional[str]:
    """The team whose box scores this season list the player most often."""
    import live_props as LP
    n = LP._norm(player)
    best, hits = None, 0
    for team, boxes in (boxes_by_team or {}).items():
        k = sum(1 for bx in boxes or [] if n in bx)
        if k > hits:
            best, hits = team, k
    return best


def price_pair(a: Dict, b: Dict, boxes_by_team: Dict[str, Sequence[Dict]], book_price=None) -> Optional[Dict]:
    """Dec 1 (owner: the pair tool on the NBA game card). a, b: board rows (player, market, side, line, chance).
    Teammates: lift from the games both played; opponents (or too few shared games): independent. None without both
    chances."""
    pa, pb = a.get("chance"), b.get("chance")
    if pa is None or pb is None:
        return None
    pa, pb = float(pa), float(pb)
    ta, tb = team_of(boxes_by_team, a["player"]), team_of(boxes_by_team, b["player"])
    same = ta is not None and ta == tb
    L = lift(shared_hits(boxes_by_team.get(ta) or [], a, b)) if same else {"n": 0, "lift": 1.0, "raw": None}
    p = joint(pa, pb, L["lift"])
    ind = pa * pb
    return {"same_team": same, "n": L["n"], "lift": L["lift"], "raw": L["raw"], "chance": p, "independent": ind,
            "fair": american(p), "fair_independent": american(ind), "edge": edge(p, book_price)}


def summary(r: Dict) -> List[str]:
    """Plain-English lines for the card."""
    out = [f"**Pair chance {r['chance']:.1%}** — fair price **{_fmt(r['fair'])}** "
           f"(as two separate legs: {r['independent']:.1%}, {_fmt(r['fair_independent'])})."]
    if not r["same_team"]:
        out.append("Different teams — priced as independent legs.")
    elif r["raw"] is None:
        out.append(f"Only {r['n']} games with both players this season ({MIN_SHARED}+ needed) — priced as independent.")
    else:
        way = "together" if r["lift"] >= 1 else "against each other"
        out.append(f"In {r['n']} games both played, these legs moved {way}: lift ×{r['lift']:.2f} after shrinking "
                   f"(×{r['raw']:.2f} raw).")
    if r.get("edge") is not None:
        out.append(f"At the book's price: **{r['edge']:+.1%}** expected return per $1.")
    return out


def _fmt(a: Optional[int]) -> str:
    return "—" if a is None else f"{a:+d}"
