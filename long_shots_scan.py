"""
long_shots_scan.py — the day's long shots, scanned ahead of time (Nov 14).

Owner: on Today's best, show the top 3-4 most probable long shots for each sport that has a Long Shots tab (NBA, NFL);
and the public build should see the long shots without spending Odds API credits on every click.

Once every few hours (warm-slates, and the afternoon picks run) this runs the Long Shots finder over every game today
that hasn't started -- the same model reads, alternate lines and honest (tail-corrected) chances as the page -- and
saves:
  * each game's alternate prices in the odds archive (the page's look-back and the public page read them, free);
  * `longshots:<SPORT>:<date>` = {"at", "rows": every rung priced +400 or longer that the honest chance says is worth
    it, "top": the TOP_N most probable of those}.

"Most probable long shot" here = priced +MIN_PRICE or longer, worth more than its price at the honest chance
(EV > 0), no "check news" / thin-sample flag, the model's projection within 25% of the book's main line (agrees()),
one rung per player, highest honest chance first. Testing so far: only
NBA Assists (+27%) and NFL Rush Yards (+32-36%) value rungs have made money -- the rest lost 19-32% -- so those are
marked "tested".
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence

SPORTS = ("NBA", "NFL", "NHL", "NCAAF")
MIN_PRICE = 400
TOP_N = 4
EVERY_H = 3.0
KEY = "longshots:{sport}:{date}"
# Dec 1 (owner: he found his side tickets "navigating through the long shot suggestions in the player cards" -- the full
# alt ladders, not only the +400 list): every priced rung the finder sees, per game, for the long-shot finder
# (pocket_sgp.py). A separate key: the scan's own rows and their record don't change.
LADDER_KEY = "lsladder:{sport}:{date}"
LADDER_MIN_PRICE = -250                  # shorter than this adds almost nothing to a ticket
LADDER_MIN_EV = -0.12                    # fair-ish or better at the honest chance
ALT_ARCHIVE = ["long_shots_alt"]
# Nov 14: NBA Assists, NFL Rush Yards, NCAAF Rush / Receiving Yards were positive in testing. Nov 30 (deep audit, the
# scan's own saved rungs Nov 1-29): NFL Rush Yards +21% (219 rungs), NCAAF Rush Yards -0.3% (298), NCAAF Receiving
# Yards -7.9% (264), NBA Assists -16.5% (542) -- the two that lost on the live record are no longer "tested".
TESTED = {"NFL": ("Rush Yards",), "NCAAF": ("Rush Yards",)}


SKIP = {"NCAAF": ("Pass Yards",)}                   # Nov 14: college Pass Yards value rungs lost 27-33% in testing
AGREE = 0.25              # projection within 25% (or 1 unit) of the book's own main line


def agrees(r: Dict, tol: float = AGREE) -> bool:
    """Nov 14: the model and the book roughly agree on the player's normal night. The first scan's "most probable"
    rungs were the model's biggest disagreements (7.5 assists projected vs the book's 4.5) -- and in testing, where
    the model disagrees with the book, the book is usually right (it knows about a role or minutes change). A long
    shot here should be a tail outcome on a normal night, not a bet that the book has the player wrong."""
    proj, main = r.get("Projection"), r.get("Main line")
    if proj is None or main is None:
        return False
    return abs(float(proj) - float(main)) <= max(tol * float(main), 1.0)


def pick_top(rows: Sequence[Dict], n: int = TOP_N, min_price: int = MIN_PRICE) -> List[Dict]:
    """The n most probable value long shots, one per player, where the model and the book agree on the main line."""
    ok = [r for r in rows if (r.get("Price") or 0) >= min_price and (r.get("EV per $1") or 0) > 0
          and not r.get("Flags") and agrees(r)]
    ok.sort(key=lambda r: (-(r.get("Honest chance") or 0), -(r.get("EV per $1") or 0)))
    out, seen = [], set()
    for r in ok:
        if r.get("Player") in seen:
            continue
        seen.add(r.get("Player"))
        out.append(r)
        if len(out) >= n:
            break
    return out


def _slim(r: Dict, sport: str, game: str, time_: str) -> Dict:
    keep = ("Player", "Bet", "Market", "Price", "Book says", "Honest chance", "Model raw", "EV per $1", "Projection",
            "Before record", "EV before record",
            "Main line", "Flags", "player", "market", "side", "line", "price", "book", "pid")
    out = {k: r.get(k) for k in keep if k in r}
    out.update(sport=sport, game=game, time=time_, tested=r.get("Market") in TESTED.get(sport, ()),
               pick=r.get("pick") or f"{r.get('Player')} {r.get('Bet')}", chance=r.get("Honest chance"))
    return out


PER_MARKET = 40


def cap_rows(found: Sequence[Dict], n: int = 200) -> List[Dict]:
    """The saved rows: the n most likely, plus every row in a tested market past that. Nov 29 (audit: no NFL ticket on
    a 10-game Sunday): the cap kept the 200 most likely rungs -- 97 receiving-yard and 60 passing-yard rungs crowded out
    all but 34 of the rush-yard rungs, the only NFL market the ticket may use."""
    # Nov 29 (owner: the NFL defense): at most PER_MARKET rungs from any one untested market, so receiving yards can't
    # fill the list and every market shows its best -- the tested markets keep every rung
    out, per = [], {}
    for r in found:
        if r.get("tested"):
            out.append(r)
            continue
        k = r.get("Market")
        if per.get(k, 0) < PER_MARKET and sum(per.values()) < n:
            per[k] = per.get(k, 0) + 1
            out.append(r)
    return out


def scan(sport: str, day: str, api_key: str, book: str = "draftkings", now: Optional[datetime] = None) -> Dict:
    import best_bets_data as BBD
    import book_menu as BM
    import long_shots as LS
    import model_store as MS
    import odds_api as O
    import position_lines as PL
    import props_engine as PE
    import sports
    now = now or datetime.now(timezone.utc)
    sp = sports.get(sport)
    slate_rows, meta = sp.engine.build_slate(day)
    team_by = {PE.norm_name(str(r.get("Player") or "")): r.get("Team") for r in slate_rows or []}   # Dec 1: finder
    def _today(m):                                              # NFL's slate is the week: keep today's games
        d = sports.game_dt(m.get("game_date"))
        return d.strftime("%Y-%m-%d") == day if d else str(m.get("game_date") or day)[:10] == day
    meta = [m for m in meta or [] if _today(m)]
    if not meta:
        return {"at": now.isoformat(), "rows": [], "top": [], "games": 0}
    offers = BBD.recent_offers(sport, day, api_key)      # Nov 16: the board warm-slates just built, when fresh
    reads = BBD.slate_reads_for(sport, day, meta, offers, book) or {}
    evs = O.fetch_events_all(api_key, sport=sp.odds_sport_key)
    alts = list(LS.SPORTS[sport]["alt"])
    found, games, ladder = [], 0, []
    for g in meta:
        ev = PL.match_event(evs, g["home_name"], g["away_name"])
        if not ev:
            continue
        try:
            ko = datetime.fromisoformat(str(ev.get("commence_time")).replace("Z", "+00:00"))
        except ValueError:
            ko = None
        if ko and ko <= now:                                    # started: the alternate prices are live prices
            continue
        res = BM.fetch_menu(api_key, sp.odds_sport_key, [ev["id"]], alts, book,
                            feed_by_event={ev["id"]: ev.get("_feed") or sp.odds_sport_key})
        quotes = res.get("quotes") or []
        if not quotes:
            continue
        games += 1
        try:
            MS.save_odds(sport, day, g.get("home_name") or "", g.get("away_name") or "", ALT_ARCHIVE,
                         {"offers": quotes}, ev.get("commence_time"))
        except Exception:                                       # noqa: BLE001
            pass
        import pytz
        import todays_best as _TBl
        t = "" if not ko else _TBl.listed(ko.astimezone(pytz.timezone("US/Eastern"))).strftime("%-I:%M %p")
        rows = LS.finder({k: v for k, v in reads.items() if v.get("game") == g["label"]}, quotes, PE.norm_name,
                         PE.prob_over, sport=sport)
        # Nov 30: the same rungs as before are kept (worth it at the chance before the long shots' own record), so the
        # record keeps measuring one population; the page, Today and the ticket show only those still worth it after
        found += [_slim(r, sport, g["label"], t) for r in rows
                  if (r.get("Price") or 0) >= MIN_PRICE and (r.get("EV before record", r.get("EV per $1")) or 0) > 0
                  and r.get("Market") not in SKIP.get(sport, ())]
        ladder += [dict(_slim(r, sport, g["label"], t), _n=r.get("_n"),
                        Team=r.get("Team") or team_by.get(PE.norm_name(str(r.get("Player") or "")))) for r in rows
                   if (r.get("Price") or -9999) >= LADDER_MIN_PRICE and (r.get("EV per $1") or -1) >= LADDER_MIN_EV]
    found.sort(key=lambda r: -(r.get("Honest chance") or 0))
    res = {"at": now.isoformat(), "rows": cap_rows(found), "top": pick_top(found), "games": games, "ladder": ladder}
    return recheck(res, sport) or res                                       # Nov 18: tonight's injury report too


def note(r: Dict) -> str:
    """Tested (made money in testing), new (no tail study yet: the NFL defense, Nov 29), or tested and lost."""
    import long_shots as LS
    if r.get("tested"):
        return TESTED_NOTE
    tail = (LS.SPORTS.get(r.get("sport") or "") or {}).get("tail") or {}
    if (r.get("sport") not in (None, "NBA") and r.get("Market") not in tail
            and (r.get("sport"), r.get("Market")) not in LS.LIVE_MEASURED):   # Nov 30: a live record counts as tested
        return NEW_NOTE
    return UNTESTED_NOTE


TESTED_NOTE = "✅ Tested market: positive in testing so far (promising, not proven)"
UNTESTED_NOTE = "Other market: these lost overall in testing"
NEW_NOTE = "🆕 New market: collecting results — not tested yet"


def lead_cards(saved: Optional[Dict], n: int = TOP_N) -> List[Dict]:
    """Nov 16: the Long Shots page's lead -- the day's scan as cards, tested markets first, then the most probable.
    Each: {pick, price, chance, book, ev, game, time, tested, note}. Empty when there is no scan yet."""
    top = list((saved or {}).get("top") or [])
    top.sort(key=lambda r: (not r.get("tested"), -(r.get("Honest chance") or 0)))
    return [{"pick": r.get("pick") or f"{r.get('Player')} {r.get('Bet')}", "price": r.get("Price"),
             "chance": r.get("Honest chance"), "book": r.get("Book says"), "ev": r.get("EV per $1"),
             "game": r.get("game") or "", "time": r.get("time") or "", "tested": bool(r.get("tested")),
             "note": note(r), "Player": r.get("Player"), "Market": r.get("Market"), "Bet": r.get("Bet"),
             "Game": r.get("game") or ""} for r in top[:n]]          # Nov 30 (owner): each card opens the player card


def sorted_rows(saved: Optional[Dict]) -> List[Dict]:
    """The scan's own rows (Player, Bet, Market ...), in all_rows' order."""
    return sorted((saved or {}).get("rows") or [], key=lambda r: (not r.get("tested"), -(r.get("Honest chance") or 0)))


def value_rows(saved: Optional[Dict]) -> List[Dict]:
    """Nov 30: the scan's rows still worth their price at the honest chance after the long shots' own record
    (long_shots.LIVE_CAL), in sorted_rows' order. The record itself grades every saved row (sorted_rows)."""
    return [r for r in sorted_rows(saved) if r.get("EV per $1") is None or r["EV per $1"] > 0]


def all_rows(saved: Optional[Dict]) -> List[Dict]:
    """Every value long shot in the day's scan as table rows, tested markets first, then the most probable."""
    rows = value_rows(saved)
    return [{"Time": r.get("time") or "", "Game": r.get("game") or "", "Pick": r.get("pick"), "Price": r.get("Price"),
             "Honest chance": r.get("Honest chance"), "Book says": r.get("Book says"), "EV per $1": r.get("EV per $1"),
             "Market": ("✅ " if r.get("tested") else "") + str(r.get("Market") or "")} for r in rows]


def load(sport: str, day: str, get=None, live: Optional[bool] = None) -> Optional[Dict]:
    """The day's saved scan. live (default: on for the real store): re-checked against tonight's injury report."""
    try:
        import model_store as MS
        saved = (get or MS.get_setting)(KEY.format(sport=sport, date=day))
    except Exception:                                           # noqa: BLE001
        return None
    if live is None:                                            # Nov 19: today's injury report only means today
        try:
            import pytz
            live = get is None and day == datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
        except Exception:                                       # noqa: BLE001
            live = False
    saved = recalibrate(saved, sport)
    if live:
        saved = recheck(saved, sport)
    return saved


def recalibrate(saved: Optional[Dict], sport: str) -> Optional[Dict]:
    """Nov 30: a scan saved before the long shots' own record was applied (long_shots.LIVE_CAL) -- its rows carry no
    "Before record" -- is re-read with it, and its top picks chosen again, so it never shows the old chances. The rows
    stay the same rungs (the record grades them either way)."""
    if not saved or not saved.get("rows") or any("Before record" in r for r in saved["rows"]):
        return saved
    import long_shots as LS

    def fix(r):
        h, p = r.get("Honest chance"), r.get("Price")
        if h is None or not p:
            return r
        c = LS.live_cal(float(h), r.get("Market") or "", sport)
        dec = 1 + (float(p) / 100 if float(p) > 0 else 100 / -float(p))
        return dict(r, **{"Before record": h, "EV before record": r.get("EV per $1"), "Honest chance": c,
                          "chance": c, "EV per $1": c * dec - 1, "tested": r.get("Market") in TESTED.get(sport, ())})
    rows = [fix(r) for r in saved["rows"]]
    rows.sort(key=lambda r: -(r.get("Honest chance") or 0))
    return dict(saved, rows=rows, top=pick_top(rows))


def _rung(r: Dict) -> Optional[float]:
    try:
        return float(str(r.get("Bet") or "").split("+", 1)[0])
    except ValueError:
        return 1.0 if r.get("Market") == "Anytime TD" else None     # Nov 29: a yes/no market is the 1+ rung


def rebuild_past(sport: str, day: str, snaps=None, results=None, load_odds=None) -> Dict:
    """Nov 19 (owner: "for the NBA I do not get a chance to see how the long shots did"): a past day's long shots
    rebuilt when its saved scan is gone (Nov 18's was overwritten by the 11:25 PM rescan). Each game's graded reads
    and the alternate prices the scan archived before tip-off go through the Long Shots look-back (long_shots.lookback:
    the same rungs, honest chances re-fitted from the saved projection -- close to what the scan showed, not
    identical), then the scan's own rules: +400 or longer, worth its price, model and book agreeing on the main line,
    the most probable one per player on top. Every row carries Actual and Hit."""
    import long_shots as LS
    import model_store as MS
    import postgame as PG
    import props_engine as PE
    snaps = MS.load_snapshots(sport, [day]) if snaps is None else snaps
    if not snaps:
        return {"at": None, "rows": [], "top": [], "games": 0, "rebuilt": True}
    try:
        results = PG.fetch_results(sport, day, sorted({(s["team"], s["opp"]) for s in snaps})) if results is None \
            else results
    except Exception:                                           # noqa: BLE001
        results = {}
    graded = PG.grade(snaps, results)
    load_odds = load_odds or (lambda h, a: MS.load_odds(sport, day, h, a, ALT_ARCHIVE))
    rows, games = [], 0
    for game in sorted({g.get("game") for g in graded if g.get("game") and " @ " in g.get("game")}):
        away, home = game.split(" @ ", 1)
        quotes = ((load_odds(home, away) or {}).get("offers")) or []
        if not quotes:
            continue
        games += 1
        when = next((g.get("kickoff") for g in graded if g.get("game") == game and g.get("kickoff")), None)
        try:
            import pytz
            t = datetime.fromisoformat(str(when).replace("Z", "+00:00")).astimezone(
                pytz.timezone("US/Eastern")).strftime("%-I:%M %p") if when else ""
        except ValueError:
            t = ""
        for r in LS.lookback([g for g in graded if g.get("game") == game], quotes, PE.norm_name, sport=sport):
            if (r.get("Price") or 0) < MIN_PRICE or (r.get("EV per $1") or 0) <= 0 or r.get("Market") in SKIP.get(sport, ()):
                continue
            rows.append(dict(r, game=game, time=t, pick=f"{r['Player']} {r['Bet']}", chance=r.get("Honest chance"),
                             tested=r.get("Market") in TESTED.get(sport, ()), Flags=[]))
    rows.sort(key=lambda r: -(r.get("Honest chance") or 0))
    return {"at": None, "rows": rows, "top": pick_top(rows), "games": games, "rebuilt": True}


def grade_saved(rows: Sequence[Dict], sport: str, day: str, snaps=None, results=None) -> List[Dict]:
    """Nov 19 (owner: yesterday's Today's best had no result on its long shots): each saved long shot with "Actual"
    and "Hit" (✅ / ❌; None while the box score isn't final or the player isn't found) from that night's box scores.
    The player's team comes from that night's prop snapshots."""
    import model_store as MS
    import postgame as PG
    import props_engine as PE
    rows = [dict(r) for r in rows or []]
    if not rows or all("Hit" in r for r in rows):              # rebuilt rows are graded already
        return rows
    snaps = MS.load_snapshots(sport, [day]) if snaps is None else snaps
    team_of = {}
    for s in snaps or []:
        team_of.setdefault(PE.norm_name(s.get("player")), (s.get("team"), s.get("opp")))
    games = sorted({team_of[k] for k in (PE.norm_name(r.get("Player")) for r in rows) if k in team_of})
    try:
        results = PG.fetch_results(sport, day, games) if results is None else results
    except Exception:                                           # noqa: BLE001
        results = {}
    for r in rows:
        r["Actual"], r["Hit"] = None, None
        key = team_of.get(PE.norm_name(r.get("Player")))
        box = (results or {}).get(key) if key else None
        if not box or not box.get("final"):
            continue
        tk = PG._team_key(sport, box, key[0])
        roster = (box["teams"].get(tk) or {}) if tk is not None else {}
        nm = PG._norm(PE.norm_name(r.get("Player")))
        stats = roster.get(nm) or roster.get(PG._alias_name(nm, roster) or "")
        n = _rung(r)
        if stats is None or n is None:
            continue
        val = PG.stat_value(sport, r.get("Market") or "", stats)
        if val is None:
            continue
        r["Actual"], r["Hit"] = val, ("✅" if val >= n else "❌")
    return rows


def recheck(saved: Optional[Dict], sport: str, status=None) -> Optional[Dict]:
    """Nov 18 (RJ Barrett, ruled out at 5:55 PM, topped the 4:13 PM scan): drop rungs for players now ruled out,
    keep questionable ones in the full list with a flag but out of the top picks, and re-pick the top."""
    if not saved or not saved.get("rows"):
        return saved
    try:
        import injury_check as IC
        status = status or (lambda name: IC.status(sport, name))
        rows = []
        for r in saved["rows"]:
            s = status(r.get("Player"))
            if s == "out":
                continue
            if s == "questionable":
                r = dict(r, Flags=list(r.get("Flags") or []) + ["questionable tonight — check news"],
                         pick=f"{r.get('pick')} (questionable)")
            rows.append(r)
        if len(rows) == len(saved["rows"]) and not any(status(r.get("Player")) for r in rows):
            return saved
        return {**saved, "rows": rows, "top": pick_top(rows), "rechecked": True}
    except Exception:                                           # noqa: BLE001
        return saved


def stale(saved: Optional[Dict], now: Optional[datetime] = None, hours: float = EVERY_H) -> bool:
    if not saved or not saved.get("at"):
        return True
    try:
        t = datetime.fromisoformat(str(saved["at"]))
    except ValueError:
        return True
    return ((now or datetime.now(timezone.utc)) - t).total_seconds() > hours * 3600


def run(day: Optional[str] = None, force: bool = False) -> Dict[str, Dict]:
    import model_store as MS
    import pytz
    import sports
    api = os.environ.get("ODDS_API_KEY", "")
    day = day or datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    out = {}
    for sp in SPORTS:
        if not sports.in_season(sp) or not api:
            continue
        if not force and not stale(load(sp, day, live=False)):
            out[sp] = {"skipped": "scanned under 3 hours ago"}
            continue
        try:
            res = scan(sp, day, api)
            ladder = res.pop("ladder", None) or []
            fresh = list(res.get("rows") or [])               # Nov 28: games not started yet (the ticket's pool)
            # Nov 19: a late rescan skips the games that have started -- keep their rows as they were (the 11:25 PM
            # scan on Nov 18 saved an empty list over the day's long shots)
            old = load(sp, day, live=False) or {}
            seen = {r.get("game") for r in res.get("rows") or []}
            kept = [r for r in old.get("rows") or [] if r.get("game") not in seen]
            if kept:
                res["rows"] = (res.get("rows") or []) + kept
                res["top"] = pick_top(res["rows"])
            MS.save_setting(KEY.format(sport=sp, date=day), res)
            try:                                                # Nov 28: the day's first long-shot ticket, saved once
                import longshot_ticket as LT
                if sp in LT.SPORTS:
                    # only games that haven't started: the record is what a member could still have bet
                    LT.save_first(sp, day, LT.build((recheck({"rows": fresh}, sp) or {}).get("rows") or []),
                                  res.get("at") or "")
            except Exception:                                   # noqa: BLE001
                pass
            try:                                                # Dec 1: the full ladders + the long-shot finder
                import pocket_sgp as PS
                out[sp + " finder"] = PS.save_ladder_and_board(sp, day, ladder, res.get("at") or "")
            except Exception as exc:                            # noqa: BLE001
                out[sp + " finder"] = {"error": f"{type(exc).__name__}: {exc}"}
            out[sp] = {"games": res["games"], "value_rungs": len(res["rows"]),
                       "top": [f"{r['Player']} {r['Bet']} {int(r['Price']):+d} ({r['Honest chance']:.0%})" for r in res["top"]]}
        except Exception as exc:                                # noqa: BLE001 -- one sport never stops the other
            out[sp] = {"error": f"{type(exc).__name__}: {exc}"}
    try:                                                        # Nov 28: grade the last few days' tickets
        import longshot_ticket as LT
        out["TICKETS"] = LT.grade_recent(datetime.strptime(day, "%Y-%m-%d").date())
    except Exception as exc:                                    # noqa: BLE001
        out["TICKETS"] = {"error": f"{type(exc).__name__}: {exc}"}
    try:                                                        # Dec 1: grade the long-shot finder's boards
        import pocket_sgp as PS
        out["FINDER"] = PS.grade_recent(datetime.strptime(day, "%Y-%m-%d").date())
    except Exception as exc:                                    # noqa: BLE001
        out["FINDER"] = {"error": f"{type(exc).__name__}: {exc}"}
    try:                                                        # Nov 14: soccer anytime goalscorers (lab_long_shots)
        import lab_long_shots as LLS
        out["SOCCER"] = LLS.run_scorers(day, force=force)
    except Exception as exc:                                    # noqa: BLE001
        out["SOCCER"] = {"error": f"{type(exc).__name__}: {exc}"}
    return out


if __name__ == "__main__":
    for k, v in run(force="--force" in sys.argv).items():
        print(k, v)


# --------------------------------------------------------------------------- Dec 5: the lead cards' record
RECORD_KEY = "lsrecord:{sport}:{date}"


def _lead_rows(saved: Optional[Dict], n: int = TOP_N) -> List[Dict]:
    """The scan rows behind lead_cards (same order): what the Long Shots page shows members first."""
    top = list((saved or {}).get("top") or [])
    top.sort(key=lambda r: (not r.get("tested"), -(r.get("Honest chance") or 0)))
    return top[:n]


def day_record(sport: str, day: str, get=None, save=None, grade=None) -> Dict:
    """Dec 5 (owner: "please include the members long shots"): the day's lead long shots graded from the box scores,
    one unit each at the price shown -> {w, l, units, open}. Graded once and saved (a small summary per sport and day),
    so the page adds up saved numbers instead of re-reading box scores on the members' server."""
    import model_store as MS
    get = get or MS.get_setting
    save = save or MS.save_setting
    key = RECORD_KEY.format(sport=sport, date=day)
    try:
        got = get(key)
    except Exception:                                           # noqa: BLE001
        got = None
    if got and "be" in got:                                     # Dec 5: summaries saved before "be" are re-graded once
        return got
    picks = _lead_rows(load(sport, day, live=False))
    graded = (grade or grade_saved)(picks, sport, day) if picks else []
    out = {"w": 0, "l": 0, "units": 0.0, "open": 0, "be": 0.0}
    for r in graded:
        if r.get("Hit") in ("✅", "❌"):
            try:
                a = float(r.get("Price"))
                out["be"] += (100 / (a + 100) if a > 0 else -a / (-a + 100)) if abs(a) >= 100 else 0.0
            except (TypeError, ValueError):
                pass
        if r.get("Hit") == "✅":
            out["w"] += 1
            out["units"] += float(r.get("Price") or 0) / 100
        elif r.get("Hit") == "❌":
            out["l"] += 1
            out["units"] -= 1
        else:
            out["open"] += 1
    if not out["open"]:                                         # settled (or nothing listed): never graded again
        try:
            save(key, out)
        except Exception:                                       # noqa: BLE001
            pass
    return out


def record(today: str, sports_: Sequence[str] = SPORTS, days: int = 30, get=None, save=None, grade=None) -> Dict:
    """{"total": {w, l, units}, "yday": {w, l, units}} over the last `days` days (yesterday back)."""
    from datetime import date, timedelta
    t0 = date.fromisoformat(today)
    tot, yd = {"w": 0, "l": 0, "units": 0.0, "be": 0.0}, {"w": 0, "l": 0, "units": 0.0, "be": 0.0}
    for i in range(1, days + 1):
        d = (t0 - timedelta(days=i)).isoformat()
        for sp in sports_:
            r = day_record(sp, d, get=get, save=save, grade=grade)
            for acc in ((tot, yd) if i == 1 else (tot,)):
                acc["w"] += r.get("w", 0)
                acc["l"] += r.get("l", 0)
                acc["units"] += r.get("units", 0.0)
                acc["be"] += r.get("be", 0.0)
    return {"total": tot, "yday": yd}
