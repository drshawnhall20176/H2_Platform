"""
pick_records.py — every kind of pick the platform shows, with its live record (Nov 8).

The owner's point: a number on the screen invites a bet whether or not it's labelled "tracking", so every pick type has
to carry its own record, and a type that's been losing shouldn't be presented as a pick until it earns its way back.
Records refresh as games are graded (the morning review), so this is the visible half of the daily feedback loop:

  tag_records(sport)        the Use tags (🔒 / 🎟️ / 🎯) over the last 30 days, from that sport's latest morning review
  lean_records(league)      the model's game leans by market -- spread, total, moneyline -- graded from the Game Lab
                            records (final scores vs the line the record carries), last 30 days
  verdict(w, n)             "losing" once there's enough of a record and it's under 50% (props: before the price even
                            counts) / under 47.6% for -110 game lines; "fade" when the other side has won 60%+
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, Optional, Tuple

MIN_N = 20
DAYS = 30


WIN_BAR = 0.524        # Nov 30 (pro-desk test): "winning" means beating a -110 price, not hitting half
WIN_BAR_PROPS = 0.545  # Dec 6 (owner, members lost on "✅ Winning record" props): props are bet near -120 (54.5%)


def verdict(w: int, n: int, line_market: bool = False) -> str:
    """new / fade / losing / even (Nov 30: hits at least half but short of what -110 needs -- not "winning") / ok."""
    if n < MIN_N:
        return "new"
    r = w / n
    if r <= 0.40:
        return "fade"
    if r < (0.476 if line_market else 0.50):
        return "losing"
    if r < (WIN_BAR if line_market else WIN_BAR_PROPS):
        return "even"
    return "ok"


def margin(w: int, n: int, z: float = 1.645) -> float:
    """Nov 14: the 90% range around a hit rate (Wilson), so a 24-17 record reads as 59% +/- 13, not a sure 59%."""
    if not n:
        return 1.0
    p = w / n
    den = 1 + z * z / n
    return z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den


def label(w: int, n: int, line_market: bool = False) -> str:
    if not n:
        return "no record yet"
    v = verdict(w, n, line_market)
    tail = {"fade": f" · the other side won {n - w}–{w}", "losing": " · losing", "new": " · small sample",
            "even": " · about break-even"}.get(v, "")
    return f"{w}–{n - w} ({w / n:.0%} ±{margin(w, n):.0%}){tail}"


# Nov 18 (owner: "make sure the data coming in is being considered to the fullest extent"): a record is a sample, not
# a fact -- 11-3 (79%) is anywhere from about 60% to 90% at that size. likely_range is the 80% Wilson interval: the
# range the true hit rate probably sits in. Records are shown with it, and the Coach only calls a pick type winning
# or losing when the whole range says so.
LIKELY_Z = 1.2816        # 80%


def likely_range(hits: int, n: int, z: float = LIKELY_Z) -> Optional[Tuple[float, float]]:
    if not n:
        return None
    p = hits / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def range_text(hits: int, n: int) -> str:
    r = likely_range(hits, n)
    return "—" if r is None else f"{r[0]:.0%}–{r[1]:.0%}"


TAG_TTL = 900
_TAG_MEMO: Dict[str, Tuple[float, Dict[str, Tuple[int, int]]]] = {}


def tag_records(sport: str) -> Dict[str, Tuple[int, int]]:
    """{use tag: (hits, graded)} over the last 30 days, from the sport's latest morning review.
    Nov 30 (live check, Track record 6.5 s): the review changes once a morning, so each sport's answer is kept 15 min
    (it was two database reads per sport on every page that shows records)."""
    import time as _t
    hit = _TAG_MEMO.get(sport)
    if hit and _t.time() - hit[0] < TAG_TTL:
        return dict(hit[1])
    out = _tag_records(sport)
    if out:                                                     # an empty answer (no review yet, a read error) isn't kept
        _TAG_MEMO[sport] = (_t.time(), out)
    return dict(out)


def _tag_records(sport: str) -> Dict[str, Tuple[int, int]]:
    try:
        import model_store as MS
        for m in MS.daily_review_mornings(sport)[:3]:
            rep = MS.load_daily_review(sport, m) or {}
            use = (rep.get("trend") or {}).get("use")
            if use:
                import props_engine as PE
                out: Dict[str, Tuple[int, int]] = {}
                for u in use:                                   # Nov 17: "⛔ Pass" reviews count as "⚪ No edge"
                    k = PE.norm_use(u["Use"])
                    h0, n0 = out.get(k, (0, 0))
                    out[k] = (h0 + int(u["Hits"]), n0 + int(u["Graded"]))
                return out
    except Exception:                                           # noqa: BLE001
        pass
    return {}


def _num(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def grade_lean(rec: Dict) -> Dict[str, Optional[str]]:
    """{"Spread", "Total", "Moneyline": "win" / "loss" / "push" / None} for the model's lean on one graded game record."""
    fh, fa = _num(rec.get("final_home")), _num(rec.get("final_away"))
    out = {"Spread": None, "Total": None, "Moneyline": None}
    if fh is None or fa is None:
        return out
    mm = _num(rec.get("model_margin"))                          # model's home margin
    hs = _num(rec.get("home_spread"))                          # the home team's spread (-7.5 = home favored)
    if hs is None and _num(rec.get("line")) is not None:        # Game Lab records keep the home's expected margin
        hs = -_num(rec.get("line"))
    if mm is not None and hs is not None and mm + hs != 0:
        home = mm + hs > 0                                      # the model's home side covers its own line
        v = (fh - fa) + hs
        out["Spread"] = "push" if v == 0 else ("win" if (v > 0) == home else "loss")
    if str(rec.get("result") or "").lower() in ("win", "loss", "push") and rec.get("pick"):
        out["Spread"] = str(rec["result"]).lower()              # the record's own grading of its posted pick wins
    mt = _num(rec.get("model_total"))
    lt = _num(rec.get("line_total") if rec.get("line_total") is not None else rec.get("close_total"))
    if mt is not None and lt is not None and mt != lt:
        v = (fh + fa) - lt
        out["Total"] = "push" if v == 0 else ("win" if (v > 0) == (mt > lt) else "loss")
    mp = _num(rec.get("model_p"))
    home_ml = (mp > 0.5) if mp is not None else ((mm > 0) if mm is not None else None)
    if home_ml is not None and fh != fa:
        out["Moneyline"] = "win" if (fh > fa) == home_ml else "loss"
    return out


GAP_BANDS = ((0.0, 0.25), (0.25, 0.5), (0.5, 99.0))    # disagreement with the line, in standard deviations


def _sd(league: str):
    import todays_best as TB
    fam = league if league in TB.MARGIN_SD else "INTL"
    return TB.MARGIN_SD[fam], TB.TOTAL_SD[fam]


def gaps(rec: Dict, league: str) -> Dict[str, Optional[float]]:
    """Nov 14: how far the model is from the line, in standard deviations of how games finish -- {"Spread", "Total"}.
    The lean record was one number per league and market, so every NCAAF spread lean showed the same record; split by
    how big the disagreement is, it says whether THIS size of lean has been winning."""
    msd, tsd = _sd(league)
    mm, hs = _num(rec.get("model_margin")), _num(rec.get("home_spread"))
    if hs is None and _num(rec.get("line")) is not None:
        hs = -_num(rec.get("line"))
    mt = _num(rec.get("model_total"))
    lt = _num(rec.get("line_total") if rec.get("line_total") is not None else rec.get("close_total"))
    return {"Spread": None if mm is None or hs is None else abs(mm + hs) / msd,
            "Total": None if mt is None or lt is None else abs(mt - lt) / tsd}


def band(z: Optional[float]) -> Optional[int]:
    if z is None:
        return None
    return next(i for i, (lo, hi) in enumerate(GAP_BANDS) if lo <= z < hi)


def band_label(i: int, market: str, league: str) -> str:
    msd, tsd = _sd(league)
    sd = msd if market == "Spread" else tsd
    lo, hi = GAP_BANDS[i]
    f = (lambda x: f"{x:.1f}".rstrip("0").rstrip(".")) if sd < 5 else (lambda x: f"{x:.0f}")   # hockey: goals
    return f"{f(lo * sd)}+ {'goal' if sd < 5 else 'pt'} gap" if hi > 50 else \
        f"{f(lo * sd)}–{f(hi * sd)} {'goal' if sd < 5 else 'pt'} gap"


LEAN_TTL = 600
_LEAN_MEMO: Dict = {}


def lean_records(league: str, days: int = DAYS, recs=None) -> Dict:
    """{"Spread" / "Total" / "Moneyline": (wins, decided)} for the model's leans over the last `days` days, plus
    {("Spread" / "Total", gap band): (wins, decided)} split by the size of the disagreement."""
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    if recs is None:
        # Nov 30 (live profile: Today spent ~0.5 s of its 1.2 s here on every visit): only the window's games are read,
        # and each league's answer is kept LEAN_TTL seconds (records move only as games are graded)
        import time as _t
        key = (league, days, cutoff)
        hit = _LEAN_MEMO.get(key)
        if hit and _t.time() - hit[0] < LEAN_TTL:
            return dict(hit[1])
        try:
            import model_store as MS
            try:
                recs = MS.load_game_picks(league, since=cutoff)
            except TypeError:                                   # a stand-in without the window
                recs = MS.load_game_picks(league)
        except Exception:                                       # noqa: BLE001
            recs = None
        if recs is None:
            return lean_records(league, days, recs=[])
        res = lean_records(league, days, recs=recs)
        if recs:
            if len(_LEAN_MEMO) > 40:
                _LEAN_MEMO.clear()
            _LEAN_MEMO[key] = (_t.time(), res)
        return dict(res)
    out = {"Spread": [0, 0], "Total": [0, 0], "Moneyline": [0, 0]}
    for r in recs or []:
        if str(r.get("kickoff") or "")[:10] < cutoff:
            continue
        try:
            g = gaps(r, league)
        except Exception:                                       # noqa: BLE001
            g = {}
        for mk, res in grade_lean(r).items():
            if res in ("win", "loss"):
                out[mk][0] += res == "win"
                out[mk][1] += 1
                b = band(g.get(mk))
                if b is not None:
                    cell = out.setdefault((mk, b), [0, 0])
                    cell[0] += res == "win"
                    cell[1] += 1
    return {k: (w, n) for k, (w, n) in out.items()}


HIDE = ("losing", "fade")


def _strip(use: str) -> str:
    return str(use or "").replace("🔒", "").strip()


GAP_WORDS = ("Close to the book", "Moderate gap", "Big gap")


def spread_why(league: str, p: Dict, recs: Optional[Dict] = None, cover: Optional[float] = None) -> str:
    """Nov 16: the Game Labs' "Why" for a spread the model passes on. It used to be the league's one backtest number
    on every row ("this gap covered 51%"), so 22 games read identically. Now each row says how far the model is from
    the book in THIS game, how leans of that size have actually done over the last 30 days, and the long backtest:
        "Big gap (19.1 pts) · 6+ pt gaps, last 30 days: 14–9 (61% ±16%) · long backtest 51%"
    `recs` is lean_records(league); `cover` the backtest cover rate, when the league has one."""
    edge = _num(p.get("edge"))
    try:
        b = band((gaps(p, league) or {}).get("Spread"))
    except Exception:                                           # noqa: BLE001
        b = None
    if b is None:
        return "no tested edge in this league" if cover is None else f"long backtest: the model's side covered {cover:.0%}"
    size = GAP_WORDS[b] + ("" if edge is None else f" ({abs(edge):.1f} pts)")
    w, n = (recs or {}).get(("Spread", b), (0, 0))
    name = band_label(b, "Spread", league) + "s"
    live = f"{name}, last 30 days: {label(w, n, True)}" if n else f"{name}: none graded in the last 30 days"
    return " · ".join([size, live] + ([f"long backtest {cover:.0%}"] if cover is not None else []))


def band_table(league: str, recs: Optional[Dict], market: str = "Spread") -> list:
    """[{Gap size, Record, Hit rate, Graded}] for the model's leans in `market` by size of gap, last 30 days."""
    out = []
    for i, word in enumerate(GAP_WORDS):
        w, n = (recs or {}).get((market, i), (0, 0))
        out.append({"Gap size": f"{word}: {band_label(i, market, league)}", "Record": f"{w}–{n - w}" if n else "—",
                    "Hit rate": round(w / n, 3) if n else None, "Graded": n,
                    "Read": {"new": "Too few to judge", "ok": "Holding up", "losing": "Losing", "even": "About break-even",
                             "fade": "Losing badly"}[verdict(w, n, True)] if n else "No games yet"})
    return out


def annotate_props(rows, records_for=tag_records) -> None:
    """Adds "record" (label) and "verdict" to each Today's best pick row from its sport's Use-tag record."""
    cache: Dict[str, Dict] = {}
    for r in rows or []:
        sp = r.get("sport")
        if sp not in cache:
            cache[sp] = records_for(sp) or {}
        w, n = cache[sp].get(_strip(r.get("use")), (0, 0))
        line_mk = r.get("kind") not in (None, "Prop")
        r["record"] = label(w, n, line_mk) if n else ""
        r["verdict"] = verdict(w, n, line_mk) if n else "new"


def annotate_leans(rows, records_for=lean_records) -> None:
    """Adds "lean_record" / "lean_verdict" to each game-line row from its league's record in that row's market."""
    cache: Dict[str, Dict] = {}
    for r in rows or []:
        lg = (r.get("_rec") or {}).get("sport") or r.get("sport")
        mk = r.get("bet_market")
        if not mk:
            r["lean_record"], r["lean_verdict"] = "", "new"
            continue
        if lg not in cache:
            cache[lg] = records_for(lg) or {}
        w, n = cache[lg].get(mk, (0, 0))
        name = mk
        b = band((r.get("_gaps") or {}).get(mk))
        if b is not None:                       # Nov 14: this size of disagreement's own record, when it has one
            bw, bn = cache[lg].get((mk, b), (0, 0))
            if bn:
                w, n = bw, bn
                try:
                    name = f"{mk}, {band_label(b, mk, lg)}"
                except Exception:                               # noqa: BLE001
                    pass
        r["lean_record"] = f"{name}: " + label(w, n, mk != "Moneyline") if n else ""
        r["lean_verdict"] = verdict(w, n, mk != "Moneyline") if n else "new"
        r["lean_wn"] = (w, n)


BREAK_EVEN = 0.524              # -110


def grade(r: Dict) -> str:
    """Nov 14: a plain grade for every game-line row, from the evidence there is -- instead of "untested" on all of
    them. A = a tested pick (a backtest supports the rule). Otherwise the lean is graded on how leans of its kind and
    size have done (its backtest cover rate where one exists, else the last 30 days):
      B  won 55%+ (20+ games)            -> a lean worth a small stake
      C  near break-even, or too few games -> pass
      D  losing (under 52.4%)            -> pass
      F  40% or worse                    -> pass; the other side has been winning"""
    if r.get("best_tested"):
        return f"A · tested pick ({r.get('use') or 'backtest'})"
    if not r.get("best"):
        return "—"
    bt = r.get("backtest")
    w, n = r.get("lean_wn") or (0, 0)
    rate, basis = (float(bt), "backtest") if bt is not None else ((w / n, f"{w}–{n - w}") if n >= MIN_N else (None, ""))
    if rate is None:
        return "C · pass — no track record yet"
    need, bar = BREAK_EVEN, 0.55
    if fixed_spread(r):
        # Nov 30 (pro-desk test: NHL +1.5 leans graded B on a 69% record -- a +1.5 puck line costs about -200, so it
        # needs ~67% just to break even): a puck line / run line is judged against its own price
        need = fixed_spread_need(r)
        if need is None:
            return f"C · pass — no price to judge this puck line against ({basis} {rate:.0%})"
        bar = need + 0.03
        if rate >= bar:
            return f"B · small stake — {basis} {rate:.0%}, its price needs {need:.0%}"
        if rate >= need:
            return f"C · pass — break-even ({basis} {rate:.0%}, its price needs {need:.0%})"
        return f"D · pass — losing at its price ({basis} {rate:.0%}, needs {need:.0%})"
    if rate >= bar:
        return f"B · small stake — {basis} {rate:.0%}"
    if rate >= need:
        return f"C · pass — break-even ({basis} {rate:.0%})"
    if rate > 0.40:
        return f"D · pass — losing ({basis} {rate:.0%})"
    return f"F · pass — the other side won ({basis} {rate:.0%})"


FIXED_SPREAD = ("NHL", "MLB")              # puck lines / run lines: always 1.5, priced far from -110


def fixed_spread(r: Dict) -> bool:
    lg = (r.get("_full") or {}).get("sport") or r.get("sport")
    return r.get("bet_market") == "Spread" and lg in FIXED_SPREAD


def fixed_spread_need(r: Dict) -> Optional[float]:
    """The break-even of the row's own spread price (the side it picks), or None without one."""
    side = r.get("bet_side")
    if side not in ("home", "away"):
        return None
    try:
        import intl_picks as IP
        import props_engine as PE
        price = IP.spread_price_for(r.get("_full") or {}, side)
        d = PE.decimal(price) if price is not None else None
        return 1 / d if d else None
    except Exception:                                           # noqa: BLE001
        return None


def lean_use(r: Dict) -> str:
    """Nov 14: the site's Use symbols for a game-line row, from its grade -- A: the tested rule's own tag; B: 🎯 Single
    only (a 55% lean is a single, never a parlay leg); C / D / F and tracking-only rows: ⚪ No edge."""
    import props_engine as PE
    if r.get("status"):                                         # soccer and other tracking-only rows
        return PE.USE_PASS
    if r.get("best_tested"):
        return r.get("use") or PE.USE_SINGLE
    return PE.USE_SINGLE if grade(r).startswith("B") else PE.USE_PASS


BANDS = ("Model 60%+", "Model 55–60%", "Model 50–55%", "Against the model (<50%)", "No model read")


def band_of(mp) -> str:
    mp = _num(mp)
    if mp is None:
        return BANDS[4]
    return BANDS[0] if mp >= 0.60 else BANDS[1] if mp >= 0.55 else BANDS[2] if mp >= 0.50 else BANDS[3]


def your_picks(bets) -> list:
    """Your real, graded bets by how strongly the model agreed: [{"Bets", "Band", "Record", "Win %", "Staked", "P/L"}].
    Singles and parlay legs are graded on their own; parlays get one row (the band is the weakest leg's)."""
    cell: Dict[Tuple[str, str], list] = {}
    for b in bets or []:
        if not b.get("is_real_bet") or b.get("result") not in ("win", "loss"):
            continue
        kind = "Parlay" if b.get("market") == "Parlay" else ("Parlay leg" if b.get("ticket") else "Single")
        c = cell.setdefault((kind, "All" if kind == "Parlay" else band_of(b.get("model_prob"))), [0, 0, 0.0, 0.0])
        c[0] += b["result"] == "win"
        c[1] += 1
        if kind == "Parlay leg":
            continue                                            # a leg's money is the parlay's
        stake = _num(b.get("stake")) or 0.0
        o = _num(b.get("entry_odds"))
        dec = 1.909 if o is None or o == 0 else 1 + (o / 100 if o > 0 else 100 / -o)
        c[2] += stake
        c[3] += stake * (dec - 1) if b["result"] == "win" else -stake
    order = {k: i for i, k in enumerate(BANDS + ("All",))}
    kinds = {"Single": 0, "Parlay leg": 1, "Parlay": 2}
    out = []
    for (kind, band), (w, n, st, pl) in sorted(cell.items(), key=lambda kv: (kinds[kv[0][0]], order[kv[0][1]])):
        out.append({"Bets": kind, "Band": band, "Record": f"{w}–{n - w}", "Win %": w / n,
                    "Staked": None if kind == "Parlay leg" else round(st, 2),
                    "P/L": None if kind == "Parlay leg" else round(pl, 2)})
    return out


# Nov 9: the board shows combos by display name; the review grades them by the props model's key
COMBO_KEY = {"Pts+Reb+Ast": "PRA", "Pts+Reb": "PR", "Pts+Ast": "PA", "Reb+Ast": "RA"}


def market_counts(sport: str) -> Dict[str, int]:
    """{market (both its key and display name): graded picks over the last 30 days}, from the latest morning review."""
    try:
        import model_store as MS
        for m in MS.daily_review_mornings(sport)[:3]:
            rep = MS.load_daily_review(sport, m) or {}
            beat = (rep.get("trend") or {}).get("beat")
            if beat:
                out = {str(b["market"]): int(b.get("n") or 0) for b in beat}
                for disp, key in COMBO_KEY.items():
                    out.setdefault(disp, out.get(key, 0))
                return out
    except Exception:                                           # noqa: BLE001
        pass
    return {}


# --------------------------------------------------------------------------- saved by the hourly job (Nov 27)
# Owner, Nov 27 (first loads after a quiet spell still slow): the 30-day game-line records were Today's slowest step
# (~4 s: every league's saved games graded on the page). The hourly warm-slates job now works them out and saves them;
# the page reads the saved copy when it's fresh and only computes when it isn't.
LEAN_KEY = "records:lean:{}"
LEAN_MAX_AGE_H = 3


def _lean_ser(d: Dict) -> Dict:
    return {(f"{k[0]}|{k[1]}" if isinstance(k, tuple) else k): list(v) for k, v in (d or {}).items()}


def _lean_de(d: Dict) -> Dict:
    out = {}
    for k, v in (d or {}).items():
        if "|" in k:
            mk, b = k.split("|", 1)
            out[(mk, int(b))] = tuple(v)
        else:
            out[k] = tuple(v)
    return out


def save_lean_records(leagues, save=None, now=None) -> int:
    from datetime import datetime, timezone
    import model_store as MS
    save = save or MS.save_setting
    n = 0
    for lg in leagues:
        try:
            save(LEAN_KEY.format(lg), {"at": (now or datetime.now(timezone.utc)).isoformat(),
                                       "data": _lean_ser(lean_records(lg))})
            n += 1
        except Exception:                                       # noqa: BLE001
            continue
    return n


def lean_records_fast(league: str, get=None, now=None) -> Dict:
    """The saved copy when it's under LEAN_MAX_AGE_H hours old, else lean_records worked out now."""
    from datetime import datetime, timezone
    try:
        import model_store as MS
        rec = (get or MS.get_setting)(LEAN_KEY.format(league), None)
        if rec and rec.get("at"):
            age = (now or datetime.now(timezone.utc)) - datetime.fromisoformat(rec["at"])
            if age.total_seconds() < LEAN_MAX_AGE_H * 3600:
                return _lean_de(rec.get("data") or {})
    except Exception:                                           # noqa: BLE001
        pass
    return lean_records(league)
