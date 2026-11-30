"""
long_shots.py — alternate-line ("8+ assists at +1500") value finder (Nov 10).

The owner hit Jeremiah Fears 8+ assists at +1500 / +1840 and 6+ at +499 (Nov 9): the props model projected 6.0 assists
against a 4.5 line. The question was how to see an outlier like that coming. The model already computes the chance of
any milestone (props_engine.milestone_chance); the books post prices on those milestones (the "_alternate" player
markets). This compares the two.

HONEST CHANCES FIRST. The raw model is not honest in the tail (research/tail_calibration.py, NBA walk-forward,
~2,750 player-games per market, rungs above each projection): when it said 20-30% the rung happened ~16-20%; when it
said under 5% it happened 2-4x more often. So every chance is multiplied by the measured ratio for its market and
band (TAIL below) before it's compared with a price. Re-run that research to refresh the table.
"""
from __future__ import annotations

from typing import Dict, List, Optional

# market -> [(band low, band high, measured happened/said)] (NBA walk-forward; refreshed Nov 18 with this season's games,
# research/tail_calibration.py -- within a few points of Nov 10 except Assists' bottom band, 1.73 -> 1.35)
_BANDS = [(0.0, 0.05), (0.05, 0.10), (0.10, 0.15), (0.15, 0.20), (0.20, 0.30), (0.30, 0.40), (0.40, 0.55), (0.55, 1.01)]
TAIL = {
    "Points":      [2.0, 1.37, 0.83, 0.66, 0.65, 0.68, 0.70, 0.80],
    "Rebounds":    [1.68, 1.14, 0.87, 0.91, 0.86, 0.80, 0.86, 0.90],
    "Assists":     [1.35, 0.92, 0.94, 0.77, 0.88, 0.85, 0.75, 0.85],
    "Threes Made": [2.0, 1.22, 0.93, 0.85, 0.90, 0.86, 0.87, 0.88],
    "PRA":         [2.0, 1.49, 0.86, 0.61, 0.68, 0.67, 0.70, 0.78],
}
COMBOS = {"PR", "PA", "RA", "Pts+Reb", "Pts+Ast", "Reb+Ast", "Pts+Reb+Ast"}
ALT_TO_MAIN = {"player_points_alternate": "player_points", "player_rebounds_alternate": "player_rebounds",
               "player_assists_alternate": "player_assists", "player_threes_alternate": "player_threes",
               "player_points_rebounds_assists_alternate": "player_points_rebounds_assists",
               "player_points_rebounds_alternate": "player_points_rebounds",
               "player_points_assists_alternate": "player_points_assists",
               "player_rebounds_assists_alternate": "player_rebounds_assists"}
MIN_REAL = 0.04            # don't show rungs the honest chance puts under 4%
MAX_SHOWN_ODDS = 3000


def honest(p: Optional[float], market: str, sport: str = "NBA") -> Optional[float]:
    if p is None:
        return None
    if sport != "NBA":
        ratios = (SPORTS.get(sport) or {}).get("tail", {}).get(market)
    else:
        ratios = TAIL.get("PRA" if market in COMBOS else market)
    if not ratios:
        return p
    for (lo, hi), r in zip(_BANDS, ratios):
        if lo <= p < hi:
            return max(0.0, min(0.99, p * (r or 1.0)))
    return p


# Nov 30 (owner: "how the long shots fare for those professionals ... that enjoy high risk"; deep audit): every value
# long shot the daily scan saved Nov 1-29 (+400 or longer, 6,564 rungs graded from the box scores) hit 529 times
# against 1,085 the honest chance expected -- the honest chance ran about TWICE the real rate (the books' own prices
# implied 706: alt ladders carry a big margin, and the model's long-shot reads were worse still). The measured
# ratio, per sport and market (hits / expected, shrunk toward the overall 0.49 by 30 expected hits), is applied on top
# of the tail table below 30% and eased out by 50% (the scan's rungs; shorter rungs were not measured).
LIVE_DEFAULT = 0.49
LIVE_CAL = {
    ("NHL", "Shots on Goal"): 0.52, ("NHL", "Points"): 0.60, ("NHL", "Assists"): 0.56, ("NHL", "Saves"): 0.33,
    ("NHL", "Goals"): 0.46,
    ("NBA", "Rebounds"): 0.50, ("NBA", "Assists"): 0.56, ("NBA", "Threes Made"): 0.47, ("NBA", "Points"): 0.47,
    ("NBA", "Pts+Reb"): 0.40, ("NBA", "Pts+Reb+Ast"): 0.39, ("NBA", "Pts+Ast"): 0.40, ("NBA", "Reb+Ast"): 0.50,
    ("NFL", "Receiving Yards"): 0.40, ("NFL", "Pass Yards"): 0.32, ("NFL", "Rush Yards"): 0.58,
    ("NFL", "Receptions"): 0.52, ("NFL", "Tackles + Assists"): 0.42, ("NFL", "Solo Tackles"): 0.47,
    ("NFL", "Passing TDs"): 0.46, ("NFL", "Sacks"): 0.52, ("NFL", "Anytime TD"): 0.52,
    ("NCAAF", "Rush Yards"): 0.62, ("NCAAF", "Receiving Yards"): 0.64, ("NCAAF", "Receptions"): 0.52,
}
# the markets with a real live record (150+ graded rungs, Nov 1-29); the rest carry the overall ratio but are still new
LIVE_MEASURED = {("NHL", "Shots on Goal"), ("NHL", "Points"), ("NHL", "Assists"), ("NHL", "Saves"), ("NHL", "Goals"),
                 ("NBA", "Rebounds"), ("NBA", "Assists"), ("NBA", "Threes Made"), ("NBA", "Points"),
                 ("NBA", "Pts+Reb"), ("NBA", "Pts+Reb+Ast"), ("NBA", "Pts+Ast"), ("NBA", "Reb+Ast"),
                 ("NFL", "Receiving Yards"), ("NFL", "Pass Yards"), ("NFL", "Rush Yards"), ("NFL", "Receptions"),
                 ("NCAAF", "Rush Yards"), ("NCAAF", "Receiving Yards")}
LIVE_FULL, LIVE_OFF = 0.30, 0.50
RECORD_NOTE = ("📒 **How long shots have done** (the daily scan's value rungs, Nov 1–29, one unit each at the price "
               "shown, graded from box scores): **529 of 6,564 hit (8.1%), −30% a bet**; the four the page leads "
               "with: 21 of 148 (14%), −16%. Best: NFL Rush Yards +21% (219 rungs) and college Rush Yards about even; "
               "worst: NFL Pass Yards, NHL Saves and the NBA combos (−50% or worse). The honest chance ran about twice "
               "the real hit rate, so every chance here now carries that record, sport by sport and market by market "
               "— and far fewer rungs are worth their price. Long shots are a high-variance, small-stake bet: one hit "
               "at +2000 covers twenty misses, and a losing month is normal.")


def live_cal(p: Optional[float], market: str, sport: str = "NBA") -> Optional[float]:
    """The honest chance corrected by the long shots' own measured record (LIVE_CAL)."""
    if p is None:
        return None
    f = LIVE_CAL.get((sport, market), LIVE_DEFAULT)
    if p >= LIVE_OFF:
        return p
    if p > LIVE_FULL:                                           # eased back to no correction at LIVE_OFF
        f = f + (1 - f) * (p - LIVE_FULL) / (LIVE_OFF - LIVE_FULL)
    return max(0.0, min(0.99, p * f))


def implied(odds: float) -> float:
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


# Nov 29 (owner, before kickoff: "There is no Anytime TD football prop"): yes/no markets priced as the 1+ rung
YES_MARKETS = {"player_anytime_td"}


def finder(reads: Dict, quotes: List[Dict], norm, prob_over, sport: str = "NBA") -> List[Dict]:
    """reads: the props model's slate reads {(pid, odds market key): row}; quotes: book_menu quotes for alternate
    markets. Returns one row per Over rung with a price, best value first. sport: NBA or NFL (Nov 12) -- picks the
    alternate-market map and the tail-honesty table."""
    alt = (SPORTS.get(sport) or {}).get("alt") or ALT_TO_MAIN
    by = {}
    for (_pid, mk), r in (reads or {}).items():
        by[(norm(r.get("player") or ""), mk)] = r
    out = []
    for q in quotes or []:
        main = alt.get(q.get("market"))
        if main in YES_MARKETS and str(q.get("name")).lower() == "yes":   # Nov 29: Anytime TD is a yes/no, 1+
            q = dict(q, point=q.get("point") if q.get("point") is not None else 0.5)
        elif not main or str(q.get("name")).lower() != "over" or q.get("point") is None:
            continue
        r = by.get((norm(q.get("description") or ""), main))
        if not r or r.get("projection") is None or r.get("out"):
            continue
        n = float(q["point"]) + 0.5                              # "Over 7.5" = 8+
        floor = r.get("sd_floor") or (0.25, 1.0)
        raw = prob_over(r["projection"], r.get("values") or [], n - 0.5, r.get("dist") or "normal", *floor)
        if main in YES_MARKETS and r.get("p_final") is not None:
            # Nov 29: a "Yes" uses the board's blended chance (model + the books' TD price, calibration.trust) -- the
            # model alone ran high on touchdowns (sub-50% "Yes" reads lost 30.8 units, Nov 3-17)
            raw = min(raw, float(r["p_final"]))
        real0 = honest(raw, r.get("market") or "", sport)
        price = float(q["price"])
        if real0 is None or real0 < MIN_REAL or price > MAX_SHOWN_ODDS:
            continue
        real = live_cal(real0, r.get("market") or "", sport)    # Nov 30: the measured long-shot record
        imp = implied(price)
        dec = 1 + (price / 100 if price > 0 else 100 / -price)
        ev = real * dec - 1
        main_line = r.get("line")
        gap = None if main_line is None else (r["projection"] - main_line)
        flags = []
        if r.get("gap") == "big" or r.get("lean") == "Check news":
            flags.append("projection far from the book's line — check news first")
        if len(r.get("values") or []) < 6:
            flags.append(f"only {len(r.get('values') or [])} recent games")
        out.append({"Player": r.get("player"), "Team": r.get("team"), "Game": r.get("game"), "Market": r.get("market"),
                    "Bet": f"{n:g}+ {r.get('market')}" if main not in YES_MARKETS else str(r.get("market")), "Price": price, "Book says": imp, "Model raw": raw,
                    "Honest chance": real, "Edge": real - imp, "EV per $1": ev, "Projection": r["projection"],
                    "Before record": real0, "EV before record": real0 * dec - 1,
                    "Main line": main_line, "Gap": gap, "Flags": "; ".join(flags), "_n": n,
                    "sport": sport, "pick": (f"{r.get('player')} {n:g}+ {r.get('market')}" if main not in YES_MARKETS
                                             else f"{r.get('player')} {r.get('market')}"),   # Nov 12: the log needs both
                    "player": r.get("player"), "market": r.get("market"), "side": "Over", "line": n - 0.5,
                    "game": r.get("game"), "chance": real, "price": price, "pid": r.get("player_id"),
                    "values": [float(v) for v in list(r.get("values") or [])[:20] if v is not None]})
    out.sort(key=lambda x: -x["EV per $1"])
    return out


# --------------------------------------------------------------------------- look back (Nov 10)
# A past night has no saved "values" (the player's recent games), only what the props model said before tip-off
# (model_store snapshots): projection, main line, and its chance of the Over at that line. The spread is re-fitted so
# the model gives that same main-line chance, then the rungs above the line are priced from it. Close to what the
# page would have shown live, not identical.
COUNT_MARKETS = {"Rebounds", "Assists", "Blocks", "Steals", "Threes Made"}
LADDER = {"Points": 5, "PRA": 5, "PR": 5, "PA": 5, "PB": 5, "RA": 2, "Rebounds": 2, "Assists": 2,
          "Threes Made": 1, "Blocks": 1, "Steals": 1}
MAX_RUNGS = 6
# The saved main-line chance is shrunk toward 50% (calibration + market blend), so fitting a spread to it can make the
# tails far too fat. Cap it near the widest the live model uses (count variance x mean; normal sd x projection).
SPREAD_CAP = {"count": 1.8, "normal": 0.38}
MAIN_TO_ALT = {v: k for k, v in ALT_TO_MAIN.items()}


def fit(snap: Dict, sport: str = "NBA") -> Optional[Dict]:
    """{"projection", "dist", "spread"} reproducing the snapshot's main-line chance, or the model's default spread."""
    import props_engine as PE
    proj, line = snap.get("projection"), snap.get("line")
    if proj is None or line is None:
        return None
    proj, line = float(proj), float(line)
    cfg = SPORTS.get(sport) or SPORTS["NBA"]
    dist = "count" if snap.get("market") in cfg["count"] else "normal"
    cap = cfg["cap"]
    p = snap.get("p_model")
    thr = PE.threshold(line)
    if dist == "count":
        spread = proj * 1.25                                    # the model's typical over-dispersion
        if p is not None and 0.02 < p < 0.98 and proj > 0:
            lo, hi = proj * 1.0001, proj * 6
            if (PE.count_sf(proj, lo, PE.k_needed(line)) - p) * (PE.count_sf(proj, hi, PE.k_needed(line)) - p) < 0:
                for _ in range(40):
                    mid = (lo + hi) / 2
                    f_lo = PE.count_sf(proj, lo, PE.k_needed(line)) - p
                    f_mid = PE.count_sf(proj, mid, PE.k_needed(line)) - p
                    lo, hi = (lo, mid) if f_lo * f_mid <= 0 else (mid, hi)
                spread = (lo + hi) / 2
        spread = min(spread, proj * cap["count"])
    else:
        spread = max(cap["floor"][0] * max(proj, 1.0), cap["floor"][1])
        if p is not None and 0.02 < p < 0.98 and abs(thr - proj) > 0.5:
            from statistics import NormalDist
            z = NormalDist().inv_cdf(1 - p)
            if z != 0 and (thr - proj) / z > 0:
                spread = max((thr - proj) / z, 0.5)
        spread = min(spread, max(cap["normal"] * proj, cap["floor"][1] * 1.5))
    return {"projection": proj, "dist": dist, "spread": spread}


def rung_raw(f: Dict, n: float) -> float:
    import props_engine as PE
    if f["dist"] == "count":
        p = PE.count_sf(max(f["projection"], 0.0), f["spread"], int(n))
    else:
        p = PE.normal_sf(f["projection"], f["spread"], n - 0.5)
    return max(0.001, min(0.99, p))


def _dedupe(snaps: List[Dict]) -> List[Dict]:
    best = {}
    for s in snaps:
        k = (s.get("player"), s.get("market"), s.get("game"))
        if k not in best or str(s.get("ts") or "") > str(best[k].get("ts") or ""):
            best[k] = s
    return list(best.values())


def lookback(graded: List[Dict], quotes: Optional[List[Dict]] = None, norm=None, sport: str = "NBA") -> List[Dict]:
    """graded: postgame.grade() rows for one night (a snapshot + its "actual"). One row per rung above the main
    line: the honest chance, whether it happened, and (when that night's alternate prices were loaded) the price."""
    import props_engine as PE
    norm = norm or (lambda s: str(s or "").lower())
    cfg = SPORTS.get(sport) or SPORTS["NBA"]
    prices = {}
    for q in quotes or []:
        main = cfg["alt"].get(q.get("market"))
        if main and str(q.get("name")).lower() == "over" and q.get("point") is not None:
            prices[(norm(q.get("description")), main, float(q["point"]) + 0.5)] = float(q["price"])
    out = []
    for s in _dedupe(graded):
        f = fit(s, sport)
        mk = s.get("market") or ""
        if not f or mk not in cfg["ladder"]:
            continue
        step = cfg["ladder"][mk]
        start = PE.k_needed(float(s["line"]))
        first = (start // step + 1) * step if step > 1 else start + 1
        actual = s.get("actual")
        okey = cfg["main_key"].get(mk)
        for i in range(MAX_RUNGS):
            n = first + i * step
            raw = rung_raw(f, n)
            real = honest(raw, mk, sport)
            if real is None or real < MIN_REAL / 2:
                break
            real = live_cal(real, mk, sport)                    # Nov 30: the measured long-shot record
            price = prices.get((norm(s.get("player")), okey, float(n))) if okey else None
            row = {"Player": s.get("player"), "Game": s.get("game"), "Market": mk, "Bet": f"{n:g}+ {mk}",
                   "Honest chance": real, "Model raw": raw, "Fair price": PE.american(real),
                   "Price": price, "Book says": implied(price) if price else None,
                   "EV per $1": (real * (1 + (price / 100 if price > 0 else 100 / -price)) - 1) if price else None,
                   "Actual": actual, "Hit": None if actual is None else ("✅" if actual >= n else "❌"),
                   "Projection": f["projection"], "Main line": float(s["line"]), "_n": n}
            out.append(row)
    out.sort(key=lambda r: (r["Hit"] != "✅", r["Honest chance"]))
    return out


_MAIN_KEY = {"Points": "player_points", "Rebounds": "player_rebounds", "Assists": "player_assists",
             "Threes Made": "player_threes", "PRA": "player_points_rebounds_assists", "PR": "player_points_rebounds",
             "PA": "player_points_assists", "RA": "player_rebounds_assists"}


def night_summary(rows: List[Dict]) -> Dict:
    """How the honest chances held up: rungs graded, hits expected (sum of chances) vs hits that happened."""
    done = [r for r in rows if r["Hit"] is not None]
    return {"rungs": len(done), "expected": sum(r["Honest chance"] for r in done),
            "hits": sum(r["Hit"] == "✅" for r in done)}


# Per-sport settings for the look-back. "tail": the measured happened/said ratios by band (research/tail_calibration*.py);
# a sport without them uses the model's raw chance. "cap": the widest spread the live model uses, and its floor.
SPORTS = {
    "NBA": {"tail": TAIL, "count": COUNT_MARKETS, "ladder": LADDER, "main_key": _MAIN_KEY, "alt": ALT_TO_MAIN,
            "cap": {"count": SPREAD_CAP["count"], "normal": SPREAD_CAP["normal"], "floor": (0.25, 1.0)}},
    "NFL": {"tail": {    # research/tail_calibration_fb_nhl.py, Nov 10; re-run Nov 18: every band within 0.06
        "Receiving Yards": [2.3, 1.89, 1.35, 1.14, 0.9, 0.78, 0.75, None],
        "Rush Yards": [1.17, 1.56, 1.32, 1.02, 0.89, 0.76, 0.72, None],
        "Pass Yards": [None, None, None, 0.91, 0.91, 0.89, 0.97, None],
        "Receptions": [1.56, 1.11, 1.04, 0.87, 0.93, 0.9, 0.92, 0.86],
        "Rush + Rec Yards": [2.03, 1.9, 1.25, 1.15, 0.94, 0.83, 0.8, None],
        "Passing TDs": [1.28, 0.65, 1.18, 0.81, 1.04, 1.0, 1.07, 0.94]},
            "count": {"Receptions", "Passing TDs", "Sacks", "Solo Tackles", "Anytime TD"},
            "ladder": {"Anytime TD": 1, "Pass Yards": 25, "Rush Yards": 10, "Receiving Yards": 10, "Rush + Rec Yards": 10,
                       "Receptions": 1, "Passing TDs": 1, "Sacks": 1, "Solo Tackles": 1, "Tackles + Assists": 1},
            "main_key": {"Pass Yards": "player_pass_yds", "Rush Yards": "player_rush_yds",
                         "Receiving Yards": "player_reception_yds", "Rush + Rec Yards": "player_rush_reception_yds",
                         "Receptions": "player_receptions", "Passing TDs": "player_pass_tds",
                         "Sacks": "player_sacks", "Solo Tackles": "player_solo_tackles",
                         "Tackles + Assists": "player_tackles_assists", "Anytime TD": "player_anytime_td"},
            "alt": {"player_pass_yds_alternate": "player_pass_yds", "player_rush_yds_alternate": "player_rush_yds",
                    "player_reception_yds_alternate": "player_reception_yds",
                    "player_rush_reception_yds_alternate": "player_rush_reception_yds",
                    "player_receptions_alternate": "player_receptions",
                    "player_pass_tds_alternate": "player_pass_tds",
                    # Nov 29 (owner: "what about defensive?"): the defense's alternate ladders. No tail study yet, so
                    # their chances are the model's own and they're never on the ticket -- the rungs are archived
                    # (alt_archive) so they can be tested like the offense's were
                    "player_sacks_alternate": "player_sacks",
                    "player_solo_tackles_alternate": "player_solo_tackles",
                    "player_tackles_assists_alternate": "player_tackles_assists",
                    # Nov 29 (owner): Anytime TD -- a yes/no market, read as the 1+ touchdowns rung. No tail study
                    # yet, so it is a 🆕 new market (the model's own chance) and never on the ticket
                    "player_anytime_td": "player_anytime_td"},
            "cap": {"count": 1.8, "normal": 0.7, "floor": (0.45, 8.0)}},
    # Nov 14 (research/college_longshot_check.py: 2025 + 2026 FBS, walk-forward, ~28,900 player-games). Same shape as
    # the NFL: the model's 1-in-20 rungs happen about twice as often as it says, its 30-55% rungs a quarter less.
    "NCAAF": {"tail": {
        "Receiving Yards": [2.16, 1.88, 1.1, 1.01, 0.81, 0.68, 0.67, None],
        "Rush Yards": [2.54, 1.78, 1.27, 1.23, 0.94, 0.81, 0.74, None],
        "Pass Yards": [None, 2.24, 2.06, 1.49, 0.95, 0.75, 0.8, None],
        "Receptions": [1.53, 0.97, 0.83, 0.72, 0.72, 0.73, 0.75, 0.87],
        "Rush + Rec Yards": [2.57, 1.77, 1.33, 1.12, 0.9, 0.78, 0.76, None],
        "Passing TDs": [1.68, 1.04, 0.96, 0.94, 0.99, 1.03, 0.93, 0.92]}, "count": {"Receptions", "Passing TDs"},
              "ladder": None, "main_key": None, "alt": None, "cap": None},
    "NHL": {"tail": {    # same research, every team's last ~30 games; hockey counts are close to honest already
        "Shots on Goal": [1.45, 0.99, 1.01, 0.96, 0.93, 0.96, 0.98, 0.91],     # Nov 18 re-run
        "Goals": [0.63, 0.85, 0.74, 1.09, 1.03, 1.13, None, None]}, "count": {"Shots on Goal", "Points", "Goals", "Assists"},
            "ladder": {"Shots on Goal": 1, "Points": 1, "Goals": 1, "Assists": 1, "Saves": 5},
            "main_key": {"Shots on Goal": "player_shots_on_goal", "Points": "player_points", "Goals": "player_goals",
                         "Assists": "player_assists", "Saves": "player_total_saves"},
            "alt": {"player_shots_on_goal_alternate": "player_shots_on_goal", "player_points_alternate": "player_points",
                    "player_goals_alternate": "player_goals", "player_assists_alternate": "player_assists",
                    "player_total_saves_alternate": "player_total_saves"},
            "cap": {"count": 1.8, "normal": 0.38, "floor": (0.25, 1.0)}},
}


for _k in ("ladder", "main_key", "alt", "cap"):                    # college football: the NFL's markets and settings
    SPORTS["NCAAF"][_k] = SPORTS["NFL"][_k]
