"""
pick_ledger.py — the picks as they were SHOWN, graded at the price they showed (Nov 21).

Owner, Nov 21: "I think your 14-1 record is overstated" -- then "yes" to grading every page's record from what was on
the screen. Until now the 💰 scoreboard, the report card and the Command Center's past days graded the model's LAST
read before each game (the final pre-game snapshot, or the last saved Today's-best list), not what he saw and logged
hours earlier: a pick that was 💰 at 2 PM and dropped off by 7 PM vanished from the record, and one that turned 💰 at
6:55 PM counted though nobody saw it. This keeps a ledger, per kind, sport and slate:

  * "money"  -- every 💰 prop the moment a board first shows it (todays_best.save_props: warm job and in-app builds);
  * "strong" -- the Command Center's "strongest picks, every sport" list: every pick that was in the top 15 while its
                game was still to start (sport "ALL");
  * "games"  -- the game-line 💰 (money_score.py), whenever the board or the warm job reads the day's games.

The FIRST time a pick appears is what's kept -- its line, price, book, chance and the time -- and later reads never
overwrite it. Picks are only added before their game starts. The daily-review workflow grades yesterday's ledgers
(`python pick_ledger.py grade`) against final box scores / final scores and stores the results, so the pages read a
finished record instead of fetching box scores. Slates before Nov 21 have no ledger: their records stay as they were.
"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence

KEY = "LEDGER:{kind}:{sport}:{day}"
SINCE = "2026-11-21"                     # the first slate with a ledger
STRONG_N = 15
PER_SPORT = 5                            # Nov 21: no one sport fills the list (the first earned list was 15 NCAAF Unders)
KEEP = ("sport", "kind", "pick", "player", "pid", "market", "side", "line", "price", "book", "chance", "money", "lock",
        "game", "time", "pickem_only", "edge", "use", "stake", "raw_chance", "earned", "earned_pre", "earned_edge", "rule_v", "kind",
        # game lines
        "league", "game_id", "money_market", "money_side", "money_line", "money_score", "kickoff", "app", "entry",
        # Dec 1 (owner): H2's own number (h2_line.py) and the capper league (league.py)
        "projection", "capper",
        # Dec 2 (owner): the official card's baseline (official.py)
        "lane", "app",
        # Dec 3 (owner): the 📣 Discord picks (discord_picks.py)
        "action", "why", "from_pick", "trend", "games", "flag")


# --------------------------------------------------------------------------- storage
_PAST: Dict = {}          # Nov 29 (audit): graded past days never change -- read once per process
_PAST_MAX = 600


def _settled_day(key: str) -> bool:
    """A ledger key for a day before yesterday (ET): graded, so it no longer changes."""
    try:
        from datetime import date, timedelta
        import props_engine as PE
        day = str(key).rsplit(":", 1)[-1]
        return day < (date.fromisoformat(PE._et_today()) - timedelta(days=1)).isoformat()
    except Exception:                                           # noqa: BLE001
        return False


def _get(key, get=None):
    injected = get is not None
    if get is None:
        import model_store as MS
        get = MS.get_setting
    mk = (id(get), key)                                         # the store it came from (tests swap it)
    if not injected and mk in _PAST:
        return _PAST[mk]
    try:
        v = get(key, None) or {}
    except Exception:                                           # noqa: BLE001
        return {}
    # Nov 29 (audit, plan 2: Model Performance spent 19 s reading ~90 small ledger keys one connection at a time)
    if not injected and v and v.get("graded_at") and str(key).startswith("LEDGER:") and _settled_day(key):
        if len(_PAST) >= _PAST_MAX:
            _PAST.pop(next(iter(_PAST)))
        _PAST[mk] = v
    return v


def _save(key, value, save=None) -> None:
    for mk in [m for m in _PAST if m[1] == key]:                # a re-grade of an old day replaces what was read
        _PAST.pop(mk, None)
    if save is None:
        import model_store as MS
        save = MS.save_setting
    try:
        save(key, value)
    except Exception:                                           # noqa: BLE001 -- the ledger is a bonus, never a failure
        pass


def row_key(r: Dict) -> str:
    if r.get("money_market"):
        return f"{r.get('game_id') or r.get('game')}|{r['money_market']}|{r.get('money_side')}"
    base = f"{r.get('sport')}|{r.get('pid') or (r.get('player') or '').lower()}|{r.get('market')}|{r.get('side')}"
    return f"{base}|{r['entry']}" if r.get("entry") else base       # Dec 7: one leg per pick'em entry (cto_picks)


def load(kind: str, sport: str, day: str, get=None) -> Dict:
    """{"rows": {key: row}, "graded_at": iso or None}."""
    got = _get(KEY.format(kind=kind, sport=sport, day=day), get)
    return {"rows": dict(got.get("rows") or {}), "graded_at": got.get("graded_at")}


def rows(kind: str, sport: str, day: str, get=None) -> List[Dict]:
    return sorted(load(kind, sport, day, get)["rows"].values(), key=lambda r: r.get("first_seen") or "")


def add(kind: str, sport: str, day: str, new: Sequence[Dict], now: Optional[datetime] = None, get=None,
        save=None) -> int:
    """Adds the picks not already in the ledger (first sighting wins). Returns how many were new."""
    if not new:
        return 0
    now = now or datetime.now(timezone.utc)
    key = KEY.format(kind=kind, sport=sport, day=day)
    cur = _get(key, get)
    have = dict(cur.get("rows") or {})
    n = 0
    try:                                                        # Nov 21: the rule version in force (rules.py)
        import rules as _RU
        rv = _RU.version({"strong": "strong", "money": "money_props", "games": "money_games",
                          "hot": "hot"}.get(kind, kind), day)
    except Exception:                                           # noqa: BLE001
        rv = None
    for r in new:
        k = row_key(r)
        if k in have:
            continue
        have[k] = dict({f: r.get(f) for f in KEEP if r.get(f) is not None}, first_seen=now.isoformat(timespec="seconds"),
                       rule_v=rv)
        n += 1
    if n:
        _save(key, dict(cur, rows=have), save)
    return n


# --------------------------------------------------------------------------- has the game started?
def _et():
    import pytz
    return pytz.timezone("US/Eastern")


def kick(day: str, time_txt: Optional[str]) -> Optional[datetime]:
    """"7:30 PM" on `day` (New York) as an aware datetime; times before 6 AM are the next morning's."""
    if not time_txt:
        return None
    try:
        t = datetime.strptime(str(time_txt).strip().upper(), "%I:%M %p").time()
    except ValueError:
        return None
    d = date.fromisoformat(day) + (timedelta(days=1) if t.hour < 6 else timedelta(0))
    return _et().localize(datetime.combine(d, t))


def started(day: str, r: Dict, now: Optional[datetime] = None) -> bool:
    now = now or datetime.now(timezone.utc)
    k = None
    if r.get("kickoff"):
        try:
            k = datetime.fromisoformat(str(r["kickoff"]).replace("Z", "+00:00"))
            k = k if k.tzinfo else k.replace(tzinfo=timezone.utc)
        except ValueError:
            k = None
    k = k or kick(day, r.get("time"))
    if k is None:                                               # no time: only today's slate, never a past one
        return day < now.astimezone(_et()).date().isoformat()
    return now >= k


# --------------------------------------------------------------------------- recording
def record_props(sport: str, day: str, money_rows: Sequence[Dict], now: Optional[datetime] = None) -> int:
    """Every 💰 prop a board shows (todays_best.save_props), games not started."""
    import props_engine as PE
    out = []
    for r in money_rows or []:
        if not r.get("money") or started(day, r, now):
            continue
        ch = r.get("raw_chance") if r.get("raw_chance") is not None else r.get("chance")   # the 💰 rule's own chance
        out.append(dict(r, stake=PE.stake_units(ch, r.get("price"), day=day)
                        if r.get("price") is not None else None))
    return add("money", sport, day, out, now)


def strong_keys() -> List[str]:
    """The Command Center's sports: in season, with a props model, not a lab."""
    import sports
    return [s.key for s in sports.selectable_sports(True)
            if s.has_projections and s.key not in sports.LAB_SPORTS and sports.in_season(s.key)]


def earned_edge(r: Dict) -> Optional[float]:
    """Nov 21: how far the earned chance clears what the price needs (a pick'em line: its break-even), in points."""
    import props_money as PM
    e = r.get("earned")
    if e is None:
        return None
    need = PM.needed(r.get("price"), bool(r.get("pickem_only")) or r.get("price") is None)
    return None if need is None else float(e) - need


def _today_et() -> str:
    try:
        import props_engine as PE
        return PE._et_today()
    except Exception:                                           # noqa: BLE001
        return datetime.now(timezone.utc).date().isoformat()


def strongest(picks: Sequence[Dict], n: int = STRONG_N) -> List[Dict]:
    """The Command Center's list. Nov 21 (owner: "proven edge A+"): ranked by EARNED edge -- the earned chance less
    what the price needs -- and only picks that clear it. Ranking by the model's raw chance picked out its biggest
    misses: Nov 20's top 15 averaged a 65% chance and went 7-8. Saved picks without an earned chance (before Nov 21)
    rank by chance, as before."""
    props = [r for r in picks if r.get("kind", "Prop") in ("Prop", "Game")]     # Nov 21: game-line 💰 too
    try:                                                        # Nov 21: markets switched off by their record
        import shutoff as _SO
        props = [r for r in props if r.get("kind") == "Game"
                 or not (_SO.is_off(r.get("sport"), r.get("market"), "money")
                         or _SO.is_off(r.get("sport"), r.get("market"), "lock", manual=False))]
        # (Nov 29: a rule paused by decision loses its 🔒 flag only -- its sport's picks keep their strongest-list place)
    except Exception:                                           # noqa: BLE001
        pass
    scored = [dict(r, earned_edge=earned_edge(r)) for r in props]
    if any(r["earned_edge"] is not None for r in scored):
        out, per = [], {}
        # Nov 22: picks still to come take the places first -- a started game's picks (kept so its results show) no
        # longer crowd out the evening games
        _day = _today_et()
        for r in sorted([r for r in scored if (r["earned_edge"] or 0) > 0],
                        key=lambda r: (started(_day, r), -r["earned_edge"])):
            sp = r.get("sport")
            if per.get(sp, 0) >= PER_SPORT:
                continue
            per[sp] = per.get(sp, 0) + 1
            out.append(r)
        return out[:n]
    return sorted(props, key=lambda r: -(r.get("chance") or 0))[:n]


def game_candidates(day: str, rows_=None) -> List[Dict]:
    """Nov 21 (owner: "will these pages pull into the top 15 if there are things identified?"): game-line 💰 picks as
    strongest-list rows -- every league the Money Score has promoted to 💰 (money_score.MONEY_LEAGUES: college
    basketball today; International Hoops, Tennis and the rest join the day their record earns it). Their earned chance
    is the Money Score's chance; each row carries what the Bet Log needs to log it."""
    import hoops_games_page as HG
    if rows_ is None:
        import money_score as MSC
        import todays_best as TB
        rows_ = TB.winner_rows(day, leagues=list(MSC.MONEY_LEAGUES))
    out = []
    for r in rows_ or []:
        if not r.get("money") or not r.get("money_market") or r.get("money_price") is None:
            continue
        rec = r.get("_rec") or {}
        try:
            it = HG.side_item(r.get("_full") or {}, r["money_market"], r.get("money_side"), line=r.get("money_line"),
                              price=r.get("money_price")) or {}
        except Exception:                                       # noqa: BLE001
            it = {}
        out.append(dict(it, kind="Game", sport=r.get("sport"), pick=r.get("money_pick"), price=r.get("money_price"),
                        book=r.get("price_book") or "", chance=r.get("money_chance"), earned=r.get("money_chance"),
                        raw_chance=r.get("chance") if r.get("winner") and r.get("money_pick", "").startswith(
                            str(r.get("winner"))) else None,
                        money=True, game=r.get("game"), time=r.get("time"), game_id=rec.get("game_id"),
                        kickoff=rec.get("kickoff"), money_market=r["money_market"], money_side=r.get("money_side"),
                        money_line=r.get("money_line"), money_score=r.get("money_score")))
    return out


def record_strong(day: str, now: Optional[datetime] = None, keys: Optional[Sequence[str]] = None, load_props=None,
                  games=None) -> int:
    """The strongest-15 list as it stands now, every pick whose game is still to start."""
    if load_props is None:
        import todays_best as TB
        load_props = TB.load_props
    picks = []
    for k in keys if keys is not None else strong_keys():
        picks += [dict(r, sport=r.get("sport") or k) for r in (load_props(k, day) or {}).get("rows") or []]
    try:
        picks += game_candidates(day) if games is None else list(games)
    except Exception:                                           # noqa: BLE001 -- props still record
        pass
    return add("strong", "ALL", day, [r for r in strongest(picks) if not started(day, r, now)], now)


def record_games(day: str, rows_: Sequence[Dict], now: Optional[datetime] = None) -> int:
    """The game-line 💰 (todays_best.winner_rows with money=True), games not started, per sport."""
    import props_engine as PE
    by: Dict[str, List[Dict]] = {}
    for r in rows_ or []:
        if not r.get("money") or not r.get("money_market"):
            continue
        rec = r.get("_rec") or {}
        g = dict(r, game_id=rec.get("game_id"), kickoff=rec.get("kickoff"), pick=r.get("money_pick"),
                 price=r.get("money_price"), book=r.get("price_book") or "",    # Nov 22: was the row's number
 chance=r.get("money_chance"),
                 stake=PE.stake_units(r.get("money_chance"), r.get("money_price"), day=day)
                 if r.get("money_price") is not None else None)
        if started(day, g, now):
            continue
        by.setdefault(r.get("sport") or "?", []).append(g)
    return sum(add("games", sp, day, rs, now) for sp, rs in by.items())


# --------------------------------------------------------------------------- grading
def grade_prop(r: Dict, results: Dict, actuals_by_name: Optional[Dict] = None) -> Optional[str]:
    """win / loss / push from the engine's final box scores (by player id), else the kickoff snapshots' actuals."""
    import props_engine as PE
    import retro as R
    import pick_records as PRK
    if r.get("line") is None or r.get("side") not in ("Over", "Under"):
        return None
    pid = r.get("pid")
    a = None
    if pid is not None:
        a = results.get(pid)
        if a is None:
            try:
                a = results.get(int(pid))
            except (TypeError, ValueError):
                a = None
    if a is not None:
        res = R.settle_bet_result(r.get("market"), r["side"], PE.threshold(float(r["line"])), a)   # board lines: N = N+
        if res in ("win", "loss", "push"):
            return res
    if actuals_by_name:
        mk = PRK.COMBO_KEY.get(r.get("market"), r.get("market"))
        act = actuals_by_name.get((PE.norm_name(r.get("player") or ""), mk))
        if act is not None:
            thr = PE.threshold(float(r["line"]))
            if act == thr:
                return "push"
            return "win" if (act > thr) == (r["side"] == "Over") else "loss"
    return None


def prop_actuals(sport: str, day: str) -> Dict:
    """{(player, market): actual} from the day's kickoff snapshots graded by the Postgame Review."""
    import model_store as MS
    import pick_records as PRK
    import postgame as PG
    import props_engine as PE
    snaps = MS.load_snapshots(sport, [day])
    if not snaps:
        return {}
    res = PG.fetch_results(sport, day, sorted({(s["team"], s["opp"]) for s in snaps}))
    return {(PE.norm_name(g.get("player") or ""), PRK.COMBO_KEY.get(g.get("market"), g.get("market"))): g["actual"]
            for g in PG.grade(snaps, res) if g.get("actual") is not None}


def _sport_results(sport: str, day: str, cache: Dict) -> tuple:
    if sport not in cache:
        import sports
        res, act = {}, {}
        try:
            eng = sports.get(sport).engine
            res = eng.get_player_results(day) or {} if eng is not None and hasattr(eng, "get_player_results") else {}
        except Exception as exc:                                # noqa: BLE001
            print(f"  {sport} {day}: box scores failed ({type(exc).__name__}: {exc})")
        try:
            act = prop_actuals(sport, day)
        except Exception as exc:                                # noqa: BLE001
            print(f"  {sport} {day}: snapshot actuals failed ({type(exc).__name__}: {exc})")
        cache[sport] = (res, act)
    return cache[sport]


DNP_SPORTS = ("NBA", "NCAAMB", "WNBA", "NHL")


def finished_games(sport: str, day: str, cache: Dict) -> List[tuple]:
    """[(away name, home name)] of the day's FINISHED games (the engine's schedule), cached per sport."""
    k = ("final", sport)
    if k not in cache:
        out = []
        try:
            import sports
            for g in sports.get(sport).engine.get_schedule(day) or []:
                done = g.get("status_state") == "post" or g.get("final") is True
                if done and g.get("away_name") and g.get("home_name"):
                    out.append((str(g["away_name"]).lower(), str(g["home_name"]).lower()))
        except Exception:                                       # noqa: BLE001
            pass
        cache[k] = out
    return cache[k]


FOOTBALL = ("NFL", "NCAAF")


def _team_match(label: str, name) -> bool:
    if str(label).strip().lower() == str(name or "").strip().lower():
        return True
    import ledger_close as LC
    return LC.same_team(label, name)


def football_final(r: Dict, day: str, cache: Dict) -> bool:
    """Nov 22 (health check: Elija Lofton, Caden High never graded): is the pick's football game over? From the season
    schedule (CFBD 'completed'; nflverse scores), the game starting on `day` (New York) or within the next day."""
    if " @ " not in str(r.get("game") or ""):
        return False
    k = ("fsched", r["sport"], day[:4])
    if k not in cache:
        try:
            import sports
            cache[k] = sports.get(r["sport"]).engine.get_schedule(int(day[:4])) or []
        except Exception:                                       # noqa: BLE001
            cache[k] = []
    away, home = [x.strip() for x in str(r["game"]).split(" @ ", 1)]
    d0 = date.fromisoformat(day)
    for g in cache[k]:
        when = str(g.get("start_date") or g.get("gameday") or g.get("game_date") or "")[:10]
        try:
            gd = date.fromisoformat(when)
        except ValueError:
            continue
        if not (d0 <= gd <= d0 + timedelta(days=1)):            # a 7:30 PM ET start is the next day in UTC
            continue
        if not (_team_match(away, g.get("away_team")) and _team_match(home, g.get("home_team"))):
            continue
        return bool(g.get("completed")) or (g.get("home_score") is not None and g.get("away_score") is not None
                                            and str(g.get("home_score")) not in ("", "nan"))
    return False


def dnp_void(r: Dict, day: str, cache: Dict) -> bool:
    """Nov 22 (health check: Tatum, P.J. Washington never graded): a player missing from the final box score of a
    FINISHED game didn't play -- the books void that prop, and so does the ledger.

    Football (Nov 22): the weekly stat lines list only players who recorded a stat, so a player missing from a
    finished game either didn't play (the books void) or played without a stat (a 0-catch Under wins). The ledger
    can't tell which, so it voids -- it never counts a win it can't show."""
    if r.get("sport") in FOOTBALL:
        return football_final(r, day, cache)
    if r.get("sport") not in DNP_SPORTS or " @ " not in str(r.get("game") or ""):
        return False
    away, home = [x.strip().lower() for x in str(r["game"]).split(" @ ", 1)]
    return any(a == away and h == home for a, h in finished_games(r["sport"], day, cache))


def grade_games(day: str, rows_: Sequence[Dict], recs: Optional[Dict] = None) -> None:
    import todays_best as TB
    if recs is None:
        recs = {}
        for r in TB.winner_rows(day, leagues=sorted({x.get("sport") for x in rows_ if x.get("sport")}), past=True):
            gid = (r.get("_rec") or {}).get("game_id")
            if gid is not None:
                recs[gid] = r.get("_full") or {}
    for r in rows_:
        p = recs.get(r.get("game_id"))
        if p:
            res = TB.grade_line(p, r.get("money_market"), r.get("money_side"), r.get("money_line"))
            if res:
                r["result"] = res
            if not r.get("close_checked"):                      # Nov 21: the close, the record's last capture
                try:
                    c = watched_close(day, r) or game_close(r, p)
                except Exception:                               # noqa: BLE001
                    c = None
                if c:
                    r.update(c)
                r["close_checked"] = True


# --------------------------------------------------------------------------- closing-line value (Nov 21)
# Owner, Nov 21: yes to measuring every SHOWN pick against the close -- the fast proof of an edge (2-3 weeks, not
# months). No extra odds credits: a prop's close is its last pre-game read (the kickoff snapshot -- model_store saves
# no read once a game starts), a game line's is the game record's last pre-game capture.
CLV_STEP = 0.01


def close_mark(kind: str, side: Optional[str], line0, price0, line1, price1) -> Dict:
    """{"clv_mark": beat / lost / same, "clv_pct", "close_line", "close_price"} for one pick: a line that moved our way
    is a beat, against us a loss; on the same line, the price (implied chance up 1+ point = beat). kind: "prop"
    (side Over / Under), "spread" (our side's line), "ml"."""
    import betlog as B
    import clv as CLV                                           # Dec 2: the one definition (clv.mark)
    out = {"close_line": line1, "close_price": price1, "clv_mark": CLV.mark(kind, side, line0, price0, line1, price1),
           "clv_pct": None}
    moved_line = (kind in ("prop", "spread") and line0 is not None and line1 is not None
                  and float(line0) != float(line1))
    if not moved_line and out["clv_mark"] is not None and price0 is not None and price1 is not None:
        try:
            d0, d1 = B.american_to_decimal(price0), B.american_to_decimal(price1)
            out["clv_pct"] = round((d0 / d1 - 1) * 100, 2)
        except Exception:                                       # noqa: BLE001
            pass
    return out


def _snap_closes(sport: str, day: str, cache: Dict) -> Dict:
    k = ("snap", sport)
    if k not in cache:
        import model_store as MS
        import props_engine as PE
        try:
            cache[k] = {(PE.norm_name(s.get("player") or ""), s.get("market")): s
                        for s in MS.load_snapshots(sport, [day])}
        except Exception:                                       # noqa: BLE001
            cache[k] = {}
    return cache[k]


def watched_close(day: str, r: Dict, cache: Optional[Dict] = None) -> Optional[Dict]:
    """Nov 22: the close captured minutes before the start (ledger_close.py, close_watch.py), when one landed."""
    import ledger_close as LC
    cache = {} if cache is None else cache
    if ("caps", day) not in cache:
        cache[("caps", day)] = LC.load(day)
    c = LC.captured(day, r.get("_key") or row_key(r), r.get("book"), cache[("caps", day)])
    if not c:
        return None
    if r.get("money_market"):
        kind = "ml" if r["money_market"] == "Moneyline" else "spread"
        out = close_mark(kind, None, r.get("money_line") if kind == "spread" else None, r.get("price"),
                         c.get("line") if kind == "spread" else None, c.get("price"))
    else:
        out = close_mark("prop", r.get("side"), r.get("line"), r.get("price"), c.get("line"), c.get("price"))
    return dict(out, close_src="watch", close_at=c.get("at"))


def prop_close(r: Dict, snaps: Dict) -> Optional[Dict]:
    import pick_records as PRK
    import props_engine as PE
    nm = PE.norm_name(r.get("player") or "")
    s = snaps.get((nm, r.get("market"))) or snaps.get((nm, PRK.COMBO_KEY.get(r.get("market"), r.get("market"))))
    if not s or r.get("side") not in ("Over", "Under"):
        return None
    p1 = s.get("over_price") if r["side"] == "Over" else s.get("under_price")
    return close_mark("prop", r["side"], r.get("line"), r.get("price"), s.get("line"), p1)


def game_close(r: Dict, full: Dict) -> Optional[Dict]:
    import hoops_games_page as HG
    if not full or not r.get("money_market"):
        return None
    try:
        it = HG.side_item(full, r["money_market"], r.get("money_side")) or {}
    except Exception:                                           # noqa: BLE001
        return None
    if r["money_market"] == "Moneyline":
        return close_mark("ml", None, None, r.get("price"), None, it.get("price"))
    return close_mark("spread", None, r.get("money_line"), r.get("price"), it.get("bet_line"), it.get("price"))


def grade_day(day: str, kinds=("money", "strong", "games", "hot", "cand", "league", "official", "discord", "cto", "ctopk", "capper",
                               "official_track"),
              sports_=None,
              get=None,
              save=None) -> Dict[str, str]:
    """Grades every ledger of `day` and stores the results. {ledger key: "w-l (ungraded u)"}."""
    out: Dict[str, str] = {}
    cache: Dict = {}
    sp_list = list(sports_ or ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB", "WNBA"))
    targets = [("strong", "ALL")] * ("strong" in kinds) + [("hot", "ALL")] * ("hot" in kinds)   # Nov 22: Hot Tickets
    targets += [("money", s) for s in sp_list] * ("money" in kinds)
    targets += [("games", s) for s in sp_list] * ("games" in kinds)
    targets += [("cand", s) for s in sp_list] * ("cand" in kinds)    # Nov 23: candidate rules (candidate_rules.py)
    targets += [("official", s) for s in sp_list] * ("official" in kinds)   # Dec 2: the official card (official.py)
    targets += [("discord", s) for s in sp_list] * ("discord" in kinds)     # Dec 3: 📣 Discord picks (discord_picks.py)
    targets += [("cto", s) for s in sp_list] * ("cto" in kinds)             # Dec 7: the CTO's singles (cto_picks.py)
    targets += [("ctopk", s) for s in sp_list] * ("ctopk" in kinds)         # Dec 7: the CTO's pick'em legs
    targets += [("capper", s) for s in sp_list] * ("capper" in kinds)       # Dec 10: the Capper Filter (capper_filter.py)
    targets += [("official_track", s) for s in sp_list] * ("official_track" in kinds)  # Dec 12: paused leagues (tracking_gate.py)
    if "league" in kinds:                                       # Dec 1: the capper league (league.py)
        try:
            import league as _LG
            targets += [("league", _LG.slug(c)) for c in _LG.cappers(get)]
        except Exception:                                       # noqa: BLE001
            pass
    for kind, sp in targets:
        key = KEY.format(kind=kind, sport=sp, day=day)
        cur = _get(key, get)
        rs = cur.get("rows") or {}
        if not rs or (cur.get("graded_at") and all(r.get("result") and r.get("close_checked") for r in rs.values())):
            continue                                            # nothing to grade, or already finished
        if kind in ("games", "cand"):
            grade_games(day, list(rs.values()))
        else:
            gm = [r for r in rs.values() if r.get("money_market")]          # Nov 21: game lines on the strong list
            if gm:
                grade_games(day, gm)
            for r in rs.values():
                if r.get("money_market"):
                    continue
                res, act = _sport_results(r.get("sport") or sp, day, cache)
                g = grade_prop(r, res, act)
                if not g and r.get("app"):                      # Dec 2: a pick'em leg -- the app board's own grader
                    g = _grade_pickem(r, day)
                if g:
                    r["result"] = g
                elif res and dnp_void(r, day, cache):
                    r["result"] = "void"
                if r.get("app"):                                # a pick'em leg has no book price to close against
                    r["close_checked"] = True
                if not r.get("close_checked"):                  # Nov 21: the close, from the last pre-game read
                    c = watched_close(day, r, cache) or prop_close(r, _snap_closes(r.get("sport") or sp, day, cache))
                    if c:
                        r.update(c)
                    r["close_checked"] = True
        cur = dict(cur, rows=rs, graded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        _save(key, cur, save)
        w = sum(r.get("result") == "win" for r in rs.values())
        l_ = sum(r.get("result") == "loss" for r in rs.values())
        u = sum(r.get("result") not in ("win", "loss", "push") for r in rs.values())
        out[key] = f"{w}-{l_} ({u} ungraded)"
    return out


def _grade_pickem(r: Dict, day: str) -> Optional[str]:
    """win / loss for an official pick'em leg from the final box score (pickem_slip.grade_lines); None while not final."""
    try:
        import pickem_slip as PKS
        leg = {"sport": r.get("sport"), "player": r.get("player"), "market": r.get("market"), "game": r.get("game"),
               "app_line": r.get("line"), "side": "More" if r.get("side") == "Over" else "Less", "chance": r.get("chance")}
        g = PKS.grade_lines([leg], day)
    except Exception:                                           # noqa: BLE001
        return None
    if not g:
        return None
    return "win" if g[0].get("hit") else "loss"


# --------------------------------------------------------------------------- records
def record(kind: str, sport: str, day: str, get=None) -> Optional[Dict]:
    """{"hits", "misses", "units" ($1 a pick at the shown price), "needed", "n", "ungraded"} of a graded ledger, or
    None when the slate has no ledger or it hasn't been graded yet."""
    import props_engine as PE
    if day < SINCE:
        return None
    led = load(kind, sport, day, get)
    if not led["rows"] or not led["graded_at"]:
        return None
    hits = misses = ung = 0
    units = need = 0.0
    priced = 0
    beat = sum(r.get("clv_mark") == "beat" for r in led["rows"].values())   # Nov 21: against the close, every pick
    lost = sum(r.get("clv_mark") == "lost" for r in led["rows"].values())
    pcts = [float(r["clv_pct"]) for r in led["rows"].values() if r.get("clv_pct") is not None]
    for r in led["rows"].values():
        res = r.get("result")
        if res not in ("win", "loss"):
            ung += res not in ("push", "void")
            continue
        hits += res == "win"
        misses += res == "loss"
        d = PE.decimal(r.get("price")) if r.get("price") is not None else None
        if d:
            units += (d - 1) if res == "win" else -1.0
            need += 1 / d
            priced += 1
    n = hits + misses
    if not n:
        return None
    return {"hits": hits, "misses": misses, "units": units, "needed": need / priced if priced else None,
            "priced": priced, "n": n, "ungraded": ung, "clv_beat": beat, "clv_lost": lost,
            "clv_pct_sum": sum(pcts), "clv_pct_n": len(pcts)}


# --------------------------------------------------------------------------- CLI
def main(argv: Optional[Sequence[str]] = None) -> int:
    import props_engine as PE
    argv = list(sys.argv[1:] if argv is None else argv)
    if (argv[0] if argv else "grade") == "grade":
        today = date.fromisoformat(PE._et_today())
        days = [argv[1]] if len(argv) > 1 else [(today - timedelta(days=k)).isoformat() for k in (1, 2, 3)]
        for d in days:
            got = grade_day(d)
            for k, v in got.items():
                if ":league:" not in k:                         # Dec 1: cappers' names stay out of the public logs
                    print(f"{k}: {v}")
            n = sum(":league:" in k for k in got)
            if n:
                print(f"{d}: {n} capper ledger(s) graded")
        return 0
    print("usage: python pick_ledger.py grade [YYYY-MM-DD]")
    return 2


if __name__ == "__main__":
    sys.exit(main())


def since_record(kind: str, sport: str, start: str, end: str, get=None) -> Optional[Dict]:
    """Nov 21 (rules.py): a ledger's record summed over slates start..end -- one rule version's own record."""
    d0, d1 = date.fromisoformat(max(start, SINCE)), date.fromisoformat(end)
    acc = {"hits": 0, "misses": 0, "units": 0.0, "need_sum": 0.0, "priced": 0, "slates": 0, "clv_beat": 0,
           "clv_lost": 0, "clv_pct_sum": 0.0, "clv_pct_n": 0}
    while d0 <= d1:
        r = record(kind, sport, d0.isoformat(), get)
        if r:
            acc["hits"] += r["hits"]
            acc["misses"] += r["misses"]
            acc["units"] += r["units"]
            acc["need_sum"] += (r["needed"] or 0) * r["priced"]
            acc["priced"] += r["priced"]
            acc["slates"] += 1
            for f in ("clv_beat", "clv_lost", "clv_pct_sum", "clv_pct_n"):
                acc[f] += r.get(f) or 0
        d0 += timedelta(days=1)
    n = acc["hits"] + acc["misses"]
    if not n:
        return None
    moved = acc["clv_beat"] + acc["clv_lost"]
    return dict(acc, n=n, hit_rate=acc["hits"] / n, needed=acc["need_sum"] / acc["priced"] if acc["priced"] else None,
                roi=acc["units"] / acc["priced"] if acc["priced"] else None,
                beat_rate=acc["clv_beat"] / moved if moved else None, clv_moved=moved,
                clv_avg=acc["clv_pct_sum"] / acc["clv_pct_n"] if acc["clv_pct_n"] else None)


def rule_records(end: str, sports_=("NBA", "NHL", "NFL", "NCAAF", "NCAAMB"), get=None) -> List[Dict]:
    """Each current rule version's own record, from the day it started (rules.py): the strongest list, 💰 props and
    💰 game lines per sport."""
    import rules as RU
    out = []
    targets = [("strong", "ALL", "strong")] + [("money", s, "money_props") for s in sports_] + \
              [("games", s, "money_games") for s in sports_]
    for kind, sp, rule in targets:
        cur = RU.current(rule)
        r = since_record(kind, sp, cur["from"], end, get)
        if r:
            out.append(dict(r, kind=kind, sport=sp, rule=rule, v=cur["v"], since=cur["from"]))
    return out
