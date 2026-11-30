"""
postgame.py — the Postgame Review: grade what the model said at kickoff against the box score, say WHY each miss
missed, and suggest adjustments from the patterns (Oct 30, after the Packers-Panthers review).

    snapshots (model_store)  +  ESPN box scores  ->  graded props
    graded props             ->  Use-tag record, model-side record, misses by cause
    many graded days         ->  suggestions: a market (or slot) projecting consistently high / low -> an approvable
                                 multiplier (model_tuning); Use-tag, market-gap and cause patterns -> advice

Causes (a miss only):
  Didn't play        no box-score line (void -- not graded)
  Usage absorbed     an Under on a player a fresh absence moved (usage bump / top option), volume 10%+ above the call
  Role change        volume off 25%+ on a player the model flagged (back from injury, filling in, promoted)
  Volume             volume (targets / carries / attempts / minutes) off 25%+ with no role flag -- a model gap
  Blowout            a game decided by 17+ -- script, partly the model
  Player             volume within 25% of the projection: he got the chances and didn't convert -- variance
Kicking / defensive props have no volume to check: Blowout or Player.

PURE apart from the fetchers, which take an injectable `fetch(url, params)` for tests.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import props_engine as PE

ESPN = {"NFL": "https://site.api.espn.com/apis/site/v2/sports/football/nfl",
        "NCAAF": "https://site.api.espn.com/apis/site/v2/sports/football/college-football",
        "NBA": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba",
        # Oct 31: NHL and college basketball join the review (and the Bet Log's auto-settle).
        "NCAAMB": "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball",
        "NHL": "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl"}
FAMILY = {"NFL": "football", "NCAAF": "football", "NBA": "basketball", "NCAAMB": "basketball", "NHL": "hockey"}
SCOREBOARD_GROUPS = {"NCAAF": 80, "NCAAMB": 50}     # FBS / Division I -- without it ESPN lists only featured games
NFLVERSE_TO_ESPN = {"LA": "LAR", "WAS": "WSH"}
VOLUME_MISS = 0.25
BLOWOUT = 17
CAUSE_ROLE, CAUSE_VOLUME, CAUSE_BLOWOUT, CAUSE_PLAYER = "Role change", "Volume", "Blowout", "Player"
CAUSE_USAGE = "Usage absorbed"
MODEL_CAUSES = (CAUSE_ROLE, CAUSE_VOLUME, CAUSE_USAGE)
# Oct 31: Bane's minutes went 33 -> 39 (+18%) with Suggs out and his Under missed by 8 -- under the 25% volume bar,
# so it was blamed on "Player". An Under on a player a fresh absence moved, whose volume came in USAGE_MISS+ above
# the call, is the model under-sizing the bump.
USAGE_MISS = 0.10
STAR_OUT_WORDS = ("usage bump", "freshly out")
ROLE_WORDS = ("back", "↑", "fills", "promot", "next man", "missed", "last season blended")
# suggestions
MIN_MARKET_N = 15
MIN_SLOT_N = 12
MARKET_BIAS = 0.08
SLOT_BIAS = 0.12
STEP = 0.5                       # move halfway toward what the results say
SUGGEST_RANGE = (0.90, 1.10)     # one approval moves a market at most 10%


def _http(url: str, params: Optional[Dict] = None) -> Optional[Dict]:
    import requests
    try:
        r = requests.get(url, params=params or {}, timeout=15, headers={"User-Agent": "H2Sports/1.0"})
        return r.json() if r.ok else None
    except Exception:                                           # noqa: BLE001
        return None


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _pair(text) -> Tuple[float, float]:
    """'23/41' or '6-33' -> (23, 41)."""
    parts = re.split(r"[/-]", str(text or ""))
    return (_num(parts[0]), _num(parts[1]) if len(parts) > 1 else 0.0)


def _norm(s) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", "", str(s or "").lower()).split())


# --------------------------------------------------------------------------- box scores
_FOOTBALL = {  # group name -> {label: our stat (or a callable(text) -> {stat: value})}
    "passing": {"C/ATT": lambda t: dict(zip(("pass_cmp", "pass_att"), _pair(t))), "YDS": "pass_yds", "TD": "pass_td",
                "INT": "pass_int", "SACKS": lambda t: {"sacked": _pair(t)[0]}},
    "rushing": {"CAR": "rush_att", "YDS": "rush_yds", "TD": "rush_td"},
    "receiving": {"REC": "rec", "YDS": "rec_yds", "TD": "rec_td", "TGTS": "tgt"},
    "defensive": {"TOT": "tkl", "SOLO": "tkl_solo", "SACKS": "sacks"},
    "interceptions": {"INT": "def_int"},
    "kicking": {"FG": lambda t: dict(zip(("fg_made", "fg_att"), _pair(t))),
                "XP": lambda t: dict(zip(("pat_made", "pat_att"), _pair(t))), "PTS": "kick_pts"},
}


def football_box(summary: Optional[Dict]) -> Dict:
    """ESPN football summary -> {"teams": {team abbreviation: {normalized name: stats}}, "ids": {abbr: team id},
    "score": {abbr: points}, "final": bool}. Every player who shows up anywhere in the box gets every stat (0 when
    his group is missing -- a receiver with no catch still played)."""
    out = {"teams": {}, "ids": {}, "score": {}, "final": False, "aliases": {}}
    if not summary:
        return out
    box = summary.get("boxscore") or {}
    for team in box.get("players") or []:
        t = team.get("team") or {}
        abbr = t.get("abbreviation")
        if not abbr:
            continue
        out["ids"][abbr] = t.get("id")
        for a in _aliases(t):                    # "baylor", "baylor bears", "bay", ... -> "BAY"
            out["aliases"].setdefault(a, abbr)
        players: Dict[str, Dict] = out["teams"].setdefault(abbr, {})
        for grp in team.get("statistics") or []:
            spec = _FOOTBALL.get(grp.get("name"))
            labels = grp.get("labels") or []
            for a in grp.get("athletes") or []:
                name = _norm(PE.norm_name((a.get("athlete") or {}).get("displayName")))
                if not name:
                    continue
                st = players.setdefault(name, {"_name": (a.get("athlete") or {}).get("displayName")})
                if not spec:
                    continue
                for lab, val in zip(labels, a.get("stats") or []):
                    how = spec.get(lab)
                    if how is None:
                        continue
                    if callable(how):
                        st.update(how(val))
                    else:
                        st[how] = _num(val)
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    for c in comp.get("competitors") or []:
        abbr = (c.get("team") or {}).get("abbreviation")
        if abbr:
            out["score"][abbr] = _num(c.get("score"))
    out["final"] = bool((((comp.get("status") or {}).get("type") or {}).get("completed")))
    out["plays"] = _play_text(summary)
    return out


def _play_text(summary: Dict) -> str:
    """Every play's text, normalized, one " | " between plays (Nov 29). A receiver who was targeted but never caught
    a pass is in no box-score group, only in the plays ("pass incomplete to Marcel Williams")."""
    texts = []
    drives = summary.get("drives") or {}
    for d in (drives.get("previous") or []) + ([drives["current"]] if isinstance(drives.get("current"), dict) else []):
        for pl in d.get("plays") or []:
            texts.append(pl.get("text"))
    for pl in summary.get("scoringPlays") or []:
        texts.append(pl.get("text"))
    return " | ".join(_norm(t) for t in texts if t)


def in_plays(box: Dict, player: str) -> bool:
    """True when the player's full name appears in the game's play-by-play (football only). Full names only: an
    initial-and-surname match ("M.Williams") could be someone else."""
    name = _norm(PE.norm_name(player))
    plays = (box or {}).get("plays") or ""
    if len(name.split()) < 2 or not plays:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", plays) is not None


_BASKETBALL = {"MIN": "min", "PTS": "pts", "REB": "reb", "AST": "ast", "STL": "stl", "BLK": "blk", "TO": "tov",
               "3PT": lambda t: {"fg3m": _pair(t)[0]}}


def basketball_box(summary: Optional[Dict]) -> Dict:
    """ESPN basketball summary -> the same shape as football_box, keyed by team id (as text). DNPs are left out."""
    out = {"teams": {}, "ids": {}, "score": {}, "final": False}
    if not summary:
        return out
    for team in (summary.get("boxscore") or {}).get("players") or []:
        t = team.get("team") or {}
        tid = str(t.get("id") or "")
        if not tid:
            continue
        out["ids"][t.get("abbreviation") or tid] = tid
        players = out["teams"].setdefault(tid, {})
        for grp in team.get("statistics") or []:
            labels = grp.get("labels") or []
            for a in grp.get("athletes") or []:
                if a.get("didNotPlay") or not a.get("stats"):
                    continue
                name = _norm(PE.norm_name((a.get("athlete") or {}).get("displayName")))
                st = players.setdefault(name, {"_name": (a.get("athlete") or {}).get("displayName")})
                for lab, val in zip(labels, a.get("stats") or []):
                    how = _BASKETBALL.get(lab)
                    if how is None:
                        continue
                    if callable(how):
                        st.update(how(val))
                    else:
                        st[how] = _num(val)
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    for c in comp.get("competitors") or []:
        tid = str((c.get("team") or {}).get("id") or "")
        if tid:
            out["score"][tid] = _num(c.get("score"))
    out["final"] = bool((((comp.get("status") or {}).get("type") or {}).get("completed")))
    return out


# ESPN's NHL box: read by `keys`, never labels -- the column LABELLED "SOG" is shootout goals; shots on goal is
# "S" (key shotsTotal). Same trap nhl_engine.parse_summary documents.
_HOCKEY_SKATER = {"goals": "g", "assists": "a", "shotsTotal": "sog", "blockedShots": "blk", "timeOnIce": "toi"}
_HOCKEY_GOALIE = {"saves": "saves", "shotsAgainst": "sa", "goalsAgainst": "ga", "timeOnIce": "toi"}


def _minutes(text) -> float:
    """'18:42' -> 18.7 (ice time)."""
    parts = str(text or "").split(":")
    try:
        return float(parts[0]) + (float(parts[1]) / 60 if len(parts) > 1 else 0.0)
    except ValueError:
        return 0.0


def hockey_box(summary: Optional[Dict]) -> Dict:
    """ESPN NHL summary -> the same shape as basketball_box (keyed by team id as text). Skaters get g, a, pts, sog,
    blk, toi; goalies get saves, sa, ga, toi. Players with no ice time are left out (scratches)."""
    out = {"teams": {}, "ids": {}, "score": {}, "final": False}
    if not summary:
        return out
    for team in (summary.get("boxscore") or {}).get("players") or []:
        t = team.get("team") or {}
        tid = str(t.get("id") or "")
        if not tid:
            continue
        out["ids"][t.get("abbreviation") or tid] = tid
        players = out["teams"].setdefault(tid, {})
        for grp in team.get("statistics") or []:
            goalie = grp.get("name") == "goalies"
            spec = _HOCKEY_GOALIE if goalie else _HOCKEY_SKATER
            keys = grp.get("keys") or []
            for a in grp.get("athletes") or []:
                vals = dict(zip(keys, a.get("stats") or []))
                toi = _minutes(vals.get("timeOnIce"))
                if toi <= 0:
                    continue
                name = _norm(PE.norm_name((a.get("athlete") or {}).get("displayName")))
                st = players.setdefault(name, {"_name": (a.get("athlete") or {}).get("displayName")})
                for k, ours in spec.items():
                    if k in vals:
                        st[ours] = toi if k == "timeOnIce" else _num(vals[k])
                if not goalie:
                    st["pts"] = st.get("g", 0.0) + st.get("a", 0.0)
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    for c in comp.get("competitors") or []:
        tid = str((c.get("team") or {}).get("id") or "")
        if tid:
            out["score"][tid] = _num(c.get("score"))
    out["final"] = bool((((comp.get("status") or {}).get("type") or {}).get("completed")))
    return out


def _aliases(team: Dict) -> set:
    vals = {team.get("abbreviation"), team.get("displayName"), team.get("shortDisplayName"), team.get("location"),
            team.get("name"), str(team.get("id") or "")}
    return {_norm(v) for v in vals if v}


BOX_WORKERS = 8                  # box scores fetched at once (ESPN's public API)
PRO_NICKNAMES = ("NBA", "WNBA", "NFL", "NHL", "MLB")       # nicknames are unique only in the pro leagues


def _is(name: str, aliases: set, nick: bool = True) -> bool:
    """Our team name is one of ESPN's names for the team -- or ends in ESPN's nickname for it. Nov 30 (3 AM audit):
    ESPN calls the Clippers "LA Clippers", the boards "Los Angeles Clippers", so that game never graded or settled."""
    return name in aliases or (nick and any(len(x) > 3 and not x.isdigit() and name.endswith(" " + x)
                                            for x in aliases))


def _team_alias(sport: str, team) -> str:
    t = str(team or "")
    if sport == "NFL":
        t = NFLVERSE_TO_ESPN.get(t, t)
    return _norm(t)


def fetch_results(sport: str, slate_date: str, games: Sequence[Tuple[str, str]],
                  fetch: Callable = _http) -> Dict[Tuple[str, str], Dict]:
    """{(team, opp) as snapshots store them: box} for the games of one date. `games` = [(team, opp)]."""
    base = ESPN.get(sport)
    if not base:
        return {}
    params = {"dates": slate_date.replace("-", ""), "limit": 400}
    if sport in SCOREBOARD_GROUPS:
        params["groups"] = SCOREBOARD_GROUPS[sport]
    board = fetch(f"{base}/scoreboard", params) or {}
    events = []
    for ev in board.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        teams = [c.get("team") or {} for c in comp.get("competitors") or []]
        events.append((ev.get("id"), [_aliases(t) for t in teams]))
    parse = {"basketball": basketball_box, "hockey": hockey_box}.get(FAMILY.get(sport), football_box)
    out: Dict[Tuple[str, str], Dict] = {}
    want: Dict[Tuple[str, str], str] = {}
    nk = sport in PRO_NICKNAMES
    for team, opp in dict.fromkeys(games):
        a, b = _team_alias(sport, team), _team_alias(sport, opp)
        for eid, al in events:
            if len(al) == 2 and ((_is(a, al[0], nk) and _is(b, al[1], nk)) or (_is(a, al[1], nk) and _is(b, al[0], nk))):
                want[(team, opp)] = eid
                break
    # Nov 30 (Postgame Review: 41 of its 47 s cold were these box scores, fetched one after another): the games'
    # summaries are fetched side by side.
    eids = list(dict.fromkeys(want.values()))
    cache: Dict[str, Dict] = {}
    if len(eids) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(BOX_WORKERS, len(eids))) as pool:
            for eid, raw in zip(eids, pool.map(lambda e: fetch(f"{base}/summary", {"event": e}), eids)):
                cache[eid] = parse(raw)
    else:
        for eid in eids:
            cache[eid] = parse(fetch(f"{base}/summary", {"event": eid}))
    for k, eid in want.items():
        out[k] = cache[eid]
    return out


def _team_key(sport: str, box: Dict, team) -> Optional[str]:
    """The box's key for a snapshot's team (abbreviation for football, id for basketball)."""
    t = str(team or "")
    if FAMILY.get(sport) in ("basketball", "hockey"):
        return t if t in box["teams"] else None
    t = NFLVERSE_TO_ESPN.get(t, t) if sport == "NFL" else t
    if t in box["teams"]:
        return t
    nt = _norm(t)
    for abbr in box["teams"]:
        if _norm(abbr) == nt:
            return abbr
    # College snapshots carry the school name ("Baylor", "Kent State"), the box keys ESPN's abbreviation ("BAY",
    # "KENT"). Before Oct 31 only schools whose name IS the abbreviation (UCF, LSU, SMU...) matched, so ~80% of
    # college props were voided. Match on ESPN's own names for the team as well.
    abbr = (box.get("aliases") or {}).get(nt)
    return abbr if abbr in box["teams"] else None


# --------------------------------------------------------------------------- grading
def stat_value(sport: str, market: str, stats: Dict) -> Optional[float]:
    if FAMILY.get(sport) == "hockey":
        import hockey_props as HP
        m = HP.MARKETS.get(market)
        return None if not m or m["stat"] not in stats else _num(stats[m["stat"]])
    if FAMILY.get(sport) == "basketball":
        import player_props as PPR
        if market in PPR.MARKETS:
            return PPR.market_value(stats, market)
        # Nov 16: bets logged from the pick pages carry the display name ("Reb+Ast", "Blocks+Steals", "Turnovers")
        import basketball_markets as BM
        key = BM.EXTRA_DISPLAY_TO_STAT.get(market) or BM.EXTRA_STAT_KEY.get(market)
        parts = BM.COMBOS.get(key, (key,)) if key else ()
        if not parts or any(p not in stats for p in parts):
            return None
        return float(sum(_num(stats[p]) or 0.0 for p in parts))
    import football_props as FP
    market = FP.canonical_market(market)                  # Nov 28: "Passing Yards" grades as Pass Yards
    return FP.market_value(stats, market) if market in FP.MARKETS else None


def actual_volume(sport: str, market: str, stats: Dict) -> Optional[float]:
    if FAMILY.get(sport) == "hockey":                     # ice time for skaters, shots faced for a goalie's saves
        key = "sa" if market == "Saves" else "toi"
        return _num(stats.get(key)) if key in stats else None
    if FAMILY.get(sport) == "basketball":
        return _num(stats.get("min")) if "min" in stats else None
    import football_props as FP
    m = FP.MARKETS.get(FP.canonical_market(market)) or {}
    kind = m.get("opp")
    if kind in (None, "none"):
        return None
    return FP.opportunity(stats, kind, True)


def cause(rec: Dict, margin: Optional[float]) -> Optional[str]:
    """Why a graded miss missed (None for a hit / push / void)."""
    if rec.get("result") != "miss":
        return None
    flags = " ".join(json.loads(rec.get("flags") or "[]")).lower() if isinstance(rec.get("flags"), str) else \
        " ".join(rec.get("flags") or []).lower()
    pv, av = rec.get("proj_opp"), rec.get("actual_opp")
    if ((rec.get("side") or "Over") == "Under" and any(w in flags for w in STAR_OUT_WORDS)
            and (not pv or av is None or av / pv >= 1 + USAGE_MISS)):
        return CAUSE_USAGE
    if pv and av is not None and pv > 0:
        r = av / pv
        helped = (r > 1) == ((rec.get("side") or "Over") == "Over")     # the volume swing favored the bet anyway
        if abs(r - 1) >= VOLUME_MISS and not helped:
            if any(w in flags for w in ROLE_WORDS):
                return CAUSE_ROLE
            if margin is not None and abs(margin) >= BLOWOUT:
                return CAUSE_BLOWOUT
            return CAUSE_VOLUME
        return CAUSE_PLAYER
    if margin is not None and abs(margin) >= BLOWOUT:
        return CAUSE_BLOWOUT
    return CAUSE_PLAYER


def _alias_name(want: str, roster: Dict) -> Optional[str]:
    """Nov 18 (research/void_check.py): a few graded props came back void because the book and the box score spell a
    first name differently (Josh / Joshua Metellus, Matt / Matthew Coleman, Dru / Andru Phillips). The box-score name
    with the same last name -- the only one on the team -- whose first name shares its first three letters, or one
    first name ending the other. Never a guess between two players."""
    parts = want.split()
    if len(parts) < 2:
        return None
    first, last = parts[0], parts[-1]
    cands = []
    for n in roster:
        q = n.split()
        if len(q) >= 2 and q[-1] == last:
            cands.append(n)
    if len(cands) != 1:
        return None
    f2 = cands[0].split()[0]
    if f2[:3] == first[:3] or f2.endswith(first) or first.endswith(f2):
        return cands[0]
    return None


def grade(snapshots: Sequence[Dict], results: Dict[Tuple[str, str], Dict]) -> List[Dict]:
    """Each snapshot + "actual", "result" (hit / miss / push / void / pending), "model_hit" (the projection's side),
    "actual_opp", "volume_ratio", "cause", "margin"."""
    out = []
    for s in snapshots:
        rec = dict(s)
        box = results.get((s.get("team"), s.get("opp")))
        rec.update(actual=None, result="pending", model_hit=None, actual_opp=None, volume_ratio=None, cause=None,
                   margin=None)
        if not box or not box.get("teams"):
            out.append(rec)
            continue
        if not box.get("final"):
            out.append(rec)
            continue
        tk = _team_key(s["sport"], box, s.get("team"))
        ok = None
        if tk is not None:
            ok = next((k for k in box["score"] if k != tk), None)
            if box["score"].get(tk) is not None and ok is not None:
                rec["margin"] = box["score"][tk] - box["score"][ok]
        roster = (box["teams"].get(tk) or {}) if tk is not None else {}
        stats = roster.get(_norm(PE.norm_name(s.get("player"))))
        if stats is None:
            stats = roster.get(_alias_name(_norm(PE.norm_name(s.get("player"))), roster) or "")
        if stats is None:
            rec["result"] = "void"
            out.append(rec)
            continue
        val = stat_value(s["sport"], s["market"], stats)
        if val is None:
            rec["result"] = "void"
            out.append(rec)
            continue
        line, side = float(s["line"]), s.get("side") or "Over"
        thr = PE.threshold(line)
        rec["actual"] = val
        if s.get("bet_line") is not None:                     # Nov 18: the bet tag's own line and side
            bthr = PE.threshold(float(s["bet_line"]))
            rec["bet_result"] = "push" if val == bthr else \
                ("hit" if ((val > bthr) == ((s.get("bet_side") or "Over") == "Over")) else "miss")
        if val == thr:
            rec["result"] = "push"
        else:
            rec["result"] = "hit" if ((val > thr) == (side == "Over")) else "miss"
        if s.get("projection") is not None and val != thr:
            rec["model_hit"] = (val > thr) == (float(s["projection"]) > thr)
        av = actual_volume(s["sport"], s["market"], stats)
        rec["actual_opp"] = av
        if av is not None and s.get("proj_opp"):
            rec["volume_ratio"] = av / float(s["proj_opp"])
        rec["cause"] = cause(rec, rec["margin"])
        out.append(rec)
    return out


# --------------------------------------------------------------------------- summaries
def as_tagged(r: Dict) -> Dict:
    """Nov 18: a prop that carried a bet tag at any point is graded as that FIRST bet tag, at the line and side it had
    then (what a member saw when he'd have bet it) -- before, a 10am 🎯 Single that drifted to No edge by tip-off was
    counted as No edge and the Single's record never saw it. Props saved before Nov 18 have no entry and keep their
    last tag."""
    if r.get("bet_use_tag") and r.get("bet_result") is not None:
        return dict(r, use_tag=r["bet_use_tag"], side=r.get("bet_side") or r.get("side"), result=r["bet_result"],
                    chance=r.get("bet_chance") if r.get("bet_chance") is not None else r.get("chance"))
    return r


def use_record(graded: Sequence[Dict]) -> List[Dict]:
    """Per Use tag: graded, hits, hit rate, the average chance the model gave."""
    out = []
    graded = [as_tagged(r) for r in graded]
    for tag in (PE.USE_BOTH, PE.USE_PARLAY, PE.USE_SINGLE, PE.USE_WATCH, PE.USE_PASS):
        g = [r for r in graded if PE.norm_use(r.get("use_tag")) == tag and r["result"] in ("hit", "miss")]
        if not g:
            continue
        hits = sum(r["result"] == "hit" for r in g)
        ch = [r["chance"] for r in g if r.get("chance") is not None]
        out.append({"Use": tag, "Graded": len(g), "Hits": hits, "Hit rate": hits / len(g),
                    "Model said": (sum(ch) / len(ch)) if ch else None})
    return out


def side_record(graded: Sequence[Dict]) -> List[Dict]:
    """Nov 17 (owner: "how the model is doing on over vs under, to drive some credibility"): the model's called side,
    Over vs Under -- every read, and the bet-tagged ones -- hits / graded."""
    out = []
    graded = [as_tagged(r) for r in graded]
    for side in ("Over", "Under"):
        g = [r for r in graded if r.get("side") == side and r.get("result") in ("hit", "miss")]
        b = [r for r in g if not PE.is_pass(r.get("use_tag")) and PE.norm_use(r.get("use_tag")) in
             (PE.USE_BOTH, PE.USE_PARLAY, PE.USE_SINGLE)]
        out.append({"Side": side, "Graded": len(g), "Hits": sum(r["result"] == "hit" for r in g),
                    "Bet graded": len(b), "Bet hits": sum(r["result"] == "hit" for r in b)})
    return out


def line_record(graded: Sequence[Dict]) -> List[Dict]:
    """Nov 25 (PropSeason scrub item 6, their "Line History"): how often the book's posted line went over, per market --
    every graded read, whatever the model said. A check on the market, not on the model: over 50% means the books set
    that market low. Each player-market counted once per slate (the snapshot's line). Pushes are left out of the rate."""
    by: Dict[str, Dict] = {}
    seen = set()
    for r in graded:
        if r.get("actual") is None or r.get("line") is None or r.get("result") not in ("hit", "miss", "push"):
            continue
        k = (r.get("slate_date") or r.get("date"), r.get("player"), r.get("market"))
        if k in seen:
            continue
        seen.add(k)
        thr = float(r["line"])                                  # a whole-number line that lands exactly is a push
        m = by.setdefault(r.get("market") or "?", {"over": 0, "under": 0, "push": 0, "diff": 0.0, "n": 0})
        v = float(r["actual"])
        m["over" if v > thr else "under" if v < thr else "push"] += 1
        m["diff"] += v - float(r["line"])
        m["n"] += 1
    out = []
    for mk, m in by.items():
        dec = m["over"] + m["under"]
        if not dec:
            continue
        out.append({"Market": mk, "Lines": m["n"], "Went over": m["over"], "Went under": m["under"],
                    "Pushes": m["push"], "Over rate": m["over"] / dec, "Avg vs line": m["diff"] / m["n"]})
    return sorted(out, key=lambda x: -x["Lines"])


def lock_record(graded: Sequence[Dict]) -> Optional[Dict]:
    """The 🔒 Most probable picks (Best Bets' lock: 60%+ chance, 15%+ cushion, books not far off) as one row in
    use_record's shape, plus profit per $1 at the posted price where one was saved. None when none were graded."""
    g = [r for r in graded if r.get("result") in ("hit", "miss")
         and PE.is_lock(r.get("chance"), r.get("cushion"), r.get("gap"), r.get("book"), ev=r.get("ev"))]
    if not g:
        return None
    hits = sum(r["result"] == "hit" for r in g)
    ch = [r["chance"] for r in g if r.get("chance") is not None]
    priced = [r for r in g if PE.decimal(r.get("price")) is not None]
    prof = (sum((PE.decimal(r["price"]) - 1) if r["result"] == "hit" else -1 for r in priced) / len(priced)
            if priced else None)
    import clv as _CLV                                          # Nov 20: the report card's needed + CLV
    cl = [_CLV.pick_clv(r) for r in g]
    return {"Use": PE.MOST_PROBABLE, "Graded": len(g), "Hits": hits, "Hit rate": hits / len(g),
            "Model said": (sum(ch) / len(ch)) if ch else None, "Profit per $1": prof, "Priced": len(priced),
            "Needed": (sum(1 / PE.decimal(r["price"]) for r in priced) / len(priced)) if priced else None,
            "CLV beat": cl.count("beat"), "CLV lost": cl.count("lost")}


def money_record(graded: Sequence[Dict]) -> Optional[Dict]:
    """Nov 19: the 💰 Money picks (props_engine.is_money) in use_record's shape, with profit per $1 at the price."""
    g = [r for r in graded if r.get("result") in ("hit", "miss") and PE.decimal(r.get("price")) is not None
         and PE.snapshot_is_money(r.get("sport"), r)]
    if not g:
        return None
    hits = sum(r["result"] == "hit" for r in g)
    ch = [r["chance"] for r in g if r.get("chance") is not None]
    prof = sum((PE.decimal(r["price"]) - 1) if r["result"] == "hit" else -1 for r in g) / len(g)
    need = sum(1 / PE.decimal(r["price"]) for r in g) / len(g)
    import clv as _CLV                                          # Nov 20: did the market move toward the pick?
    cl = [_CLV.pick_clv(r) for r in g]
    return {"Use": PE.MONEY_PICK, "Graded": len(g), "Hits": hits, "Hit rate": hits / len(g),
            "Model said": (sum(ch) / len(ch)) if ch else None, "Profit per $1": prof, "Priced": len(g),
            "Needed": need, "CLV beat": cl.count("beat"), "CLV lost": cl.count("lost"), "CLV same": cl.count("same")}


def model_record(graded: Sequence[Dict]) -> Tuple[int, int]:
    g = [r for r in graded if r.get("model_hit") is not None]
    return sum(1 for r in g if r["model_hit"]), len(g)


def cause_counts(graded: Sequence[Dict]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for r in graded:
        if r.get("cause"):
            out[r["cause"]] = out.get(r["cause"], 0) + 1
    return out


# --------------------------------------------------------------------------- suggestions
def _ratio(rows: Sequence[Dict]) -> Optional[float]:
    p = sum(float(r["projection"]) for r in rows)
    a = sum(float(r["actual"]) for r in rows)
    return a / p if p > 0 else None


# Nov 6: the two advice cards below used to judge by hit rate alone, and on Nov 6 both pointed the wrong way
# (research/advice_study.py, every graded read): 🎯 singles at +3-5% value were the BEST bucket in NBA, NFL and NCAAF
# (bigger "value" meant the model fighting the market, and losing), so raising the bar would have cut the winners;
# and the model's 62-72% "right" on big gaps was mostly short Unders -- following it at the posted prices lost money
# in every sport. They now judge by profit at the posted price before advising a change.
def _profit(rows) -> Optional[float]:
    priced = [r for r in rows if PE.decimal(r.get("price")) is not None]
    if not priced:
        return None
    return sum((PE.decimal(r["price"]) - 1) if r.get("result") == "hit" or r.get("y") else -1
               for r in priced) / len(priced)


def _value(r) -> Optional[float]:
    if r.get("ev") is not None:
        return r["ev"]
    d = PE.decimal(r.get("price"))
    return None if d is None or r.get("chance") is None else r["chance"] * d - 1


def _single_advice(graded, row) -> Dict:
    s = [r for r in graded if r.get("use_tag") == PE.USE_SINGLE and r.get("result") in ("hit", "miss")]
    lo = [r for r in s if (_value(r) or 0) < 0.05]
    hi = [r for r in s if (_value(r) or 0) >= 0.05]
    p_lo, p_hi = _profit(lo), _profit(hi)
    head = f"{row['Use']} plays hit {row['Hit rate']:.0%} over {row['Graded']}."
    if len(hi) >= 15 and len(lo) >= 15 and p_lo is not None and p_hi is not None and p_hi > p_lo + 0.03:
        return {"kind": "advice", "n": row["Graded"],
                "text": f"{head} Value +5%+ earned {p_hi:+.0%} per $1 vs {p_lo:+.0%} below it -- raise the edge a "
                        "single needs (+3% -> +5%)."}
    sides = {sd: [r for r in s if r.get("side") == sd] for sd in ("Over", "Under")}
    po, pu = _profit(sides["Over"]), _profit(sides["Under"])
    tail = ("" if p_lo is None or p_hi is None else
            f" Raising the edge wouldn't help: +5%+ earned {p_hi:+.0%} per $1, +3-5% earned {p_lo:+.0%}.")
    if len(sides["Over"]) >= 15 and po is not None and pu is not None and po < pu - 0.10:
        return {"kind": "advice", "n": row["Graded"],
                "text": f"{head} Over singles are the drain ({po:+.0%} per $1 over {len(sides['Over'])}; Unders "
                        f"{pu:+.0%}).{tail} The Over / Under calibration corrects this by itself each morning when it holds up "
                        "on held-out days (⚖️ Overs vs Unders shows it)."}
    return {"kind": "info", "n": row["Graded"], "text": f"{head}{tail} No rule change suggested yet."}


def _gap_advice(gaps, right) -> Dict:
    on_model = [dict(r, y=1 if r["model_hit"] else 0) for r in gaps
                if r.get("price") is not None and r.get("projection") is not None and r.get("line") is not None
                and ((r["projection"] > r["line"]) == (r.get("side") == "Over"))]
    prof = _profit(on_model)
    if prof is not None and len(on_model) >= 12 and prof > 0:
        return {"kind": "advice", "n": len(gaps),
                "text": f"When the line sat far from the projection the MODEL was right {right:.0%} of the time "
                        f"({len(gaps)} props), and following it earned {prof:+.0%} per $1 at the posted prices: "
                        "the news check may be too cautious -- give the model more vote."}
    money = "" if prof is None else f", but following it at the posted prices returned {prof:+.0%} per $1"
    return {"kind": "info", "n": len(gaps),
            "text": f"When the line sat far from the projection the model was right {right:.0%} of the time "
                    f"({len(gaps)} props){money} -- mostly short-priced Unders. Keep the news check as it is."}


# Nov 6: 23 NFL adjustments were suggested (and approved, twice) off one Sunday's games -- 85% of the graded NFL
# props came from Nov 1. Re-fitted leaving each slate out, most made the held-out slate WORSE, and their approved
# factors compounded each morning (x1.10 became x1.21 on the next suggestion). An adjustment is now suggested only
# when (1) at least HOLD_SLATES slates with HOLD_MIN_N+ props each ran the same way as the move, and (2) fitted
# without each slate in turn, it lowered the error on that held-out slate overall.
HOLD_SLATES = 2
HOLD_MIN_N = 5


def holds_up(rows: Sequence[Dict], step: float, by_game: bool = False) -> bool:
    """Leave-one-slate-out (by_game=True, Nov 15, NFL / college football: leave-one-GAME-out -- a weekly sport has
    few slates but a dozen-plus games in each)."""
    by: Dict[str, List[Dict]] = {}
    for r in rows:
        k = str(r.get("slate_date") or "")
        if by_game and k:
            k = f"{k}|{r.get('game') or ''}"
        by.setdefault(k, []).append(r)
    if "" in by and len(by) == 1:                                # undated rows (older callers): no slate check
        return True
    agree = 0
    for g in by.values():
        if len(g) >= HOLD_MIN_N:
            gr = _ratio(g)
            agree += 1 if gr is not None and (gr - 1) * (step - 1) > 0 else 0
    if agree < HOLD_SLATES:
        return False
    lo, hi = SUGGEST_RANGE
    before = after = 0.0
    for d, te in by.items():
        tr = [r for k, g in by.items() if k != d for r in g]
        tr_ratio = _ratio(tr) if tr else None
        if tr_ratio is None:
            continue
        m = max(lo, min(hi, 1 + STEP * (tr_ratio - 1)))
        before += sum(abs(r["actual"] - r["projection"]) for r in te)
        after += sum(abs(r["actual"] - r["projection"] * m) for r in te)
    return after < before


def suggestions(graded: Sequence[Dict], active: Optional[Dict[Tuple[str, str, str], float]] = None) -> List[Dict]:
    """[{"kind": "tuning" | "advice", "sport", "market", "slot", "factor", "n", "text"}] from graded props (all dates
    in the window). Tuning suggestions are approvable multipliers; advice needs a code change."""
    active = active or {}
    g = [r for r in graded if r.get("result") in ("hit", "miss", "push") and r.get("actual") is not None
         and r.get("projection") is not None]
    out: List[Dict] = []
    by_m: Dict[Tuple[str, str], List[Dict]] = {}
    for r in g:
        by_m.setdefault((r["sport"], r["market"]), []).append(r)
    for (sport, market), rows in sorted(by_m.items()):
        ratio = _ratio(rows)
        if ratio is None or len(rows) < MIN_MARKET_N or abs(ratio - 1) < MARKET_BIAS:
            continue
        step = 1 + STEP * (ratio - 1)
        lo, hi = SUGGEST_RANGE
        if not holds_up(rows, max(lo, min(hi, step))):
            continue
        f = max(lo, min(hi, step)) * active.get((sport, market, ""), 1.0)
        out.append({"kind": "tuning", "sport": sport, "market": market, "slot": "", "factor": round(f, 3),
                    "n": len(rows), "text": f"{market}: results ran {ratio - 1:+.0%} vs the projections over "
                                            f"{len(rows)} graded props -- move {market} projections "
                                            f"{step - 1:+.0%}."})
    for (sport, market), rows in sorted(by_m.items()):
        mr = _ratio(rows) or 1.0
        by_s = {}
        for r in rows:
            by_s.setdefault(str(r.get("slot") or ""), []).append(r)
        for slot, srows in sorted(by_s.items()):
            sr = _ratio(srows)
            if not slot or sr is None or len(srows) < MIN_SLOT_N or abs(sr - 1) < SLOT_BIAS or abs(sr - mr) < MARKET_BIAS:
                continue
            step = 1 + STEP * (sr / mr - 1)
            lo, hi = SUGGEST_RANGE
            if not holds_up(srows, max(lo, min(hi, step))):
                continue
            f = max(lo, min(hi, step)) * active.get((sport, market, slot), 1.0)
            out.append({"kind": "tuning", "sport": sport, "market": market, "slot": slot, "factor": round(f, 3),
                        "n": len(srows), "text": f"{market} · {slot}: results ran {sr - 1:+.0%} vs the projections "
                                                 f"({len(srows)} props; the market overall {mr - 1:+.0%}) -- move "
                                                 f"{slot} {step - 1:+.0%}."})
    # Use tags
    for row in use_record(g):
        if row["Graded"] >= 20 and row["Use"] in (PE.USE_BOTH, PE.USE_PARLAY) and row["Hit rate"] < 0.55:
            out.append({"kind": "advice", "n": row["Graded"],
                        "text": f"{row['Use']} legs hit {row['Hit rate']:.0%} over {row['Graded']} -- below what a "
                                "parlay needs. Tighten the parlay rule (chance 60% -> 65% or cushion 15% -> 20%)."})
        if row["Graded"] >= 20 and row["Use"] == PE.USE_SINGLE and row["Hit rate"] < 0.50:
            out.append(_single_advice(g, row))
    # Market gaps: who was right when the line sat far from the projection
    gaps = [r for r in g if (r.get("gap") or "").startswith("big") and r.get("model_hit") is not None]
    if len(gaps) >= 12:
        right = sum(1 for r in gaps if r["model_hit"]) / len(gaps)
        if right <= 0.40:
            out.append({"kind": "advice", "n": len(gaps),
                        "text": f"When the line sat far from the projection the market was right {1 - right:.0%} of the "
                                f"time ({len(gaps)} props): keep these as Pass and lean further on the market."})
        elif right >= 0.60:
            out.append(_gap_advice(gaps, right))
    # Cause mix
    cc = cause_counts(g)
    misses = sum(cc.values())
    if misses >= 20:
        model_share = sum(cc.get(c, 0) for c in MODEL_CAUSES) / misses
        if model_share >= 0.5:
            out.append({"kind": "advice", "n": misses,
                        "text": f"{model_share:.0%} of misses came from volume or role (the model's opportunity "
                                "call), not the player. Look at the Role change / Volume rows below for the pattern."})
    return out



# --------------------------------------------------------------------------- did players beat the model? (Nov 5)
def beat_model(graded: Sequence[Dict], min_n: int = 20) -> List[Dict]:
    """Per market: how often the player finished ABOVE the projection, the typical actual / projection, and -- for the
    reads where the model took the Under -- how often the player went over the line anyway. Answers "is the model
    taking too many Unders?": if Under calls lose more than their stated chance says, they are."""
    by: Dict[str, List[Dict]] = {}
    for r in graded:
        if r.get("result") not in ("hit", "miss") or r.get("actual") is None or r.get("projection") is None:
            continue
        by.setdefault(r.get("market") or "?", []).append(r)
    out = []
    for m, rs in by.items():
        if len(rs) < min_n:
            continue
        proj = [r for r in rs if float(r["projection"]) > 0]
        above = [r for r in proj if float(r["actual"]) != float(r["projection"])]
        unders = [r for r in rs if (r.get("side") or "Over") == "Under"]
        overs = [r for r in rs if (r.get("side") or "Over") == "Over"]
        said_u = [float(r["chance"]) for r in unders if r.get("chance") is not None]
        said_o = [float(r["chance"]) for r in overs if r.get("chance") is not None]
        ratios = sorted(float(r["actual"]) / float(r["projection"]) for r in proj)
        out.append({"market": m, "n": len(rs),
                    "beat_proj": (sum(1 for r in above if float(r["actual"]) > float(r["projection"])) / len(above)) if above else None,
                    "median_ratio": ratios[len(ratios) // 2] if ratios else None,
                    "under_share": len(unders) / len(rs), "under_n": len(unders),
                    "under_beaten": (sum(1 for r in unders if r["result"] == "miss") / len(unders)) if unders else None,
                    "under_said": (sum(said_u) / len(said_u)) if said_u else None,
                    "over_n": len(overs), "over_hit": (sum(1 for r in overs if r["result"] == "hit") / len(overs)) if overs else None,
                    "over_said": (sum(said_o) / len(said_o)) if said_o else None})
    return sorted(out, key=lambda x: -x["n"])


# --------------------------------------------------------------------------- projection tunings learn too (Nov 10)
AUTO_TUNE_MIN_N = 40           # graded props for that market (or slot) since its current tuning went live
AUTO_TUNE_MIN_SLATES = 3
WEEKLY_SPORTS = ("NFL", "NCAAF")   # Nov 15: 2 slates and held out game by game (17- and ~13-game seasons)
WEEKLY_MIN_SLATES = 2


def _tuning_history(key) -> List[tuple]:
    """[(approved date-time, factor)] for one (sport, market, slot) tuning, oldest first."""
    try:
        import model_store as MS
        return sorted((str(t.get("approved_ts") or ""), float(t["factor"])) for t in MS.list_tuning(active_only=False)
                      if (t["sport"], t["market"], t.get("slot") or "") == key)
    except Exception:                                           # noqa: BLE001
        return []


def _factor_then(hist, when: str) -> float:
    f = 1.0
    for ts, v in hist:
        if ts and ts <= when:
            f = v
    return f


def auto_tunings(graded: Sequence[Dict], tunings: Sequence[Dict], morning: str, write: bool = True,
                 approve=None) -> List[Dict]:
    """Each tuning suggestion re-checked on ONLY the props graded since that market's current multiplier went live
    (a projection already carries the active multiplier, so older days would push the same correction twice), and
    applied when it still holds up there: 40+ props over 3+ slates, the leave-one-slate-out test, one step of at most
    10% a night. Returns the decisions."""
    since = {(t["sport"], t["market"], t.get("slot") or ""): str(t.get("approved_ts") or "")[:10] for t in tunings}
    active = {(t["sport"], t["market"], t.get("slot") or ""): float(t["factor"]) for t in tunings}
    out = []
    for sg in suggestions(graded, active):
        if sg.get("kind") != "tuning":
            continue
        key = (sg["sport"], sg["market"], sg.get("slot") or "")
        start = since.get(key, "")
        hist = _tuning_history(key) if sg["sport"] in WEEKLY_SPORTS else []
        if hist:                                                # Nov 15: weekly sports keep the whole window, each
            start = ""                                          # projection put on today's multiplier
        rows = [r for r in graded if r.get("sport") == sg["sport"] and r.get("market") == sg["market"]
                and (not key[2] or str(r.get("slot") or "") == key[2]) and str(r.get("slate_date") or "") >= start
                and r.get("result") in ("hit", "miss", "push") and r.get("actual") is not None
                and r.get("projection") is not None]
        if hist:
            now_f = active.get(key, 1.0)
            rows = [dict(r, projection=float(r["projection"]) * now_f /
                         (_factor_then(hist, str(r.get("ts") or f"{r.get('slate_date')}T23:59")) or 1.0)) for r in rows]
        dec = {**sg, "since": start or None, "n_since": len(rows), "applied": False}
        ratio = _ratio(rows) if rows else None
        slates = len({r.get("slate_date") for r in rows})
        lo, hi = SUGGEST_RANGE
        step = None if ratio is None else max(lo, min(hi, 1 + STEP * (ratio - 1)))
        weekly = sg["sport"] in WEEKLY_SPORTS
        if len(rows) < AUTO_TUNE_MIN_N or slates < (WEEKLY_MIN_SLATES if weekly else AUTO_TUNE_MIN_SLATES):
            dec["why"] = f"not enough since its last change ({len(rows)} props over {slates} slates)"
        elif abs(ratio - 1) < (SLOT_BIAS if key[2] else MARKET_BIAS):
            dec["why"] = f"since its last change results ran {ratio - 1:+.0%} — inside the noise band"
        elif not holds_up(rows, step, by_game=weekly):
            dec["why"] = "didn't hold up game by game" if weekly else "didn't hold up slate by slate"
        else:
            new = round(step * active.get(key, 1.0), 3)
            dec.update(factor=new, why=f"results ran {ratio - 1:+.0%} vs the projections over {len(rows)} props, "
                                       f"{slates} slates, held up slate by slate")
            if write:
                import model_store as MS
                fn = approve or MS.approve_tuning
                dec["applied"] = bool(fn(key[0], key[1], new, f"auto {morning}: {dec['why']}", slot=key[2]))
        out.append(dec)
    return out


def auto_tuning_notes(decisions: Sequence[Dict]) -> List[str]:
    out = []
    for d in decisions:
        if d.get("applied"):
            where = d["market"] + (f" · {d['slot']}" if d.get("slot") else "")
            out.append(f"🤖 Learned overnight: {d['sport']} {where} projections now ×{d['factor']:.3f} — {d['why']}. "
                       "Undo on Postgame Review.")
    return out
