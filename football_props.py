"""
football_props.py — Position Matchups' Player props for NFL and college football. PURE LOGIC, NO NETWORK.

Same idea as basketball (player_props.py), built opportunity-first because football volume is the whole game:

    projection = OPPORTUNITY (targets / carries / pass attempts, recency weighted)
               x EFFICIENCY (yards or TDs per opportunity, shrunk toward the position's league rate)
               x MATCHUP (what this defense allows to the slot he fills, shrunk while its sample is small)
               x GAME SCRIPT (favorites run more, underdogs throw more -- from the spread)
               x GAME ENVIRONMENT (implied team total from the spread + total vs a normal team total)

NEXT MAN UP: the depth chart already promotes the backup when a starter is OUT (position_matchups.
promote_for_absences). Here the OUT player's volume moves too: his targets go to the remaining pass catchers (the
promoted player gets a larger share), his carries mostly to the back who replaced him, a QB's attempts to the QB
who replaced him. A promoted player's efficiency leans harder on the position's league rate (his own came in a
smaller role).

Distributions: receptions, TDs and attempts are counts (negative binomial / Poisson); yards are a normal curve with
a wide floor (yardage is lumpy). College football has no targets in its feed, so receptions stand in for targets.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import football_weather as FW
import player_props as PPR
import props_engine as PE

# market -> (stat keys summed, opportunity kind, distribution, Odds API key, slots offered)
RECEIVERS = ("WR1", "WR2", "WR3", "TE1", "RB1", "RB2")
MARKETS: Dict[str, Dict] = {
    "Receptions":     {"stats": ("rec",), "opp": "tgt", "dist": "count", "odds": "player_receptions", "slots": RECEIVERS},
    "Receiving Yards":  {"stats": ("rec_yds",), "opp": "tgt", "dist": "normal", "odds": "player_reception_yds",
                       "slots": RECEIVERS},
    "Rush Yards":       {"stats": ("rush_yds",), "opp": "rush_att", "dist": "normal", "odds": "player_rush_yds",
                       "slots": ("RB1", "RB2", "QB")},
    "Rush + Rec Yards": {"stats": ("rush_yds", "rec_yds"), "opp": "touch", "dist": "normal",
                       "odds": "player_rush_reception_yds", "slots": ("RB1", "RB2", "WR1", "WR2", "TE1")},
    "Pass Yards":       {"stats": ("pass_yds",), "opp": "pass_att", "dist": "normal", "odds": "player_pass_yds",
                       "slots": ("QB",)},
    "Passing TDs":       {"stats": ("pass_td",), "opp": "pass_att", "dist": "count", "odds": "player_pass_tds",
                       "slots": ("QB",)},
    # Oct 29: QB volume props. Attempts move with game script (the spread) more than with scoring, and their spread is
    # wider than a plain count's, so they read on a normal curve with their own floor (sd >= 18% / 5 attempts).
    "Pass Attempts":    {"stats": ("pass_att",), "opp": "pass_att", "dist": "normal", "odds": "player_pass_attempts",
                       "slots": ("QB",), "floor": (0.18, 5.0)},
    "Pass Completions": {"stats": ("pass_cmp",), "opp": "pass_att", "dist": "normal", "odds": "player_pass_completions",
                       "slots": ("QB",), "floor": (0.20, 3.5), "sports": ("NFL",)},   # the college feed has no completions
    "Targets":          {"stats": ("tgt",), "opp": "tgt", "dist": "count", "odds": None, "slots": RECEIVERS,
                       "sports": ("NFL",)},           # no Odds API market: type the line (Pick6 / app boards)
    "Interceptions":    {"stats": ("pass_int",), "opp": "pass_att", "dist": "count", "odds": "player_pass_interceptions",
                       "slots": ("QB",)},
    # Oct 30: kicking + defensive props (football_special prices them; NFL only -- the college feed has no IDP/kicking)
    "FG Made":          {"stats": ("fg_made",), "opp": "none", "dist": "count", "odds": "player_field_goals",
                       "slots": ("K",), "group": "kicker", "sports": ("NFL",)},
    "Kicking Points":   {"stats": ("kick_pts",), "opp": "none", "dist": "normal", "odds": "player_kicking_points",
                       "slots": ("K",), "group": "kicker", "sports": ("NFL",), "floor": (0.40, 3.0)},
    "PATs Made":        {"stats": ("pat_made",), "opp": "none", "dist": "count", "odds": "player_pats",
                       "slots": ("K",), "group": "kicker", "sports": ("NFL",)},
    "Sacks":            {"stats": ("sacks",), "opp": "none", "dist": "count", "odds": "player_sacks",
                       "slots": ("DL", "LB", "DB"), "group": "defense", "sports": ("NFL",)},
    "Tackles + Assists": {"stats": ("tkl",), "opp": "none", "dist": "normal", "odds": "player_tackles_assists",
                       "slots": ("DL", "LB", "DB"), "group": "defense", "sports": ("NFL",), "floor": (0.32, 1.6)},
    "Solo Tackles":     {"stats": ("tkl_solo",), "opp": "none", "dist": "count", "odds": "player_solo_tackles",
                       "slots": ("DL", "LB", "DB"), "group": "defense", "sports": ("NFL",)},
    "Rush Attempts":       {"stats": ("rush_att",), "opp": "rush_att", "dist": "count", "odds": "player_rush_attempts",
                       "slots": ("RB1", "RB2", "QB")},
    "Anytime TD":     {"stats": ("rush_td", "rec_td"), "opp": "touch", "dist": "count", "odds": "player_anytime_td",
                       "slots": ("RB1", "RB2", "WR1", "WR2", "WR3", "TE1", "QB")},
}
DEFAULT_MARKET = "Receiving Yards"
MARKET_HELP = {"Anytime TD": "1+ rushing or receiving TD (line 0.5)", "Rush + Rec Yards": "rushing + receiving yards"}


UNITS = ("Offense", "Defense", "Special Teams")


def market_unit(market: str) -> Optional[str]:
    """Offense / Defense / Special Teams for a football market (Interceptions = a QB's thrown picks: Offense);
    None for a market that isn't football's."""
    m = MARKETS.get(market) or next((v for v in MARKETS.values() if v.get("odds") and v["odds"] == market), None)
    if m is None:
        return None
    return {"kicker": "Special Teams", "defense": "Defense"}.get(m.get("group"), "Offense")


def is_special(market: str) -> bool:
    return (MARKETS.get(market) or {}).get("group") in ("kicker", "defense")


def roster_for(props: Dict, team, market: str) -> List[Dict]:
    """The players a market is offered for on one team: the offensive depth, or the kicker / defenders."""
    if is_special(market):
        return (props.get("special_roster") or {}).get(team) or []
    return (props.get("roster") or {}).get(team) or []


def markets_for(sport: str) -> Dict[str, Dict]:
    """The markets this sport's data can price (completions are NFL-only)."""
    return {k: v for k, v in MARKETS.items() if sport in v.get("sports", (sport,))}
# How strongly each market moves with the game's implied scoring.
ENV_WEIGHT = {"Receptions": 0.4, "Receiving Yards": 0.7, "Rush Yards": 0.6, "Rush + Rec Yards": 0.7, "Pass Yards": 0.7,
              "Passing TDs": 1.0, "Rush Attempts": 0.3, "Anytime TD": 1.0,
              "Pass Attempts": 0.2, "Pass Completions": 0.3, "Targets": 0.3, "Interceptions": 0.2}
LEAGUE_TEAM_POINTS = {"NFL": 22.5, "NCAAF": 28.5}
EFF_SHRINK = {"tgt": 30.0, "rush_att": 40.0, "pass_att": 120.0, "touch": 50.0}   # opportunities of half-trust
# Nov 2: touchdowns per touch are far noisier than yards per touch. Backtest (research/backtest_td.py, 5,742 NFL
# player-games, 2025 wk 4-18 + 2026 wk 3-9): trusting a player's own TD rate for 200 touches instead of 50 cut log
# loss at every position (QB .4445 -> .4387, RB .5472 -> .5374, WR .4727 -> .4697, TE .4713 -> .4678) and fixed the
# overconfidence at the top (players priced 60%+ scored 50-53%).
MARKET_SHRINK = {"Anytime TD": 200.0,
                 # Nov 14 (regression audit, research/regression_test.py: NFL 2024-26 + college 2025-26 walk-forward).
                 # A QB's interception rate barely repeats game to game (split-half r 0.26 NFL, ~0 college): pulling it
                 # nearly all the way to the position's rate cut next-game error 7-8%, and in the model's own backtest
                 # (regression_validate.py) Brier .2451 -> .2359 NFL, .2189 -> .2113 college, slope .58 -> .74.
                 # (Passing TDs at 320 and QB rushing at 40 were tried too: better error, worse leans -- not adopted.)
                 "Interceptions": 1200.0}
# Nov 2: what a 🎯 Single needs, per sport -- (edge at the price, chance). NFL singles at +3% hit 46% (113 graded
# Nov 1, 9-14 among the day's picks) while 🎟️ parlay-grade legs hit 63%. Anytime TD "Yes" singles keep their own bar.
SINGLE_BAR = PE.SINGLE_BAR          # Nov 3: moved to props_engine (shared with the NBA)
# Nov 2: QB volume moves less with the opponent than yards do. Backtest (research/backtest_qb_volume.py, 564 starter
# games 2025-26): the opponent's attempts-allowed factor at half strength cut the miss 6.72 -> 6.55 attempts a game.
DEFENSE_WEIGHT = {"Pass Attempts": 0.5, "Pass Completions": 0.5}
PROMOTED_SHRINK_MULT = 2.0
PROMOTED_SHARE_MULT = 1.5
CARRY_TO_REPLACEMENT = 0.7
SNAP_DOWN_MARKETS = ("Receptions", "Targets")
SNAP_DOWN_BLEND = 0.5
SNAP_DOWN_SHIFT = 0.15


def snap_down(games, opps) -> Optional[Dict]:
    """games newest first. When his offensive snap share in the last game is 15+ points under his previous five:
    {"opp": targets per snap (last 6) x expected snaps (last 3, weighted), "now", "before"}; else None."""
    g = [(o, x.get("stats") or {}) for o, x in zip(opps, games)]
    g = [(o, s) for o, s in g if (s.get("off_snaps") or 0) > 0]
    if len(g) < 3:
        return None
    pct = [float(s.get("off_pct") or 0) for _, s in g]
    before = sum(pct[1:6]) / len(pct[1:6])
    if pct[0] - before > -SNAP_DOWN_SHIFT:
        return None
    snaps = [float(s["off_snaps"]) for _, s in g]
    rate = sum(o for o, _ in g[:6]) / sum(snaps[:6])
    return {"opp": rate * PE.wmean(snaps[:3]), "now": pct[0], "before": before}


SCRIPT_PASS = 0.006            # per point of spread: underdogs throw more
SCRIPT_RUSH = 0.008            # favorites run more
# Nov 5 (Ravens: Lamar out, third-string QB vs JAX). research/backtest_backup_qb_rush.py, 387 backup-QB starts 2022-26:
# the lead back's carries beat the model's formula by +0.5% in those games vs -2.4% with the usual QB (team runs
# +5.3% vs -1.1%) -- about 3% more carries for the backs. Small but steady; the underdog rule still holds with a backup.
BACKUP_QB_RUSH = 0.03
# research/backtest_backup_qb_receivers.py (617 top-two receiver games with a backup QB, 2022-26), vs the usual QB:
# targets -1.9 pts, receptions -3.2 pts, receiving yards -4.0 pts against the model's formula.
BACKUP_QB_RECV = {"Targets": 0.98, "Receptions": 0.967, "Receiving Yards": 0.96}
# research/backtest_nfl_lines_defense.py (snap counts 2022-26), vs games with nobody out:
#   own offensive linemen out: QB passing yards -1.7 pts with one out (590 games), -4.1 pts with two+ (134)
#   opponent missing a regular cornerback: passing yards +5.2 pts, top receiver's yards +2.1 pts (332)
#   opponent missing a top edge rusher: passing yards +3.2 pts (100); sacks were inconsistent, so not used
OL_OUT_PASS = {1: 0.983, 2: 0.96}
OPP_CB_OUT_PASS, OPP_CB_OUT_RECV = 1.05, 1.02
OPP_EDGE_OUT_PASS = 1.03
FORM_N = 8                     # weeks of form
# Oct 30 (Packers-Panthers review):
PRIOR_FULL = 4                 # under 4 games this season, last season fills the gap (4 - n game-equivalents)
BACKUP_SHARE = 0.6             # a backup's volume from games his starter missed counts at 60% once the starter is back
RETURN_MISSED = 2              # a starter who missed 2+ of the team's recent games is "back"
QB_RUSH_SHRINK = 12.0          # a QB's yards per carry leans on his OWN history (mobile QBs skew the league rate)
PRESSURE_SHRINK = 6.0          # games before a defense's / line's sack rate is fully trusted
PRESSURE_QB = 0.10             # a +50% sack matchup trims QB yards / TDs / completions 5%
PRESSURE_RB_TGT = 0.20         # ... and adds 10% to running backs' targets (check-downs)
PRESSURE_FLAG = 0.25


def _num(x) -> float:
    return PE.num(x)


def opportunity(stats: Dict, kind: str, has_targets: bool = True) -> float:
    s = stats or {}
    tgt = _num(s.get("tgt")) if has_targets else _num(s.get("rec"))
    if kind == "tgt":
        return tgt
    if kind == "touch":
        return tgt + _num(s.get("rush_att"))
    return _num(s.get(kind))


# Nov 28: the names people type when logging a bet (and the apps print) for the markets above -- "Passing Yards" on a
# logged PrizePicks leg would otherwise never grade
MARKET_ALIASES = {"passing yards": "Pass Yards", "pass yds": "Pass Yards", "passing yds": "Pass Yards",
                  "rushing yards": "Rush Yards", "rush yds": "Rush Yards", "rushing yds": "Rush Yards",
                  "rec yards": "Receiving Yards", "rec yds": "Receiving Yards", "receiving yds": "Receiving Yards",
                  "recs": "Receptions", "rec": "Receptions",
                  "rush + rec yds": "Rush + Rec Yards", "rush+rec yards": "Rush + Rec Yards",
                  "rushing + receiving yards": "Rush + Rec Yards",
                  "passing tds": "Passing TDs", "pass tds": "Passing TDs", "pass attempts": "Pass Attempts",
                  "passing attempts": "Pass Attempts", "pass completions": "Pass Completions",
                  "completions": "Pass Completions", "rushing attempts": "Rush Attempts", "carries": "Rush Attempts"}


def canonical_market(market: str) -> str:
    """The MARKETS name for a market as typed; unchanged when it isn't a known spelling."""
    m = str(market or "").strip()
    if m in MARKETS:
        return m
    return MARKET_ALIASES.get(m.lower(), m)


def market_value(stats: Dict, market: str) -> float:
    return sum(_num((stats or {}).get(k)) for k in MARKETS[market]["stats"])


def has_targets(pgames) -> bool:
    return any(_num((p.get("stats") or {}).get("tgt")) > 0 for p in pgames or [])


def roster_from_depth(depth: Dict[str, List[Dict]]) -> List[Dict]:
    """{slot: [occupant, next up...]} (the depth the page shows) -> the players props are offered on: each slot's
    occupant, plus the OUT players a promotion names (they get no projection, but their volume moves)."""
    out, seen = [], set()
    for slot, lst in (depth or {}).items():
        if not lst:
            continue
        p = lst[0]
        if p.get("pid") in seen and p.get("pid") is not None:
            continue
        seen.add(p.get("pid"))
        out.append({"pid": p.get("pid"), "name": p.get("name"), "slot": slot, "status": p.get("status"),
                    "role_change": p.get("role_change")})
        rc = p.get("role_change") or {}
        if rc.get("for"):
            out.append({"pid": None, "name": rc["for"], "slot": slot, "status": "Out", "role_change": None,
                        "replaced_by": p.get("name")})
    return out


def _games(pgames, pid=None, name=None, team=None, n: int = FORM_N) -> List[Dict]:
    def match(p):
        if pid is not None and p.get("pid") == pid:
            return True
        return pid is None and name and PE.norm_name(p.get("name")) == PE.norm_name(name) and \
            (team is None or p.get("team") == team)
    mine = [p for p in pgames or [] if match(p)]
    mine.sort(key=lambda p: (p.get("order") is None, p.get("order")), reverse=True)
    return mine[:n]


def league_rates(pgames, market: str, tgt_ok: bool) -> Dict[str, float]:
    """Production per opportunity by position across the sample (the efficiency prior)."""
    kind = MARKETS[market]["opp"]
    tot: Dict[str, List[float]] = {}
    for p in pgames or []:
        grp = "RB" if str(p.get("pos") or "").upper() in ("RB", "FB", "HB") else str(p.get("pos") or "").upper()
        o = opportunity(p.get("stats") or {}, kind, tgt_ok)
        if o <= 0:
            continue
        t = tot.setdefault(grp, [0.0, 0.0])
        t[0] += market_value(p.get("stats") or {}, market)
        t[1] += o
    return {g: v / o for g, (v, o) in tot.items() if o > 0}


def shrink_k(market: str, grp: str, kind: str, promoted: bool = False) -> float:
    """Opportunities of half-trust for a player's own efficiency (the model and its backtest share this)."""
    k = (QB_RUSH_SHRINK if (grp == "QB" and kind == "rush_att") else
         MARKET_SHRINK.get(market, EFF_SHRINK.get(kind, 40.0)))
    return k * (PROMOTED_SHRINK_MULT if promoted else 1.0)


def _group(slot: str) -> str:
    return "".join(c for c in slot if c.isalpha())


def defense_table(allowed: Dict, market: str) -> Dict:
    return PPR.defense_allowed(allowed, market, value_fn=lambda st: market_value(st, market))


def pressure(pgames, team, defense) -> Optional[float]:
    """How much more (or less) than normal this QB should be sacked: the defense's sacks per game and this line's
    sacks allowed per game, each against the league and shrunk for small samples, multiplied, minus 1. None when the
    feed has no sack data (college)."""
    qbs = [p for p in pgames or [] if str(p.get("pos") or "").upper() == "QB"]
    if not any(_num((p.get("stats") or {}).get("sacked")) > 0 for p in qbs):
        return None
    by_off: Dict = {}
    by_def: Dict = {}
    for p in qbs:
        k = (p.get("game"), p.get("team"))
        v = _num((p.get("stats") or {}).get("sacked"))
        by_off.setdefault(p.get("team"), {}).setdefault(k, 0.0)
        by_off[p.get("team")][k] += v
        by_def.setdefault(p.get("opp"), {}).setdefault(k, 0.0)
        by_def[p.get("opp")][k] += v
    per = [v for games in by_off.values() for v in games.values()]
    league = sum(per) / len(per) if per else 0.0
    if league <= 0:
        return None

    def factor(games):
        if not games:
            return 1.0
        n = len(games)
        raw = (sum(games.values()) / n) / league
        w = n / (n + PRESSURE_SHRINK)
        return w * raw + (1 - w)
    f = factor(by_def.get(defense)) * factor(by_off.get(team))
    return max(-0.4, min(0.6, f - 1.0))


def _slot_rank(slot: str) -> int:
    digits = "".join(c for c in str(slot) if c.isdigit())
    return int(digits) if digits else 1


def player_rows(roster: Sequence[Dict], team, defense, market: str, pgames, allowed: Dict,
                lines: Optional[Dict] = None, context: Optional[Dict] = None, sport: str = "NFL",
                prior_pgames: Optional[Sequence[Dict]] = None, special: Optional[Dict] = None) -> List[Dict]:
    """One row per player at a slot this market is offered for. context: spread (THIS team's, negative =
    favored), total, offers, prices {key: {"over","under"}}, slope, model_weight. Rows key on pid (or name when
    the feed has no id). `prior_pgames`: last season's lines (position_data.prior_season_pgames). Kicking and
    defensive markets are priced by football_special (`special` = the bundle's kicker / defender lines)."""
    m = MARKETS[market]
    if m.get("group") in ("kicker", "defense"):
        import football_special as FS
        return _single_bar(FS.player_rows(roster, team, defense, market, special or {}, lines=lines, context=context,
                                          sport=sport), sport)
    ctx = context or {}
    lines, prices = lines or {}, ctx.get("prices") or {}
    tgt_ok = has_targets(pgames)
    kind = m["opp"]
    rates = league_rates(pgames, market, tgt_ok)
    table = defense_table(allowed, market)
    prior_pgames = list(prior_pgames or [])

    # The team's recent games (who played in each) -- for a starter who's back and the backups who filled in.
    team_games = {}
    for p in pgames or []:
        if p.get("team") == team:
            team_games[p.get("game")] = p.get("order")
    window = sorted(team_games, key=lambda g_: (team_games[g_] is None, team_games[g_]), reverse=True)[:FORM_N]
    played = {(p.get("game"), p.get("pid")) for p in pgames or [] if p.get("team") == team}
    played_names = {(p.get("game"), PE.norm_name(p.get("name"))) for p in pgames or [] if p.get("team") == team}

    # Each player's own volume and production.
    info = []
    for r in roster:
        g = _games(pgames, r.get("pid"), r.get("name"), team if r.get("pid") is None else None)
        vals = [market_value(x.get("stats") or {}, market) for x in g]
        opps = [opportunity(x.get("stats") or {}, kind, tgt_ok) for x in g]
        own_rate, _ = PE.rate_and_opportunity(vals, opps)
        # Volume counts every game he played, quiet ones included (a WR3's 0-target games are his role, not a DNP).
        own_opp = PE.wmean(opps) if opps else None
        n_opp = sum(opps)
        read_vals = list(vals)
        flags0: List[str] = []
        # Thin sample this season (back from injury, new starter): last season fills in, as game-equivalents.
        if len(g) < PRIOR_FULL and prior_pgames:
            pg = _games(prior_pgames, r.get("pid"), r.get("name"), None)
            if len(pg) >= 2:
                k = PRIOR_FULL - len(g)
                p_vals = [market_value(x.get("stats") or {}, market) for x in pg]
                p_opps = [opportunity(x.get("stats") or {}, kind, tgt_ok) for x in pg]
                p_rate, _ = PE.rate_and_opportunity(p_vals, p_opps)
                p_opp = PE.wmean(p_opps)
                own_opp = p_opp if own_opp is None else (len(g) * own_opp + k * p_opp) / (len(g) + k)
                scale = k / len(pg)
                p_n = sum(p_opps) * scale
                if p_rate is not None:
                    own_rate = p_rate if own_rate is None else (own_rate * n_opp + p_rate * p_n) / (n_opp + p_n)
                n_opp += p_n
                read_vals = vals + p_vals[:k]
                flags0.append(f"＋ last season blended in ({len(g)} game{'s' if len(g) != 1 else ''} this season)")
        # Nov 8: a pass catcher whose snap share just dropped 15+ points -- his targets read half per game, half per
        # snap x his last 3 games of snaps (research/nfl_usage2.py, NFL 2023-26 held out: where that moved the side,
        # it was right 64% on targets and 62% on receptions, every season; receiving yards didn't improve, so it's
        # limited to these markets).
        if market in SNAP_DOWN_MARKETS and own_opp:
            sd = snap_down(g, opps)
            if sd is not None:
                own_opp = (1 - SNAP_DOWN_BLEND) * own_opp + SNAP_DOWN_BLEND * sd["opp"]
                flags0.append(f"↓ snap share down: {sd['now']:.0%} last game vs {sd['before']:.0%} before")
        if r.get("pid") is not None:
            missed = [gid for gid in window if (gid, r.get("pid")) not in played]
        elif g:      # Nov 2: an injury-list entry with no id (Kyle Monangai) -- match his games by name instead
            missed = [gid for gid in window if (gid, PE.norm_name(r.get("name"))) not in played_names]
        else:
            missed = []
        info.append({"r": r, "games": g, "vals": vals, "read_vals": read_vals, "opps": opps, "rate": own_rate,
                     "opp": own_opp or 0.0, "n_opp": n_opp, "flags0": flags0, "missed": missed,
                     "out": PPR.is_out(r.get("status")) or str(r.get("status") or "").lower() == "out"})

    # A starter who is BACK: his backups' volume from the games he missed is discounted -- the role they held
    # then belongs to him again (Oct 29: Lloyd projected for Jacobs' carries).
    for i in info:
        slot = i["r"].get("slot") or ""
        grp = "RB" if _group(slot) == "RB" else _group(slot)
        if grp == "QB" or i["out"]:
            continue
        backs = [s for s in info if s is not i and not s["out"] and len(s["missed"]) >= RETURN_MISSED
                 and ("RB" if _group(s["r"].get("slot") or "") == "RB" else _group(s["r"].get("slot") or "")) == grp
                 and _slot_rank(s["r"].get("slot")) < _slot_rank(slot)]
        if not backs:
            continue
        gone = set().union(*[set(s["missed"]) for s in backs])
        with_opps = [o for x, o in zip(i["games"], i["opps"]) if x.get("game") not in gone]
        if len(with_opps) == len(i["opps"]):
            continue
        base = i["opp"] * BACKUP_SHARE
        i["opp"] = (sum(with_opps) + base) / (len(with_opps) + 1) if with_opps else base
        i["flags0"].append("↓ " + ", ".join(s["r"].get("name") or "starter" for s in backs)
                           + " back: volume from games with him active")
    for s in info:
        if len(s["missed"]) >= RETURN_MISSED and not s["out"] and s["games"]:
            s["flags0"].append(f"↺ back after missing {len(s['missed'])} of the last {len(window)} games")

    press = pressure(pgames, team, defense) if sport == "NFL" else None

    # Next man up: move the OUT players' volume.
    adds = {id(i): 0.0 for i in info}
    live = [i for i in info if not i["out"]]
    for o in [i for i in info if i["out"] and i["opp"] > 0]:
        # Nov 2 (Roschon Johnson, CHI-SEA): a player who has ALREADY been missing hasn't vacated his whole role
        # today -- his teammates' recent games were played without him and already carry it. Only the share of
        # the recent sample he was part of is still to be handed out (all of it when he played last week, little
        # when he's been out for weeks).
        vac = o["opp"] * present_share(o, window)
        repl = next((i for i in live if i["r"].get("name") == o["r"].get("replaced_by")), None)
        if kind == "pass_att" or (kind == "rush_att" and repl is not None):
            share = 0.95 if kind == "pass_att" else CARRY_TO_REPLACEMENT
            if repl is not None:
                adds[id(repl)] += vac * share
                vac *= 1 - share
        pool = [i for i in live if _group(i["r"]["slot"]) != "QB" or kind == "pass_att"]
        weights = {id(i): (i["opp"] + 1.0) * (PROMOTED_SHARE_MULT if i["r"].get("role_change") else 1.0) for i in pool}
        tot = sum(weights.values())
        for i in pool:
            adds[id(i)] += vac * weights[id(i)] / tot if tot else 0.0

    spread = PE.maybe(ctx.get("spread"))
    backup_qb = any(_group(str(r.get("slot") or "")) == "QB" and r.get("role_change") for r in roster)
    env = None
    imp = ctx.get("implied")
    if imp:
        env = PE.env_factor(imp, LEAGUE_TEAM_POINTS.get(sport, 22.5))
    rows = []
    for i in info:
        r = i["r"]
        slot = r["slot"]
        if slot not in m["slots"]:
            continue
        key = r.get("pid") if r.get("pid") is not None else r.get("name")
        flags: List[str] = []
        proj = opp = None
        f = dict(PPR.blended_factor(PPR.raw_factor(table, defense, slot), None, "season"))
        if market in DEFENSE_WEIGHT and f.get("factor") is not None:
            f["factor"] = 1.0 + DEFENSE_WEIGHT[market] * (f["factor"] - 1.0)
        env_mult = 1.0
        flags.extend(i["flags0"])
        if not i["out"]:
            grp = "RB" if _group(slot) == "RB" else _group(slot)
            prior = rates.get(grp, rates.get("WR", 0.0))
            k = shrink_k(market, grp, kind, bool(r.get("role_change")))
            n_opp = i["n_opp"]
            rate = prior if i["rate"] is None else (i["rate"] * n_opp + prior * k) / (n_opp + k)
            opp = i["opp"] + adds[id(i)]
            if press is not None:
                if grp == "QB" and market in ("Pass Yards", "Passing TDs", "Pass Completions"):
                    rate *= 1 - PRESSURE_QB * press
                elif grp == "RB" and kind in ("tgt", "touch"):
                    opp *= 1 + PRESSURE_RB_TGT * press * (1.0 if kind == "tgt" else 0.4)
                if abs(press) >= PRESSURE_FLAG and (grp == "QB" or (grp == "RB" and kind in ("tgt", "touch"))):
                    flags.append(("🔥 Pass rush edge" if press > 0 else "🛡️ Clean pocket") +
                                 f": sacks {press:+.0%} vs normal")
            if adds[id(i)] > 0.05:
                flags.append(f"↑ +{adds[id(i)]:.1f} {_opp_word(kind, tgt_ok)} from teammates out")
            if r.get("role_change"):
                flags.append(PPR_role_text(r["role_change"]))
            if backup_qb and grp == "RB" and kind == "rush_att":
                opp *= 1 + BACKUP_QB_RUSH
                flags.append(f"Backup QB starting: +{BACKUP_QB_RUSH:.0%} carries for the backs (387 backup starts, 2022-26)")
            if backup_qb and grp in ("WR", "TE") and market in BACKUP_QB_RECV:
                env_mult_qb = BACKUP_QB_RECV[market]
                flags.append(f"Backup QB starting: receivers {env_mult_qb - 1:+.0%} on {market.lower()} (617 games, 2022-26)")
            else:
                env_mult_qb = 1.0
            tr, otr = ctx.get("trench") or {}, ctx.get("opp_trench") or {}
            if grp == "QB" and market == "Pass Yards":
                n_ol = len(tr.get("ol") or [])
                if n_ol:
                    env_mult_qb *= OL_OUT_PASS[min(n_ol, 2)]
                    flags.append(f"🩹 O-line: {', '.join(tr['ol'][:3])} out ({OL_OUT_PASS[min(n_ol, 2)] - 1:+.1%} passing yards)")
                if otr.get("cb"):
                    env_mult_qb *= OPP_CB_OUT_PASS
                    flags.append(f"🩹 Their CB {', '.join(otr['cb'][:2])} out ({OPP_CB_OUT_PASS - 1:+.0%} passing yards)")
                if otr.get("edge"):
                    env_mult_qb *= OPP_EDGE_OUT_PASS
                    flags.append(f"🩹 Their pass rusher {', '.join(otr['edge'][:2])} out ({OPP_EDGE_OUT_PASS - 1:+.0%} passing yards)")
            elif grp in ("WR", "TE") and market == "Receiving Yards" and otr.get("cb"):
                env_mult_qb *= OPP_CB_OUT_RECV
                flags.append(f"🩹 Their CB {', '.join(otr['cb'][:2])} out ({OPP_CB_OUT_RECV - 1:+.0%} yards)")
            no_qb_script = sport == "NCAAF" and kind == "pass_att"
            if spread is not None:
                if no_qb_script:
                    # Nov 8 (research/football_script_v2.py, ESPN 2025 + 2026, held out by season and by alternate
                    # games): college QBs don't follow the "underdogs throw more" script -- big underdogs' QBs threw
                    # FEWER yards (bad offense, starters pulled) and big favorites' about their normal. Dropping the
                    # spread factor for college QB passing cut the error on pass yards 4.7%, and where it moved the
                    # side it was right 62%. The NFL keeps it (no difference there).
                    pass
                elif kind in ("pass_att", "tgt"):
                    opp *= 1 + SCRIPT_PASS * spread
                elif kind == "rush_att":
                    opp *= 1 - SCRIPT_RUSH * spread
                elif kind == "touch":
                    opp *= 1 - 0.002 * spread
                if abs(spread) >= 7 and not no_qb_script:
                    flags.append(("Favored" if spread < 0 else "Underdog") + f" {spread:+.1f}: "
                                 + ("more runs" if spread < 0 else "more passes"))
                elif abs(spread) >= 14 and no_qb_script:
                    flags.append(("Favored" if spread < 0 else "Underdog") + f" {spread:+.1f}: college QBs' passing "
                                 "doesn't follow the script — read from his own form")
            env_mult = 1.0 + ENV_WEIGHT.get(market, 0.7) * ((env or 1.0) - 1)
            wx_mult = FW.multiplier(market, ctx.get("weather"))          # Nov 8: wind / cold (football_weather.py)
            if wx_mult != 1.0:
                wf = FW.flag(market, ctx.get("weather"), sport)
                if wf:
                    flags.append(wf)
            proj = rate * opp * f["factor"] * env_mult * env_mult_qb * wx_mult * _tuning(sport, market, slot)
            if not i["games"]:
                flags.append("no games in the sample")
        rows.append(price_row(r, key, slot, proj, opp, market, i["vals"], i["read_vals"], ctx, lines, prices,
                              f["factor"], env_mult, flags, out=i["out"],
                              returning=len(i["missed"]) >= RETURN_MISSED and bool(i["games"]) and not i["out"]
                              and i["games"][0].get("game") != (window[0] if window else None), sport=sport))
    return _single_bar(rows, sport)


def present_share(player_info: Dict, window: Sequence) -> float:
    """The recency-weighted share of the team's recent games (newest first) this player played in -- 1.0 when we
    can't tell (no games, no window); 0.0 when he missed each of the last RETURN_MISSED."""
    if not window or not player_info.get("games"):
        return 1.0
    missed = set(player_info.get("missed") or [])
    if all(g in missed for g in window[:RETURN_MISSED]):
        return 0.0       # out for each of the last RETURN_MISSED games: the depth chart has already moved on
    w = PE.recency_weights(len(window))
    tot = sum(w)
    return sum(x for g, x in zip(window, w) if g not in missed) / tot if tot else 1.0


def _single_bar(rows: List[Dict], sport: str) -> List[Dict]:
    return PE.single_bar(rows, sport)


def price_row(r: Dict, key, slot: str, proj: Optional[float], opp: Optional[float], market: str, vals: List[float],
              read_vals: List[float], ctx: Dict, lines: Dict, prices: Dict, factor: float, env_mult: float,
              flags: List[str], out: bool = False, returning: bool = False, group: str = "offense",
              sport: Optional[str] = None) -> Dict:
    """One priced props row (the shape every page reads): the line typed or loaded from the books, prices, the read
    (model + market blend, side, edge, lean), hit rate. Shared by the offensive, kicking and defensive markets."""
    m = MARKETS[market]
    typed = lines.get(key)
    line = PE.maybe(typed)
    line_src = "typed" if line is not None else None
    if market == "Anytime TD" and line is None:
        line, line_src = 0.5, "fixed"
    book = None
    if ctx.get("offers") and m.get("odds"):
        mine = PE.offers_for(ctx["offers"], r.get("name"), m["odds"])
        bk = ctx.get("book")
        book = PE.shop(mine, line, bk) if line_src == "typed" else (PE.shop(mine, None, bk) if market != "Anytime TD"
                                                                    else PE.shop(mine, 0.5, bk))
        if line_src is None and book:
            line, line_src = book["line"], "book"
    tp = prices.get(key) or {}
    t_over, t_under = PE.maybe(tp.get("over")), PE.maybe(tp.get("under"))
    if t_over is not None or t_under is not None:
        over_p, under_p, price_src, p_mkt = t_over, t_under, "manual", None
    elif book:
        over_p = book["best_over"][1] if book.get("best_over") else None
        under_p = book["best_under"][1] if book.get("best_under") else None
        price_src, p_mkt = "book", book.get("p_market")
    else:
        over_p = under_p = price_src = p_mkt = None
    floor = m.get("floor") or ((0.45, 8.0) if m["dist"] == "normal" else (0.25, 1.0))   # yardage is lumpy: one 60-yard catch
    proj_raw = proj
    proj, _kept = PE.shrink_to_line(sport or ctx.get("sport") or "NFL", market, proj, line)   # Dec 9: toward the line
    read = PE.read_line(proj, read_vals, line, m["dist"], over_p, under_p, p_mkt, ctx.get("slope", 1.0),
                        PE.weight_for(ctx, sport or ctx.get("sport") or "NFL", market), *floor, news_checked=bool(ctx.get("news_checked")),
                        side_factors=PE.side_factors_for(sport or ctx.get("sport") or "NFL"),
                        trust=PE.trust_for(sport or ctx.get("sport") or "NFL", market))
    hits = [v for v in vals if line is not None and PE.clears(v, line)]
    return {
        "pid": key, "player": r.get("name"), "slot": slot, "status": r.get("status"), "out": out,
        "opp": opp, "form": PE.wmean(vals) if vals else None, "games": len(vals),
        "filled": False, "factor": factor, "env": env_mult, "projection": proj, "projection_raw": proj_raw, "line": line,
        "line_src": line_src, "over_price": over_p, "under_price": under_p, "price_src": price_src,
        "book": book, "hit": (len(hits), len(vals)) if line is not None and vals else None,
        "p_model": read["p_model"], "p_market": read["p_market"], "p_final": read["p_final"], "gap": read.get("gap"),
        "gap_pct": read.get("gap_pct"), "side": read["side"], "ev": read["ev"], "lean": read["lean"], "flags": flags,
        "dist": m["dist"], "values": list(read_vals), "sd_floor": floor, "returning": returning, "market": market,
        "group": group,
    }


def _tuning(sport: str, market: str, slot: str = "") -> float:
    """Approved Postgame Review adjustments (model_tuning); 1.0 when none or the store can't be read."""
    try:
        import model_tuning as MT
        return MT.factor(sport, market, slot)
    except Exception:                                           # noqa: BLE001
        return 1.0


def _opp_word(kind: str, tgt_ok: bool) -> str:
    return {"tgt": "targets" if tgt_ok else "catches", "rush_att": "carries", "pass_att": "attempts",
            "touch": "touches"}.get(kind, "")


def PPR_role_text(rc: Dict) -> str:
    import position_matchups as PM
    return PM.role_change_text(rc)


def display(rows: Sequence[Dict], market: str, tgt_ok: bool = True) -> List[Dict]:
    label = {"tgt": "Tgt" if tgt_ok else "Rec", "rush_att": "Carries", "pass_att": "Att", "touch": "Touches"}
    return PE.display(rows, label.get(MARKETS[market]["opp"], "Opp"))


def plays_for_log(rows: Sequence[Dict], market: str, game_label: str) -> List[Dict]:
    plays = PE.plays_for_log(rows, market, game_label)
    for p in plays:                       # a row keyed by NAME (no id in the feed) has no player id to settle by
        if p.get("PlayerId") == p.get("Player"):
            p["PlayerId"] = None
    return plays
