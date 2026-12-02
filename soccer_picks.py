"""
soccer_picks.py — the Soccer Lab's capture, grading, bet settling and record (Nov 13).

TRACKING ONLY. Backtest (research/soccer_backtest.py, 2023-26, 8 leagues, ~10,000 matches vs Pinnacle):
  * the goals model alone (soccer_model.py) is LESS accurate than the closing price in every league (1X2 log-loss
    0.966 vs 0.946 EPL ...) and its value picks lost 6-37% on match result, ~0 to -13% on Asian handicap;
  * a US-style book's price beating Pinnacle's no-vig line (research/soccer_value_backtest.py) beat the closing line
    by +2 to +16% but realized profit was about break-even over 4 seasons.
So every pick here is ⚪ No edge until the live record says otherwise. What the page adds: the model's read, the sharp
fair line, the best US price, and a 📈 flag when that price beats the sharp line by VALUE_EDGE -- tracked.

Records go to game_picks under the league key (SOCCER_EPL ...); results come from ESPN (soccer_data).
"""
from __future__ import annotations

import math
import os
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence

import soccer_data as D
import soccer_model as M

VALUE_EDGE = 0.02          # a US price this much above the sharp fair line gets the 📈 flag (tracked)
HISTORY_DAYS = 500
PASS = "⚪ No edge"
WHY = "tracking only: the backtest found no proven edge in soccer yet"


def _dec(a) -> Optional[float]:
    return D._dec(a)


import re
import unicodedata

# Nov 13: soccer's own team matcher. The hoops one (loose word overlap) took "Manchester City" for "Manchester United"
# and "Real Madrid" for "Atlético Madrid". Here: same name once accents, punctuation, "FC"/"CF"-style filler and club
# founding years are dropped; else a known alias; else one name's words all inside the other's -- and only when
# exactly one candidate fits.
_STOP = {"fc", "cf", "afc", "sc", "sk", "fk", "club", "cd", "ud", "sd", "ca", "as", "ss", "ssc", "us", "tsg", "vfl",
         "vfb", "sv", "fsv", "rcd", "rc", "og", "ogc", "the", "and", "de", "of", "calcio", "cp", "sad", "bk", "if"}
_ALIAS = {"internazionale": "inter milan", "inter": "inter milan", "koln": "cologne", "1 fc koln": "cologne",
          "munchen": "munich", "bayern munchen": "bayern munich", "wolves": "wolverhampton wanderers",
          "spurs": "tottenham hotspur", "man city": "manchester city", "man utd": "manchester united",
          "man united": "manchester united", "nottm forest": "nottingham forest", "lafc": "los angeles",
          "psg": "paris saint germain", "stade rennais": "rennes", "olympique lyonnais": "lyon",
          "olympique marseille": "marseille", "marseille olympique": "marseille", "athletic club": "athletic bilbao",
          "sporting": "sporting lisbon", "red bull new york": "new york red bulls", "inter miami": "inter miami",
          "borussia monchengladbach": "monchengladbach", "gladbach": "monchengladbach", "leverkusen": "bayer leverkusen",
          "hertha": "hertha berlin", "napoli": "napoli", "roma": "roma", "lazio": "lazio", "milan": "ac milan",
          "betis": "real betis", "sociedad": "real sociedad", "celta": "celta vigo", "alaves": "alaves",
          # Brazil (ESPN shortens with the state)
          "atletico mg": "atletico mineiro", "athletico pr": "athletico paranaense", "atletico pr": "athletico paranaense",
          "atletico paranaense": "athletico paranaense", "red bull bragantino": "bragantino",
          "bragantino sp": "bragantino", "vasco": "vasco da gama", "sao paulo": "sao paulo",
          # national teams
          "turkiye": "turkey", "czechia": "czech republic", "korea republic": "south korea",
          "republic of korea": "south korea", "united states": "usa", "usmnt": "usa", "ir iran": "iran",
          "cote d ivoire": "ivory coast", "cote divoire": "ivory coast", "republic of ireland": "ireland",
          "bosnia and herzegovina": "bosnia herzegovina", "bosnia": "bosnia herzegovina", "fyr macedonia": "north macedonia",
          "cabo verde": "cape verde", "congo dr": "dr congo", "china pr": "china"}
_FILLER = {"red", "bull", "esporte", "clube", "futebol", "futbol", "club", "sport"}
# words shared by many clubs: never enough on their own
_COMMON = {"city", "united", "real", "atletico", "athletico", "athletic", "sporting", "inter", "borussia", "olympique",
           "dynamo", "dinamo", "saint", "santa", "union", "racing", "deportivo", "club", "town", "county", "rovers",
           "wanderers", "albion", "hotspur", "olympic", "national", "new", "york", "los", "san", "sao", "red", "bull",
           "independiente", "universidad", "nacional", "america", "esporte", "clube", "fluminense", "west", "north",
           "south", "east", "royal", "standard", "young", "boys", "stade", "ac", "rb", "spvgg"}


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    words = [w for w in re.split(r"[^a-z0-9]+", s) if w and not w.isdigit() and w not in _STOP]
    out = " ".join(words)
    return _ALIAS.get(out, out)


def team(names, name: str) -> Optional[str]:
    """The ratings' (ESPN) name for an Odds API team name; None unless exactly one team fits."""
    names = list(names)
    if name in names:
        return name
    k = _norm(name)
    exact = [n for n in names if _norm(n) == k]
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None
    t = set(k.split())
    if not t:
        return None
    fits = []
    for n in names:
        u = set(_norm(n).split())
        if u and (t <= u or u <= t):
            fits.append(n)
    if len(fits) == 1:
        return fits[0]
    if fits:
        return None
    # last resort: one distinctive word (5+ letters, not a common club word) shared by exactly one candidate, and every
    # other word in either name is filler (a state code like "SP", a sponsor) -- so "Bragantino-SP" finds "Red Bull
    # Bragantino" but "Manchester City" never finds "Manchester United" (City / United aren't filler)
    key = {w for w in t if len(w) >= 5 and w not in _COMMON}
    hits = []
    for n in names:
        u = set(_norm(n).split())
        shared = key & u
        rest = (t | u) - shared
        if shared and all(len(w) <= 3 or w in _FILLER for w in rest):
            hits.append(n)
    return hits[0] if len(hits) == 1 else None


# Nov 14 (regression audit, research/soccer_xg_test.py: 9 leagues, 1,556 walk-forward matches): goals are a noisy
# result of the chances a team makes and allows. Rating each team on half its goals and half a shots-based expected
# goals (ESPN team shots: 0.327 per non-penalty shot on target, 0.79 per penalty; other shots ~0) cut the 1X2 log
# loss 1.0179 -> 1.0113 and the over-2.5 Brier .2463 -> .2415, better in 7 of 9 leagues. Matches without team shots
# on file count on goals alone.
XG_WEIGHT = 0.5
XG_SOT, XG_PEN = 0.327, 0.791


def xg_of(side: Dict) -> float:
    return max(0.0, XG_SOT * (side["sot"] - 0.8 * side["pk"]) + XG_PEN * side["pk"])


def blend_xg(rows: Sequence[Dict], shots: Dict[str, Dict], weight: float = XG_WEIGHT) -> List[Dict]:
    out = []
    for g in rows:
        t = shots.get(str(g.get("id")))
        if t and weight and g.get("home_points") is not None and g.get("away_points") is not None:
            g = dict(g, home_points=(1 - weight) * g["home_points"] + weight * xg_of(t["home"]),
                     away_points=(1 - weight) * g["away_points"] + weight * xg_of(t["away"]))
        out.append(g)
    return out


def ratings(league: str, today: date, db_path: Optional[str] = None) -> Dict:
    """Fitted on the league's pool (D.pool_keys): a country's leagues and cups together (promoted sides, cup ties
    across divisions), and every member league for the continental cups -- that's how a Bundesliga side and a Ligue 1
    side get on one scale. Each match counts half goals, half shots-based expected goals (XG_WEIGHT)."""
    import model_store as MS
    since = (today - timedelta(days=HISTORY_DAYS)).isoformat()
    keys = D.pool_keys(league)
    rows = [g for k in keys for g in MS.load_results(k, since=since, db_path=db_path)]
    shots: Dict[str, Dict] = {}
    for k in keys:
        try:
            shots.update({str(r["id"]): r for r in MS.load_results(D.TEAM_CACHE.format(league=k), db_path=db_path)})
        except Exception:                                       # noqa: BLE001
            pass
    return M.fit(D.matches(blend_xg(rows, shots)), datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc))


def build(league: str, r: Dict, events: Sequence[Dict], now: datetime) -> List[Dict]:
    recs = []
    for ev in events:
        k = _ko(ev.get("commence_time"))
        if k is None or k <= now or k > window_end(now):          # today and tomorrow only
            continue
        hn, an = ev.get("home_team"), ev.get("away_team")
        px = D.prices(ev, hn, an)
        if px.get("best_home") is None and px.get("mkt_home") is None:
            continue
        h, a = team(r["attack"], hn), team(r["attack"], an)
        rd = M.read(r, h, a) if h and a else None
        rec = {"sport": league, "game_id": str(ev.get("id")), "kickoff": ev.get("commence_time"), "home": hn,
               "away": an, "rated": bool(rd), "line": px.get("home_spread"), "edge": None, "use": PASS, "why": WHY}
        rec.update(px)
        if rd:
            g = rd.pop("grid")
            rec.update({k: float(v) for k, v in rd.items()})
            rec["model_p"] = rec["p_home"]                       # calibration rows (home win vs not)
            if px.get("line_total") is not None:
                rec["p_over"] = round(M.total_outcome(g, px["line_total"])["win"], 4)
            if px.get("home_spread") is not None:
                o = M.handicap_outcome(g, px["home_spread"], "home")
                rec["p_ah_home"] = round(o["win"] / max(o["win"] + o["loss"], 1e-9), 4)
        rec["value"] = value_flags(rec)
        rec["edge"] = max((v["ev"] for v in rec["value"]), default=None)
        recs.append(rec)
    return recs


def value_flags(rec: Dict) -> List[Dict]:
    """Outcomes whose best US price beats the sharp no-vig chance by VALUE_EDGE (tracked, not tested yet)."""
    out = []
    for side, mk, price, book in (("home", "mkt_home", "best_home", "book_home"),
                                  ("draw", "mkt_draw", "best_draw", "book_draw"),
                                  ("away", "mkt_away", "best_away", "book_away")):
        p, d = rec.get(mk), _dec(rec.get(price))
        if p and d and p * d - 1 >= VALUE_EDGE:
            out.append({"market": "Moneyline", "side": side, "price": rec[price], "book": rec.get(book),
                        "fair": p, "ev": round(p * d - 1, 4)})
    if rec.get("mkt_over") is not None:
        for side, p in (("over", rec["mkt_over"]), ("under", 1 - rec["mkt_over"])):
            d = _dec(rec.get(f"{side}_price"))
            if d and p * d - 1 >= VALUE_EDGE:
                out.append({"market": "Total", "side": side, "price": rec[f"{side}_price"],
                            "book": rec.get(f"{side}_book"), "fair": p, "ev": round(p * d - 1, 4),
                            "line": rec["line_total"]})
    if rec.get("mkt_ah_home") is not None:
        for side, p in (("home", rec["mkt_ah_home"]), ("away", 1 - rec["mkt_ah_home"])):
            d = _dec(rec.get(f"spread_price_{side}"))
            if d and p * d - 1 >= VALUE_EDGE:
                out.append({"market": "Spread", "side": side, "price": rec[f"spread_price_{side}"],
                            "book": rec.get(f"spread_book_{side}"), "fair": p, "ev": round(p * d - 1, 4),
                            "line": rec["home_spread"] if side == "home" else -rec["home_spread"]})
    return out


def grade(league: str, results: Sequence[Dict], db_path: Optional[str] = None) -> int:
    import model_store as MS
    n = 0
    for p in MS.load_game_picks(league, ungraded=True, db_path=db_path):
        day = str(p.get("kickoff"))[:10]
        for g in results:
            if abs((date.fromisoformat(g["date"]) - date.fromisoformat(day)).days) > 1:
                continue
            if team([g["home_team"]], p["home"]) and team([g["away_team"]], p["away"]):
                hp, ap = g["home_points"], g["away_points"]
            elif team([g["home_team"]], p["away"]) and team([g["away_team"]], p["home"]):
                hp, ap = g["away_points"], g["home_points"]
            else:
                continue
            res = "home" if hp > ap else ("away" if ap > hp else "draw")
            if MS.grade_game_pick(league, p["game_id"], hp, ap, res, db_path=db_path):
                n += 1
            break
    return n


# --------------------------------------------------------------------------- logging + settling bets
TAG = "gl"


def bet_fields(p: Dict, market: str, side: str, line: Optional[float], odds: float, stake: float, real: bool,
               model_prob: Optional[float] = None) -> Dict:
    import betlog as B
    team_ = {"home": p["home"], "away": p["away"]}.get(side)
    label = team_ or ("Draw" if side == "draw" else side.title())
    return {"slate_date": str(p.get("kickoff"))[:10] if p.get("kickoff") else None, "sport": "SOCCER",
            "game": f"{p['away']} @ {p['home']}", "player": team_ or ("Draw" if side == "draw" else "Match total"),
            "market": market, "side": label, "line": line, "entry_odds": float(odds), "entry_odds_source": "manual",
            "model_prob": model_prob, "stake": float(stake), "is_real_bet": bool(real),
            "category": B.default_category("SOCCER", from_model=True), "notes": f"{TAG}:{p['sport']}:{p['game_id']}"}


def bet_result(bet: Dict, p: Dict) -> Optional[str]:
    """win / loss / push for a logged soccer bet; None until graded or for a quarter line (settle those by hand --
    the Bet Log has no half-win)."""
    fh, fa, res = p.get("final_home"), p.get("final_away"), p.get("result")
    if fh is None or fa is None or res is None:
        return None
    mk, side = bet.get("market"), str(bet.get("side"))
    line = bet.get("line")
    if line is not None and abs(float(line) * 2 - round(float(line) * 2)) > 1e-9:
        return None
    if mk == "Moneyline":
        pick = "draw" if side.lower() == "draw" else ("home" if side == p["home"] else "away")
        return "win" if pick == res else "loss"
    if mk == "Total":
        d = fh + fa - float(line)
        return "push" if d == 0 else ("win" if (d > 0) == (side.lower() == "over") else "loss")
    if mk == "Spread":
        d = (fh - fa if side == p["home"] else fa - fh) + float(line)
        return "push" if d == 0 else ("win" if d > 0 else "loss")
    return None


def settle_logged(league: str, db_path: Optional[str] = None) -> int:
    import betlog as B
    import model_store as MS
    graded = {p["game_id"]: p for p in MS.load_game_picks(league, db_path=db_path) if p.get("result")}
    n = 0
    for b in [x for x in B.list_bets() if not x.get("result")]:
        link = next((t.strip() for t in str(b.get("notes") or "").split(",")
                     if t.strip().startswith(f"{TAG}:{league}:")), None)
        if not link:
            continue
        p = graded.get(link.split(":", 2)[2])
        r = bet_result(b, p) if p else None
        if r:
            B.update_bet(int(b["id"]), result=r)
            n += 1
    return n


# --------------------------------------------------------------------------- what the tables show (Nov 13)
def _name(p: Dict, side: str) -> str:
    return {"home": p["home"], "away": p["away"], "draw": "Draw"}[side]


def projected(p: Dict) -> str:
    """The goals model's most likely result, e.g. "Arsenal 52% · most likely score 2-1" -- the projected score rounds the xG."""
    if p.get("p_home") is None:
        return "not rated yet"
    probs = {"home": p["p_home"], "draw": p["p_draw"], "away": p["p_away"]}
    s = max(probs, key=probs.get)
    score = ""
    if p.get("xg_home") is not None:                            # Dec 2 re-scrub: the pick's own goals first ("2-1"
        h, a = round(p["xg_home"]), round(p["xg_away"])         # read as a loss when the pick was the away side)
        score = f" · most likely score {max(h, a)}-{min(h, a)}" if s != "away" else f" · most likely score {a}-{h}"
        if s == "home":
            score = f" · most likely score {h}-{a}"
    return f"{_name(p, s)} {probs[s]:.0%}{score}"


def market(p: Dict) -> str:
    """The market's favourite: Pinnacle's no-vig chance, else the US books' average."""
    if p.get("mkt_home") is None:
        return "no odds feed" if p.get("unpriced") else "—"
    probs = {"home": p["mkt_home"], "draw": p["mkt_draw"], "away": p["mkt_away"]}
    s = max(probs, key=probs.get)
    return f"{_name(p, s)} {probs[s]:.0%}" + ("" if p.get("sharp") else " (US avg)")


# --------------------------------------------------------------------------- the record
def dedupe(picks: Sequence[Dict]) -> List[Dict]:
    """One record per match: a model-only record (espn:...) gives way to a priced one for the same teams and day."""
    priced = [p for p in picks if not str(p.get("game_id")).startswith("espn:")]
    out = list(priced)
    for p in picks:
        if not str(p.get("game_id")).startswith("espn:"):
            continue
        day = str(p.get("kickoff"))[:10]
        if any(str(q.get("kickoff"))[:10] == day and team([q["home"]], p["home"]) and team([q["away"]], p["away"])
               for q in priced):
            continue
        out.append(p)
    return out


def record(picks: Sequence[Dict]) -> Dict:
    """How the model's favourite and the 📈 flags have done on graded matches."""
    g = [p for p in dedupe(picks) if p.get("result") in ("home", "draw", "away")]
    fav_n = fav_w = 0
    said = 0.0
    for p in g:
        if p.get("p_home") is None:
            continue
        probs = {"home": p["p_home"], "draw": p["p_draw"], "away": p["p_away"]}
        f = max(probs, key=probs.get)
        fav_n += 1
        fav_w += f == p["result"]
        said += probs[f]
    vn = vw = 0
    units = 0.0
    for p in g:
        for v in p.get("value") or []:
            if v["market"] != "Moneyline":
                continue
            vn += 1
            won = v["side"] == p["result"]
            vw += won
            units += (_dec(v["price"]) - 1) if won else -1
    return {"graded": len(g), "fav": (fav_w, fav_n), "fav_said": (said / fav_n) if fav_n else None,
            "value": (vw, vn), "value_units": round(units, 2)}


def window_end(now: datetime) -> datetime:
    """Nov 13 (owner): soccer covers today and tomorrow (New York days) only -- US evening games and Europe's next
    morning -- never three days out. Returns midnight New York at the end of tomorrow, in UTC."""
    import pytz
    et = pytz.timezone("US/Eastern")
    d = now.astimezone(et).date() + timedelta(days=2)
    return et.localize(datetime(d.year, d.month, d.day)).astimezone(timezone.utc)


def _ko(x) -> Optional[datetime]:
    try:
        k = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except ValueError:
        return None
    return k if k.tzinfo else k.replace(tzinfo=timezone.utc)


ODDS_EVERY_H = 6          # re-price a league at most every 6 hours ...
ODDS_SOON_H = 12          # ... unless a match kicks off within 12 hours (then every run)


def odds_due(fixtures: Sequence[Dict], last: Optional[str], now: datetime) -> bool:
    ks = []
    for f in fixtures:
        try:
            ks.append(datetime.fromisoformat(str(f["kickoff"]).replace("Z", "+00:00")))
        except (KeyError, ValueError):
            continue
    ks = [k if k.tzinfo else k.replace(tzinfo=timezone.utc) for k in ks]
    ks = [k for k in ks if now < k <= window_end(now)]
    if not ks:
        return False
    if any(k <= now + timedelta(hours=ODDS_SOON_H) for k in ks) or not last:
        return True
    try:
        t = datetime.fromisoformat(str(last))
    except ValueError:
        return True
    return (now - t).total_seconds() >= ODDS_EVERY_H * 3600


def schedule_build(league: str, r: Dict, fixtures: Sequence[Dict], now: datetime, priced: Sequence[Dict]) -> List[Dict]:
    """Fixtures without a price (no odds feed for the league, or the books haven't posted): the model's read only."""
    have = [(x["home"], x["away"]) for x in priced]
    recs = []
    for f in fixtures:
        if str(f.get("kickoff")) <= now.isoformat()[:19]:
            continue
        if any(team([h], f["home"]) and team([a], f["away"]) for h, a in have):
            continue
        h, a = team(r["attack"], f["home"]), team(r["attack"], f["away"])
        rd = M.read(r, h, a, f.get("neutral", False)) if h and a else None
        rec = {"sport": league, "game_id": f"espn:{f['id']}", "kickoff": f["kickoff"], "home": f["home"],
               "away": f["away"], "rated": bool(rd), "line": None, "edge": None, "use": PASS, "why": WHY,
               "unpriced": True, "value": []}
        if rd:
            rd.pop("grid")
            rec.update({k: float(v) for k, v in rd.items()})
            rec["model_p"] = rec["p_home"]
        recs.append(rec)
    return recs


def capture(league: str, api_key: str, fetch: Callable = D._http, now: Optional[datetime] = None,
            db_path: Optional[str] = None) -> Dict:
    import model_store as MS
    now = now or datetime.now(timezone.utc)
    added = D.refresh(league, now.date(), fetch, db_path)
    import pytz
    fixtures = D.espn_fixtures(league, now.astimezone(pytz.timezone("US/Eastern")).date(), 2, fetch)
    fixtures = [f for f in fixtures if (_ko(f.get("kickoff")) or now) > now and _ko(f.get("kickoff")) <= window_end(now)]
    recs, evs, rated = [], [], 0
    if fixtures:                                                # nothing today or tomorrow: no fit, no odds call
        try:                                                    # Nov 14: team shots for the xG half of the ratings
            D.cache_team_stats(league, MS.load_results(league, since=(now.date() - timedelta(days=HISTORY_DAYS)).isoformat(),
                                                       db_path=db_path), fetch, db_path, limit=60)
        except Exception:                                       # noqa: BLE001
            pass
        r = ratings(league, now.date(), db_path)
        rated = len(r["attack"])
        key = f"soccer_odds_at:{league}"
        last = MS.get_setting(key) if db_path is None else None
        if api_key and D.LEAGUES[league].get("odds") and odds_due(fixtures, last, now):
            evs = D.fetch_odds(league, api_key, fetch)
            if db_path is None:
                MS.save_setting(key, now.isoformat())
        recs = build(league, r, evs, now)
        already = [x for x in MS.load_game_picks(league, ungraded=True, db_path=db_path)
                   if not str(x.get("game_id")).startswith("espn:")]          # priced on an earlier run
        recs += schedule_build(league, r, fixtures, now, recs + already)
    saved = MS.save_game_picks(recs, db_path=db_path)
    graded = grade(league, MS.load_results(league, since=(now.date() - timedelta(days=10)).isoformat(),
                                           db_path=db_path), db_path)
    try:
        settled = settle_logged(league, db_path)
    except Exception:                                           # noqa: BLE001
        settled = 0
    try:
        import soccer_props as SPR
        settled += SPR.settle_props(league, db_path, fetch)
    except Exception:                                           # noqa: BLE001
        pass
    return {"archive_added": added, "teams_rated": rated, "fixtures": len(fixtures), "events": len(evs),
            "priced": len([x for x in recs if not x.get("unpriced")]), "model_only": len([x for x in recs if x.get("unpriced")]),
            "flags": sum(len(x["value"]) for x in recs), "saved": saved, "graded": graded, "bets_settled": settled}


def main(argv=None) -> int:
    api = os.environ.get("ODDS_API_KEY", "")
    which = (argv or sys.argv[1:] or [",".join(D.LEAGUES)])[0].split(",")
    # the European cups are rated on every league's results: refresh the domestic leagues first
    which = sorted(which, key=lambda k: D.LEAGUES.get(k, {}).get("pool") in ("europe", "conmebol"))
    slate = {}
    for s in which:
        if s not in D.LEAGUES:
            continue
        try:
            out = capture(s, api)
        except Exception as exc:                                # noqa: BLE001 -- one league never stops the rest
            out = {"error": f"{type(exc).__name__}: {exc}"}
        if out.get("fixtures"):
            slate[s] = out["fixtures"]
        print(s, out)
    save_slate(slate)
    return 0


SLATE_KEY = "soccer_slate"


def save_slate(leagues: Dict[str, int], save=None) -> None:
    """Which leagues have matches today or tomorrow -- the Soccer Lab and Live Games show only these."""
    import model_store as MS
    (save or MS.save_setting)(SLATE_KEY, {"at": datetime.now(timezone.utc).isoformat(), "leagues": leagues})


def slate_leagues(get=None) -> Optional[List[str]]:
    """Leagues with a match today or tomorrow (None before the first capture: show every league)."""
    import model_store as MS
    try:
        v = (get or MS.get_setting)(SLATE_KEY)
    except Exception:                                           # noqa: BLE001
        return None
    if not isinstance(v, dict):
        return None
    return [k for k in D.LEAGUES if k in (v.get("leagues") or {})]


if __name__ == "__main__":
    sys.exit(main())
