"""
rule_scoreboard.py -- every rule's forward record, trend and distance to its next gate (Nov 26).

Owner, Nov 26 (approving the H2 Rulebook): "I need some kind of trend metrics to go along with this so I can track as
I go." The Rulebook's lifecycle: Candidate -> Paper -> Live test -> Proven, with Gate 1 (Paper -> Live test: 100+ picks
over 10+ slate days -- 4+ game weeks in the weekly sports -- at +2% per $1, both halves at or above break-even, the
close moving toward the pick 50%+ of the time) and Gate 2 (Live test -> Proven: 300+ picks over 10+ slate days -- 6+
weeks -- at +2%, the low end of the 90% range above zero, both halves making money, the close 50%+). Close gap keeps
the gate it was given on Nov 23 (200 games at 55%+).

Scored from what the platform already grades, at the prices the picks carried:
  * 💰 Money props, every props sport, live or paper -- graded pre-game reads in the 💰 band
    (props_engine.snapshot_in_band: the rule itself, whether or not 💰 is switched on);
  * 🔒 Most probable, every props sport -- graded reads props_engine.is_lock flags;
  * the prop Under rules (candidate_rules.PROP_RULES), from their start dates;
  * 💰 Money Score game lines -- past winner_rows in the band (money_score.row_in_band), paused or not;
  * 🧪 Close gap -- its own ledger (pick_ledger kind "cand").
The last WINDOW days (the shut-off's window), saved compactly under KEY for the Rule scoreboard page. Prints counts only
(the job logs are public).
"""
from __future__ import annotations

import math
import random
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

KEY = "rules:scoreboard"
WINDOW = 60
SPORTS = ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")
WEEKLY = ("NFL", "NCAAF")
GATE1 = {"n": 100, "days": 10, "weeks": 4, "roi": 0.02}
GATE2 = {"n": 300, "days": 10, "weeks": 6, "roi": 0.02}
CLOSE_GAP_GATE = {"n": 200, "hit": 0.55}
MIN_BEAT = 0.50
LABELS = {"money_props": "💰 Money props", "lock": "🔒 Most probable", "money_games": "💰 Money Score game lines",
          "close_gap": "🧪 Close gap", "nfl_under_vs_fav": "🧪 NFL Under vs the favorite",
          "ncaaf_under": "🧪 College football Under", "ncaaf_under_same": "🧪 College football Under, model & market agree",
          "longshot_single": "🎯 Long shots as singles", "longshot_ticket": "🎟️ Long-shot ticket",
          "longshot_def": "🛡️ Defensive long shots", "pickem_entry": "📱 Pick'em entry lines",
          "live_prop": "📡 Live player props", "live_spread": "📡 Live spreads", "live_total": "📡 Live totals",
          "live_moneyline": "📡 Live moneylines",
          "official_all": "📋 Official record (all)", "official_overs": "🧪 Official record, Overs only",
          "official_no_nhl": "🧪 Official record without NHL", "discord_all": "📣 Discord picks (all)",
          "discord_no_few": "🧪 Discord picks without 🩹 few-games picks",
          "official_best_price": "💲 Official record at the best book price when posted",
          "official_edge_cap": "🧪 Official record, model no more than 10 points above the book",
          "official_market_agrees": "🧪 Official record, price didn't get cheaper before the game",
          "lean_road_mid": "📝 Spread lean on the road team, mid-size gap",
          "lean_dog": "📝 Spread lean on the underdog"}
# Dec 6 (owner: "why wait until tomorrow? can't we start today?"): the two game-line slices that beat -110 in both halves
# of the history (edge_hunt.py: road-team leans with a mid-size gap, 296 graded, 54% / 54%; NBA underdog leans, 105,
# 53% / 59%; NCAAMB underdog leans close behind, 1,053). Paper from Dec 6 on, NBA and NCAAMB -- never MANAGED.
LEAN_FROM = "2026-12-06"
LEAN_SPORTS = ("NBA", "NCAAMB")
# Dec 4 (owner, "yes"): three splits of the official record and the 📣 picks, measured FORWARD from today beside their
# full records -- Dec 2-3 suggested Overs (17-8) beat Unders (27-34), NHL (3-9) drags, and 🩹 few-games picks went 1-3.
# Paper only: never MANAGED, so no gate moves them and nothing members see changes. Decided at the Christmas check-up.
SPLIT_FROM = "2026-12-04"
DEF_MARKETS = ("Sacks", "Solo Tackles", "Tackles + Assists")


def _dec(price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 1 + (a / 100 if a > 0 else 100 / -a)


def _p(day: str, hit: bool, price, clv: Optional[str] = None) -> List:
    """One graded pick, compact: [day, 1/0, decimal price, close mark b/l/s/None]."""
    d = _dec(price) or _dec(-110)
    return [str(day)[:10], 1 if hit else 0, round(d, 4), {"beat": "b", "lost": "l", "same": "s"}.get(clv or "")]


# --------------------------------------------------------------------------- collecting
def from_graded(sport: str, graded: Sequence[Dict]) -> Dict[str, List]:
    """{rule key: [picks]} from one sport's graded prop reads: 💰 band, 🔒, and its prop Under rules."""
    import props_engine as PE
    out: Dict[str, List] = {}
    try:
        import candidate_rules as CR
        prop_rules = {k: v for k, v in CR.PROP_RULES.items() if v["sport"] == sport}
    except Exception:                                           # noqa: BLE001
        CR, prop_rules = None, {}
    for r in graded:
        day = str(r.get("slate_date") or "")[:10]
        if r.get("result") in ("hit", "miss") and r.get("price") is not None:
            hit = r["result"] == "hit"
            try:
                import clv as CLV
                mark = CLV.pick_clv(r)
            except Exception:                                   # noqa: BLE001
                mark = None
            try:
                if PE.snapshot_in_band(sport, r):
                    out.setdefault(f"money_props|{sport}", []).append(_p(day, hit, r["price"], mark))
                if PE.is_lock(r.get("chance"), r.get("cushion"), r.get("gap"), r.get("book"), ev=r.get("ev")):
                    out.setdefault(f"lock|{sport}", []).append(_p(day, hit, r["price"], mark))
            except Exception:                                   # noqa: BLE001
                pass
        for rule, cfg in prop_rules.items():
            if day < cfg["from"] or r.get("actual") is None or r.get("line") is None:
                continue
            try:
                if not CR.prop_qualifies(rule, r):
                    continue
                thr = PE.threshold(float(r["line"]))
                if r["actual"] == thr:
                    continue
                out.setdefault(f"{rule}|{sport}", []).append(_p(day, r["actual"] < thr, r.get("under_price")))
            except Exception:                                   # noqa: BLE001
                continue
    return out


def from_games(rows: Sequence[Dict]) -> Dict[str, List]:
    """{"money_games|<sport>": [picks]} -- the Money Score rule on past game lines, paused or not."""
    import money_score as MSC
    out: Dict[str, List] = {}
    for r in rows:
        if not (r.get("money") or MSC.row_in_band(r)) or r.get("money_result") not in ("win", "loss"):
            continue
        out.setdefault(f"money_games|{r.get('sport')}", []).append(
            _p(r.get("_day") or "", r["money_result"] == "win", r.get("money_price")))
    return out


def from_close_gap(start: str, end: str, get=None) -> List:
    import picks_performance as PP
    out = []
    for p in PP.ledger_picks("cand", ("NCAAMB",), start, end, get):
        if p["result"] in ("win", "loss"):
            out.append([p["day"], 1 if p["result"] == "win" else 0, round(p.get("dec") or _dec(-110), 4), None])
    return out


def from_official_splits(start: str, end: str, get=None) -> Dict[str, List]:
    """{"official_*|ALL" / "discord_*|ALL": picks} -- the full official and 📣 records and their Dec 4 splits, graded
    picks from `start` through `end`, at the prices they carried (a 📣 flip has none: its app's pick'em leg price)."""
    import discord_picks as DP
    import official as OF
    out: Dict[str, List] = {k: [] for k in ("official_all|ALL", "official_overs|ALL", "official_no_nhl|ALL",
                                            "discord_all|ALL", "discord_no_few|ALL", "official_best_price|ALL",
                                            "official_edge_cap|ALL", "official_market_agrees|ALL")}

    def pick(r):
        price = r.get("price")
        if price is None and r.get("app"):
            price = OF.leg_price(r["app"])
        return _p(r.get("_day") or "", r["result"] == "win", price if price is not None else -122)
    graded = [r for r in OF.rows_between(start, end, get) if r.get("result") in ("win", "loss")]
    try:                                                        # Dec 5 (owner, "yes"): the same picks, best book price
        import price_shop as PSH
        for r in PSH.priced(graded):
            out["official_best_price|ALL"].append(_p(r.get("_day") or "", r["result"] == "win",
                                                     r["best_price"] if r.get("best_price") is not None else -122))
            if not r.get("moved_against"):                      # Dec 5: the market didn't move against the pick
                out["official_market_agrees|ALL"].append(pick(r))
    except Exception as exc:                                    # noqa: BLE001
        print(f"official_best_price: failed ({type(exc).__name__})")
    try:                                                        # Dec 5: the edge cap, at the record's own prices
        import discord_picks as _DPX
        for r in graded:
            if not _DPX.big_gap(r):
                out["official_edge_cap|ALL"].append(pick(r))
    except Exception as exc:                                    # noqa: BLE001
        print(f"official_best_price: failed ({type(exc).__name__})")
    for r in graded:
        out["official_all|ALL"].append(pick(r))
        if r.get("side") == "Over":
            out["official_overs|ALL"].append(pick(r))
        if r.get("sport") != "NHL":
            out["official_no_nhl|ALL"].append(pick(r))
    for r in DP.rows_between(start, end, get):
        if r.get("result") not in ("win", "loss"):
            continue
        out["discord_all|ALL"].append(pick(r))
        if DP.label_of(r) != "few":
            out["discord_no_few|ALL"].append(pick(r))
    return out


def lean_slices(rec: Dict, league: str) -> Tuple[Optional[str], List[str]]:
    """(result, [slice keys]) for one graded game record's spread lean: "lean_road_mid" when the model sides with the
    road team by a mid-size gap, "lean_dog" when it sides with the underdog."""
    import pick_records as PR
    res = PR.grade_lean(rec).get("Spread")
    mm, hs = PR._num(rec.get("model_margin")), PR._num(rec.get("home_spread"))
    if hs is None and PR._num(rec.get("line")) is not None:
        hs = -PR._num(rec.get("line"))
    if mm is None or hs is None or mm + hs == 0:
        return res, []
    home = mm + hs > 0
    keys = []
    if not home and PR.band(PR.gaps(rec, league).get("Spread")) == 1:
        keys.append("lean_road_mid")
    if hs != 0 and ((hs < 0) != home):                          # the side the model takes is the underdog
        keys.append("lean_dog")
    return res, keys


def _et_day(kickoff) -> str:
    try:
        k = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
        if k.tzinfo is None:
            k = k.replace(tzinfo=timezone.utc)
        return (k.astimezone(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return str(kickoff or "")[:10]


def from_lean_splits(start: str, end: str, load=None) -> Dict[str, List]:
    """{"lean_road_mid|<sport>" / "lean_dog|<sport>": picks} -- graded spread leans from `start` through `end`, -110."""
    if load is None:
        import model_store as MS
        load = lambda lg: MS.load_game_picks(lg, since=start)    # noqa: E731
    out: Dict[str, List] = {f"{k}|{lg}": [] for k in ("lean_road_mid", "lean_dog") for lg in LEAN_SPORTS}
    for lg in LEAN_SPORTS:
        for r in load(lg) or []:
            day = _et_day(r.get("kickoff"))                     # ET slate day: last night's 7 PM games are Dec 5
            if not (start <= day <= end):
                continue
            res, keys = lean_slices(r, lg)
            if res not in ("win", "loss"):
                continue
            for k in keys:
                out[f"{k}|{lg}"].append(_p(day, res == "win", -110))
    return out


def from_longshots(today: str, days: int = WINDOW, get=None) -> Dict[str, List]:
    """Nov 29 (grades plan 6): the daily long-shot ticket, its legs bet as singles, and the defensive rungs on their
    own -- from the saved, graded tickets (longshot_ticket.py), at the prices they carried."""
    import longshot_ticket as LT
    out: Dict[str, List] = {}
    t0 = date.fromisoformat(today)
    for i in range(1, days + 1):
        d = (t0 - timedelta(days=i)).isoformat()
        for sp in LT.SPORTS:
            try:
                t = LT.saved(sp, d, get)
            except Exception:                                   # noqa: BLE001
                t = None
            if not t:
                continue
            for leg in t.get("legs") or []:
                if leg.get("Hit") not in ("✅", "❌"):
                    continue
                p = _p(d, leg["Hit"] == "✅", leg.get("Price"))
                out.setdefault(f"longshot_single|{sp}", []).append(p)
                if leg.get("Market") in DEF_MARKETS:
                    out.setdefault(f"longshot_def|{sp}", []).append(p)
            if t.get("result") in ("win", "loss") and t.get("dec"):
                out.setdefault(f"longshot_ticket|{sp}", []).append(
                    [d, 1 if t["result"] == "win" else 0, round(float(t["dec"]), 4), None])
    return out


def from_pickem(today: str, days: int = WINDOW, get=None) -> Dict[str, List]:
    """Nov 29 (grades plan 6): the Pick'em board's entry-grade lines (books-checked, clearing their own bar), each
    priced at its app's break-even (a line that needs 54.3% pays like 1/0.543 per leg). Graded each morning by
    pickem_slip.grade_day; the app is the rule's "sport"."""
    import pickem as PK
    import pickem_slip as PKS
    out: Dict[str, List] = {}
    t0 = date.fromisoformat(today)
    for app in PK.APPS:
        name = (PK.APPS.get(app) or {}).get("name", app) if isinstance(PK.APPS, dict) else app
        for i in range(1, days + 1):
            d = (t0 - timedelta(days=i)).isoformat()
            g = ((PKS.board(app, d, get) or {}).get("graded") or {})
            for hit, need in g.get("picks") or []:
                if need and 0 < float(need) < 1:
                    out.setdefault(f"pickem_entry|{name}", []).append([d, int(hit), round(1 / float(need), 4), None])
    return out


def from_live(today: str, days: int = WINDOW, load=None) -> Dict[str, List]:
    """Nov 29 (owner: the live feed into the learning loop): every graded live edge (live_signals.py) -- one per call,
    at the price it first showed -- as rules by type and league: live props, spreads, totals and moneylines."""
    import live_signals as LS
    since = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
    rows = (load or LS.load)(since)
    rows = LS.first_per_call(r for r in rows if not (r.get("type") == "Prop" and int(r.get("ver") or 1) < LS.VER)
                             and LS.valid_price(r.get("price")))
    out: Dict[str, List] = {}
    for r in rows:
        if r.get("result") not in ("win", "loss") or str(r.get("day") or "") >= today:
            continue
        kind = {"Prop": "live_prop", "Spread": "live_spread", "Total": "live_total",
                "Moneyline": "live_moneyline"}.get(r.get("type"))
        if not kind:
            continue
        out.setdefault(f"{kind}|{r.get('league')}", []).append(_p(r["day"], r["result"] == "win", r.get("price")))
    return out


# --------------------------------------------------------------------------- metrics
def _roi(ps: Sequence[List]) -> Optional[float]:
    return (sum((p[2] - 1) if p[1] else -1.0 for p in ps) / len(ps)) if ps else None


def metrics(picks: Sequence[List], weekly: bool = False, today: Optional[str] = None, seed: int = 1) -> Dict:
    """The record and its trend: n, hit rate, the rate the prices needed, units, return per $1, its 90% range (whole
    slate days resampled), the two halves, the last 7 and 30 days, and the close."""
    ps = sorted(picks, key=lambda p: p[0])
    n = len(ps)
    if not n:
        return {"n": 0}
    days = sorted({p[0] for p in ps})
    units = sum((p[2] - 1) if p[1] else -1.0 for p in ps)
    half = n // 2
    byd = {d: [p for p in ps if p[0] == d] for d in days}
    rng = random.Random(seed)
    boots = sorted(_roi([p for d in rng.choices(days, k=len(days)) for p in byd[d]]) for _ in range(500))
    lo, hi = boots[25], boots[474]
    today = today or days[-1]
    t = date.fromisoformat(today)
    last = lambda k: [p for p in ps if p[0] > (t - timedelta(days=k)).isoformat()]      # noqa: E731
    moved = [p[3] for p in ps if p[3] in ("b", "l")]
    weeks = len({date.fromisoformat(d).isocalendar()[:2] for d in days})
    return {"n": n, "wins": sum(p[1] for p in ps), "hit": sum(p[1] for p in ps) / n,
            "needed": sum(1 / p[2] for p in ps) / n, "units": units, "roi": units / n, "lo": lo, "hi": hi,
            "h1": _roi(ps[:half]), "h2": _roi(ps[half:]), "days": len(days), "weeks": weeks, "weekly": weekly,
            "roi7": _roi(last(7)), "n7": len(last(7)), "roi30": _roi(last(30)), "n30": len(last(30)),
            "beat": (moved.count("b") / len(moved)) if moved else None, "moved": len(moved),
            "first": days[0], "last": days[-1]}


def _pct(v, spec: str = "+.1%") -> str:
    """Nov 29: a rule with one graded pick has no halves yet (None) -- the gate crashed formatting it."""
    return "—" if v is None else format(v, spec)


def gate(m: Dict, which: Dict) -> Dict:
    """Each check of a gate: {name: (passed, shown)}. The close counts as passed while too few picks have moved."""
    if not m.get("n"):
        return {"Sample": (False, "no graded picks yet")}
    span_ok = m["weeks"] >= which["weeks"] if m.get("weekly") else m["days"] >= which["days"]
    span = f"{m['weeks']} of {which['weeks']} weeks" if m.get("weekly") else f"{m['days']} of {which['days']} days"
    checks = {"Sample": (m["n"] >= which["n"] and span_ok, f"{m['n']} of {which['n']} picks · {span}"),
              "Return": ((m["roi"] or 0) >= which["roi"], f"{_pct(m['roi'])} per $1 (needs {which['roi']:+.0%})")}
    if which is GATE2:
        checks["Not luck"] = ((m["lo"] or 0) > 0 and (m["h1"] or 0) > 0 and (m["h2"] or 0) > 0,
                              f"90% low {_pct(m['lo'])} · halves {_pct(m['h1'])} / {_pct(m['h2'])}")
    else:
        need = m["needed"]
        checks["Not luck"] = ((m["h1"] or 0) >= 0 and (m["h2"] or 0) >= 0,
                              f"halves {_pct(m['h1'])} / {_pct(m['h2'])} (break-even {_pct(need, '.1%')})")
    if m.get("moved", 0) >= 30:
        checks["Market agrees"] = (m["beat"] >= MIN_BEAT, f"close moved toward the pick {m['beat']:.0%} of {m['moved']}")
    else:
        checks["Market agrees"] = (True, f"only {m.get('moved', 0)} closes moved yet")
    return checks


def close_gap_gate(m: Dict) -> Dict:
    if not m.get("n"):
        return {"Sample": (False, "no graded games yet")}
    g = CLOSE_GAP_GATE
    return {"Sample": (m["n"] >= g["n"], f"{m['n']} of {g['n']} games"),
            "Hit rate": (m["hit"] >= g["hit"], f"{m['hit']:.1%} (needs {g['hit']:.0%})")}


def health(m: Dict) -> str:
    """The Rulebook's watch / pause lines on the record (display only -- the shut-off acts on them)."""
    if not m.get("n"):
        return ""
    sd_hi = m.get("hi")
    if m["n"] >= 150 and sd_hi is not None and sd_hi < 0:
        return "⛔ Pause line: losing even at the top of its range"
    if m.get("moved", 0) >= 100 and m.get("beat") is not None and m["beat"] < 0.45:
        return "⛔ Pause line: the close keeps moving against it"
    if m["n"] >= 75 and m["roi"] < -0.05:
        return "⚠️ Watch: below −5% per $1"
    return ""


# --------------------------------------------------------------------------- stage
def stage(rule: str, sport: str, today: str, stages: Optional[Dict] = None) -> str:
    """Where the rule sits today: the stage its own record moved it to (rules:stages, Nov 27), else the switches the
    platform runs on."""
    import props_engine as PE
    saved = (stages or {}).get(f"{rule}|{sport}") if rule in MANAGED else None
    if saved and saved.get("stage"):
        return saved["stage"]
    if rule == "money_props":
        return "Live test" if sport in PE.money_sports(day=today) else "Paper"
    if rule == "lock":
        import shutoff as SO                                    # Nov 29: a whole rule paused by decision
        m = SO.MANUAL.get(f"{sport}|*|lock")
        return "Paused" if m and today >= m["since"] else "Live test"
    if rule == "money_games":
        import money_score as MSC
        p = MSC.PAUSED.get(sport)                               # the seed; rules:stages moves it from here
        return "Paused" if p and today >= p else "Live test"
    return "Paper"


def build(graded_by: Dict[str, Sequence[Dict]], games: Sequence[Dict], today: str, get=None,
          close_gap: Optional[List] = None, stages: Optional[Dict] = None, extra: Optional[Dict[str, List]] = None) -> Dict:
    """Every rule's picks and metrics for the page. `extra`: more {rule|sport: picks} (long shots, pick'em)."""
    picks: Dict[str, List] = {k: list(v) for k, v in (extra or {}).items()}
    for sp, graded in (graded_by or {}).items():
        for k, v in from_graded(sp, graded).items():
            picks.setdefault(k, []).extend(v)
    for k, v in from_games(games or []).items():
        picks.setdefault(k, []).extend(v)
    end = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    try:
        cg = close_gap if close_gap is not None else from_close_gap("2026-11-23", end, get)
    except Exception:                                           # noqa: BLE001
        cg = []
    picks["close_gap|NCAAMB"] = cg
    rules = []
    for key, ps in sorted(picks.items()):
        rule, sp = key.split("|", 1)
        m = metrics(ps, weekly=sp in WEEKLY, today=today)
        st_ = stage(rule, sp, today, stages)
        nxt = ("Close gap's gate" if rule == "close_gap" else
               "Gate 2" if st_ == "Live test" else "Return (Gate 2)" if st_ == "Paused" else "Gate 1")
        checks = close_gap_gate(m) if rule == "close_gap" else gate(m, GATE2 if st_ in ("Live test", "Paused") else GATE1)
        rules.append({"key": key, "rule": rule, "sport": sp, "label": LABELS.get(rule, rule), "stage": st_,
                      "next": nxt, "checks": {k: list(v) for k, v in checks.items()},
                      "ready": all(v[0] for v in checks.values()), "health": health(m), "m": m,
                      "picks": sorted(ps, key=lambda p: p[0])})
    return {"day": today, "window": WINDOW, "rules": rules}


def save(rec: Dict, save_fn=None) -> None:
    from datetime import datetime, timezone
    import model_store as MS
    (save_fn or MS.save_setting)(KEY, dict(rec, at=datetime.now(timezone.utc).isoformat(timespec="seconds")))


def load(get=None) -> Optional[Dict]:
    import model_store as MS
    return (get or MS.get_setting)(KEY, None)


def run(today: Optional[str] = None) -> Dict:
    """Grade the window and save -- the standalone job (rule-scoreboard workflow)."""
    import daily_review as DR
    import model_store as MS
    import money_score as MSC
    import props_engine as PE
    import todays_best as TB
    today = today or PE._et_today()
    since = (date.fromisoformat(today) - timedelta(days=WINDOW)).isoformat()
    graded_by: Dict[str, List[Dict]] = {}
    for sp in SPORTS:
        try:
            g = DR.grade_dates(sp, [d for d in MS.snapshot_dates(sp) if since <= d < today])
            graded_by[sp] = [r for rs in g.values() for r in rs]
        except Exception as exc:                                # noqa: BLE001
            print(f"{sp}: grading failed ({type(exc).__name__})")
    games: List[Dict] = []
    d0, d1 = date.fromisoformat(since), date.fromisoformat(today)
    while d0 < d1:
        try:
            games += [dict(r, _day=d0.isoformat())
                      for r in TB.winner_rows(d0.isoformat(), leagues=list(MSC.MONEY_LEAGUES), past=True)]
        except Exception:                                       # noqa: BLE001
            pass
        d0 += timedelta(days=1)
    stages = load_stages()
    extra: Dict[str, List] = {}
    for f in (from_longshots, from_pickem, from_live):          # Nov 29 (grades plan 6; live, owner)
        try:
            for k, v in f(today).items():
                extra.setdefault(k, []).extend(v)
        except Exception as exc:                                # noqa: BLE001
            print(f"{f.__name__}: failed ({type(exc).__name__})")
    try:
        end = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        if end >= SPLIT_FROM:
            for k, v in from_official_splits(SPLIT_FROM, end).items():
                extra.setdefault(k, []).extend(v)
    except Exception as exc:                                    # noqa: BLE001
        print(f"from_official_splits: failed ({type(exc).__name__})")
    try:                                                        # Dec 6: the road / underdog lean candidates
        end = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        if end >= LEAN_FROM:
            for k, v in from_lean_splits(LEAN_FROM, end).items():
                extra.setdefault(k, []).extend(v)
    except Exception as exc:                                    # noqa: BLE001
        print(f"from_lean_splits: failed ({type(exc).__name__})")
    rec = build(graded_by, games, today, stages=stages, extra=extra)
    new, moves = advance(rec, stages, today)                     # Nov 27: the Rulebook's gates move rules by themselves
    if moves:
        save_stages(new)
        rec = build(graded_by, games, today, stages=new, extra=extra)
        for m in moves:
            print(f"stage: {m['key']} {m['from']} -> {m['to']} ({m['why']})")
    rec["moves"] = moves
    save(rec)
    print(f"rule scoreboard: {len(rec['rules'])} rules scored through {today}; "
          f"{sum(r['ready'] for r in rec['rules'])} clear their next gate")
    return rec


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    run(argv[0] if argv else None)
    return 0




# --------------------------------------------------------------------------- when could each rule clear? (Nov 26)
# Owner, Nov 26: "the fear would be that a season will be over before proven rules produce picks." For each rule: at
# its current return and pace, how many graded picks the next gate needs and roughly when it gets there. Gate 2's
# "90% low end above zero" needs n >= (1.645 x sd / edge)^2 picks -- a small edge takes thousands, a big one a few
# hundred. A forecast, not a promise: the return will move as the sample grows.
Z90 = 1.645
SEASON_END = {"NBA": "04-12", "NHL": "04-16", "NFL": "01-10", "NCAAF": "01-19", "NCAAMB": "04-06"}


def season_end(sport: str, today: str) -> Optional[date]:
    md = SEASON_END.get(sport)
    if not md:
        return None
    t = date.fromisoformat(today)
    y = t.year + (1 if int(md[:2]) < t.month or (int(md[:2]) == t.month and int(md[3:]) < t.day) else 0)
    return date.fromisoformat(f"{y}-{md}")


def sd_per_pick(picks: Sequence[List], roi: float) -> float:
    """The standard deviation of one $1 bet's result at these prices, if the true return were `roi`."""
    vs = []
    for p in picks:
        d = float(p[2])
        q = min(0.99, max(0.01, (1 + roi) / d))
        vs.append(q * (d - 1) ** 2 + (1 - q) - roi ** 2)
    return (sum(vs) / len(vs)) ** 0.5 if vs else 1.0


def picks_needed(picks: Sequence[List], roi: float, floor: int) -> int:
    if roi <= 0:
        return 10 ** 9
    return max(floor, int(math.ceil((Z90 * sd_per_pick(picks, roi) / roi) ** 2)))


def forecast(r: Dict, today: str) -> Dict:
    """{"text", "date", "state"} -- state: on_track / not_this_season / below_bar / losing / proven / no_data."""
    m, picks, sport = r.get("m") or {}, r.get("picks") or [], r.get("sport")
    n = m.get("n") or 0
    if not n:
        return {"state": "no_data", "text": "No graded picks yet", "date": None}
    first = date.fromisoformat(m["first"])
    span = max(1, (date.fromisoformat(today) - first).days)
    pace = n / span                                             # picks a calendar day
    end = season_end(sport, today)
    if r.get("ready"):
        return {"state": "proven", "text": "Clears its next gate now", "date": today}
    if r.get("rule") == "close_gap":
        g = CLOSE_GAP_GATE
        if m["hit"] < g["hit"]:
            return {"state": "below_bar", "text": f"Hitting {m['hit']:.0%}; the gate needs {g['hit']:.0%}", "date": None}
        need = max(0, g["n"] - n)
    else:
        roi = m.get("roi") or 0.0
        if roi <= 0:
            return {"state": "losing", "text": f"Losing ({roi:+.1%} per $1) — can't clear at this edge", "date": None}
        gate_ = GATE2 if r.get("stage") in ("Live test", "Paused") else GATE1
        if roi < gate_["roi"]:
            return {"state": "below_bar", "text": f"Edge {roi:+.1%} is below the {gate_['roi']:+.0%} the gate needs",
                    "date": None}
        total = picks_needed(picks, roi, gate_["n"]) if gate_ is GATE2 else gate_["n"]
        need = max(0, total - n)
    days = int(math.ceil(need / pace)) if pace > 0 else 10 ** 6
    eta = date.fromisoformat(today) + timedelta(days=days)
    if end and eta > end:
        return {"state": "not_this_season", "date": None,
                "text": f"Not this season at this pace — needs ~{need:,} more picks (~{pace:.1f} a day)"}
    return {"state": "on_track", "date": eta.isoformat(),
            "text": f"On track for ~{eta:%b} {eta.day} if the edge holds ({need:,} more picks at ~{pace:.1f} a day)"}


# --------------------------------------------------------------------------- the Test list's Stage column (Nov 27)
# Owner, Nov 27 (build list): each Test-list row says which rule put it there, where that rule stands and roughly when
# it reaches its next gate -- and a paper rule whose record crosses a pause line retires itself (leaves the list's
# default view) instead of waiting for someone to notice. Live rules already switch off by market (shutoff.py).
STAGE_ICON = {"Paper": "📝", "Live test": "🧪", "Paused": "⏸", "Proven": "✅", "Retired": "⛔"}


def retired(r: Dict) -> bool:
    """A paper rule that has crossed a pause line (health): it retires itself."""
    return r.get("stage") == "Paper" and str(r.get("health") or "").startswith("⛔")


def row_rule_key(row: Dict) -> Optional[str]:
    """The scoreboard key ("rule|sport") of the rule behind a Test-list row, or None for tested tags / held-back ones."""
    import focus_list as FL
    kind, sp, what = row.get("kind"), row.get("sport") or "", str(row.get("what") or "")
    game = row.get("open_as") == "game"
    if kind == FL.GAP:
        return "close_gap|NCAAMB"
    if kind in (FL.MONEY, FL.PAUSED):
        if game:
            return f"money_games|{sp}"
        return f"{'lock' if what.startswith('🔒') else 'money_props'}|{sp}"
    if kind == FL.TRACK and what.startswith("NFL / college football Under"):
        return {"NFL": "nfl_under_vs_fav|NFL", "NCAAF": "ncaaf_under|NCAAF"}.get(sp)
    return None


def stage_text(r: Optional[Dict], today: str) -> str:
    """'📝 Paper · 34 of 100 to Gate 1 · ~Dec 4' -- short enough for a table cell."""
    if not r:
        return "—"
    if retired(r) or r.get("stage") == "Retired":
        return "⛔ Retired by its record"
    st_ = r.get("stage") or "Paper"
    m = r.get("m") or {}
    n = m.get("n") or 0
    gate_n = (CLOSE_GAP_GATE["n"] if r.get("rule") == "close_gap" else
              GATE2["n"] if st_ in ("Live test", "Paused") else GATE1["n"])
    bits = [f"{STAGE_ICON.get(st_, '')} {st_}".strip(), f"{n} of {gate_n} to {r.get('next') or 'Gate 1'}"]
    try:
        f = forecast(r, today)
    except Exception:                                           # noqa: BLE001
        f = {}
    if f.get("state") == "on_track" and f.get("date"):
        d = date.fromisoformat(f["date"])
        bits.append(f"~{d:%b} {d.day}")
    elif f.get("state") == "proven":
        bits.append("clears it now")
    elif f.get("state") in ("losing", "below_bar"):
        bits.append("behind the bar")
    elif f.get("state") == "not_this_season":
        bits.append("not this season")
    return " · ".join(bits)


def by_key(rec: Optional[Dict]) -> Dict[str, Dict]:
    return {r["key"]: r for r in ((rec or {}).get("rules") or []) if r.get("key")}



# --------------------------------------------------------------------------- the gates act on their own (Nov 27)
# Owner, Nov 27: "all the feedback loops in the model should not have to await my approval. all of it should be
# autonomous." The Rulebook's lifecycle now moves each rule by its own record, every morning after the scoreboard is
# scored -- no one promotes, pauses or brings back a rule by hand:
#   Paper     -> Live test  when it clears Gate 1          Paper  -> Retired  when it crosses a pause line
#   Live test -> Proven     when it clears Gate 2          Live test / Proven -> Paused  on a pause line
#   Paused    -> Live test  when it clears its return gate Retired -> Paper   when its record is back off the pause line
# 💰 Money props and 🔒 Most probable keep their own automatic switches (the weekly money review and the shut-off), so
# they are scored here but not moved. Saved under STAGES_KEY with the date and the reason; every move is printed.
STAGES_KEY = "rules:stages"
MANAGED = ("money_games", "close_gap", "nfl_under_vs_fav", "ncaaf_under", "ncaaf_under_same",
           "longshot_single", "longshot_ticket", "longshot_def", "pickem_entry",
           "live_prop", "live_spread", "live_total", "live_moneyline")
LIVE = ("Live test", "Proven")


def load_stages(get=None) -> Dict:
    import model_store as MS
    try:
        return dict((get or MS.get_setting)(STAGES_KEY, None) or {})
    except Exception:                                           # noqa: BLE001
        return {}


def save_stages(stages: Dict, save_fn=None) -> None:
    import model_store as MS
    (save_fn or MS.save_setting)(STAGES_KEY, stages)


def next_stage(r: Dict) -> Optional[Tuple[str, str]]:
    """(new stage, why) for one scored rule, or None when it stays."""
    st_, ready = r.get("stage"), bool(r.get("ready"))
    pause = str(r.get("health") or "").startswith("⛔")
    if st_ == "Paper":
        if pause:
            return "Retired", r["health"]
        if ready:
            return "Live test", "cleared Gate 1"
    elif st_ == "Retired":
        if not pause:
            return "Paper", "its record moved back off the pause line"
    elif st_ in LIVE:
        if pause:
            return "Paused", r["health"]
        if st_ == "Live test" and ready:
            return "Proven", "cleared Gate 2"
    elif st_ == "Paused" and ready and not pause:
        return "Live test", "cleared its return gate"
    return None


def advance(rec: Dict, stages: Dict, today: str) -> Tuple[Dict, List[Dict]]:
    new, moves = dict(stages or {}), []
    for r in (rec or {}).get("rules") or []:
        if r.get("rule") not in MANAGED:
            continue
        nx = next_stage(r)
        if not nx:
            continue
        to, why = nx
        hist = list((new.get(r["key"]) or {}).get("history") or [])
        hist.append({"day": today, "from": r["stage"], "to": to, "why": why})
        new[r["key"]] = {"stage": to, "since": today, "why": why, "history": hist[-20:]}
        moves.append({"key": r["key"], "from": r["stage"], "to": to, "why": why, "day": today})
    return new, moves


def stage_of(key: str, stages: Optional[Dict] = None) -> Optional[str]:
    """The stage a rule's record moved it to (None = never moved: its default)."""
    st_ = (stages if stages is not None else load_stages()).get(key) or {}
    return st_.get("stage")


if __name__ == "__main__":                              # Nov 28: last, after every function it uses
    sys.exit(main())
