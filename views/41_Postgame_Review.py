"""
Postgame Review — grade what the model said at kickoff against the box score, see why each miss missed, and see
the adjustments the results point to (Oct 30). Owner only.

The snapshots are written automatically (model_store): every props row Best Bets / Edge Board / Position Matchups
priced with a line before the game started. This page reads them, pulls ESPN's box scores and grades each one
(postgame.py). Suggestions look across every graded day in the window. Nov 11: nothing waits for approval any more -- the
morning job applies tunings and calibration factors, and the weekly job model weights, when they hold up on days
they never saw; this page shows what each decided, and anything active can be retired (undone) here.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import date, timedelta

import pandas as pd
import streamlit as st

import calibration as CAL
import components as C
import model_store as MS
import model_tuning as MT
import postgame as PG
import props_engine as PE
import sports

C.base_css()
C.page_header("🧾", "Postgame Review",
              "What the model said at kickoff vs the box score: hits, misses, whether the Use tag was right, why each "
              "miss missed, and the adjustments the results point to.")

SPORT_KEY = st.session_state.get("sport", "NFL")


def _ufc_page():
    """UFC: no model yet, so each card is graded against the market's saved prices (ufc_review.py)."""
    mornings = MS.daily_review_mornings("UFC")
    if not mornings:
        st.info("No UFC report yet. The morning after a card, the 3:30 AM review grades every bout against the prices "
                "saved before it started (favorites, upsets, finishes, rounds over/under) and settles open UFC bets in "
                "the Bet Log. Prices are saved automatically through fight day and whenever the Fight Card page "
                "loads a bout.")
        return
    mpick = st.selectbox("Morning", mornings, key="pgr_ufc_morning")
    rep = MS.load_daily_review("UFC", mpick) or {}
    st.caption(f"Written {str(rep.get('created', ''))[:16].replace('T', ' ')} UTC.")
    card = rep.get("card") or {}
    if card:
        s = card["summary"]
        st.markdown(f"##### {card.get('event') or 'UFC'} · {card['date']}")
        if card.get("priced_note"):
            st.caption(card["priced_note"])
        m1, m2, m3, m4 = st.columns(4)
        f = s["favorites"]
        m1.metric("Favorites", f"{f['won']}-{f['lost']}" if s["priced"] else "—",
                  f"priced for {f['expected']:.1f} wins" if s["priced"] else None, delta_color="off")
        bf = s["big_favorites"]
        m2.metric("Big favorites (70%+)", f"{bf['won']} of {bf['graded']}" if bf["graded"] else "—")
        m3.metric("Finishes / decisions", f"{s['finishes']} / {s['decisions']}")
        t = s["totals"]
        m4.metric("Rounds totals (O-U)", f"{t['over']}-{t['under']}" if t["over"] + t["under"] else "—")
        rows = [{"Bout": " vs. ".join(b["fighters"]), "Winner": b.get("winner") or "—",
                 "How": f"{b.get('method') or '—'}" + (f" · R{b['round']} {b['clock']}" if b.get("method") not in ("Decision", None) else ""),
                 "Favorite": b.get("fav") or "—", "Fav chance": "—" if b.get("fav_p") is None else f"{b['fav_p']:.0%}",
                 "Fav won": {True: "✅", False: "❌ upset"}.get(b.get("fav_won"), "—"),
                 "Rounds line": "—" if b.get("total_point") is None else
                 f"{b['total_point']} · " + {True: "Over", False: "Under"}.get(b.get("over"), "—")}
                for b in card.get("bouts") or []]
        _cl.auto_table(pd.DataFrame(rows), hide_index=True, width="stretch")
        if s.get("brier") is not None:
            st.caption(f"Brier score of the favorites' prices: {s['brier']:.3f} (0 = perfect; 0.25 = a coin flip).")
        with st.expander("📣 Discord recap (copy)"):
            st.code(card.get("recap") or "", language=None)
    else:
        st.caption("No card yesterday — this morning only settled open UFC bets.")
    tr = rep.get("trend") or {}
    if tr.get("bands"):
        st.markdown(f"##### Favorites by price, last {tr['days']} days ({tr['bouts']} bouts)")
        _cl.auto_table(pd.DataFrame([{"Favorite priced": b["band"], "Bouts": b["bouts"], "Priced at": f"{b['priced_at']:.0%}",
                                    "Won": f"{b['won']:.0%}"} for b in tr["bands"]]), hide_index=True, width="stretch")
    stl = rep.get("settlement") or {}
    if stl.get("settled"):
        st.markdown("##### Bets settled")
        _cl.auto_table(pd.DataFrame(stl["settled"]), hide_index=True, width="stretch")
    if stl.get("unresolved"):
        st.markdown("##### Left for you")
        _cl.auto_table(pd.DataFrame(stl["unresolved"]), hide_index=True, width="stretch")


if SPORT_KEY == "UFC":
    _ufc_page()
    st.stop()
if SPORT_KEY not in PG.ESPN:
    st.info(f"The Postgame Review covers {', '.join(PG.ESPN)} so far. Switch sport on the Home page.")
    st.stop()


@st.cache_data(ttl=1800, show_spinner=False)
def load_results(sport: str, slate_date: str, games: tuple) -> dict:
    return PG.fetch_results(sport, slate_date, list(games))


@st.cache_data(ttl=1800, show_spinner=False)
def load_results_many(sport: str, wanted: tuple) -> dict:
    """Nov 30 (41 of the page's 47 s cold were box scores fetched one date, then one game, at a time): every date's
    results fetched side by side. {date: results}."""
    from concurrent.futures import ThreadPoolExecutor
    if not wanted:
        return {}
    with ThreadPoolExecutor(max_workers=min(4, len(wanted))) as pool:
        got = list(pool.map(lambda dg: PG.fetch_results(sport, dg[0], list(dg[1])), wanted))
    return {dg[0]: r for dg, r in zip(wanted, got)}


def graded_for(sport: str, dates: list) -> list:
    """Nov 30 (owner-page audit: 1.3 s of every repeat visit re-read and re-graded the same saved snapshots): kept
    10 minutes per sport and set of days."""
    return [dict(r) for r in _graded_for(sport, tuple(dates or ()))]


GRADED_V = 1          # bump when postgame.grade changes, so saved days are graded again
GRADED_SETTLE_DAYS = 2  # a day's grades are saved only once it is this old and nothing on it is pending


def _graded_key(sport: str, d: str) -> str:
    return f"pg_graded:v{GRADED_V}:{sport}:{d}"


@st.cache_data(ttl=600, show_spinner=False, max_entries=16)
def _graded_for(sport: str, dates: tuple) -> list:
    """Nov 30 (first visit after a restart: ~22 s live, 8 s on the runner, nearly all ESPN box scores for up to 30
    past days): a settled day's grades never change, so each is saved once and read back in one query after that.
    Only the days not saved yet are graded from the box scores."""
    from datetime import date as _d, timedelta as _td
    dates = list(dates)
    if not dates:                                               # as before: no days named reads every saved snapshot
        return [r for _, rows in sorted(_grade_days(sport, None).items()) for r in rows]
    settle = (_d.today() - _td(days=GRADED_SETTLE_DAYS)).isoformat()
    try:
        saved = MS.get_settings([_graded_key(sport, d) for d in dates if d <= settle]) or {}
    except Exception:                                           # noqa: BLE001
        saved = {}
    out_by = {d: saved[_graded_key(sport, d)] for d in dates if isinstance(saved.get(_graded_key(sport, d)), list)}
    todo = [d for d in dates if d not in out_by]
    for d, rows in _grade_days(sport, todo).items():
        out_by[d] = rows
        if d <= settle and rows and not any(r.get("result") == "pending" for r in rows):
            try:
                MS.save_setting(_graded_key(sport, d), rows)
            except Exception:                                   # noqa: BLE001
                pass
    out = []
    for d in sorted(out_by):
        out += out_by[d]
    return out


def _grade_days(sport: str, dates: list) -> dict:
    """{day: graded rows} straight from the snapshots and the box scores (dates=None: every saved snapshot)."""
    if dates is not None and not dates:
        return {}
    snaps = MS.load_snapshots(sport, dates)
    by_day = {}
    for s in snaps:
        by_day.setdefault(s["slate_date"], []).append(s)
    wanted = tuple((d, tuple(sorted({(s["team"], s["opp"]) for s in by_day[d]}))) for d in sorted(by_day))
    res = load_results_many(sport, wanted)
    return {d: PG.grade(by_day[d], res.get(d) or {}) for d in sorted(by_day)}


dates = MS.snapshot_dates(SPORT_KEY)
if not dates:
    st.info("No kickoff snapshots yet. They're saved automatically whenever Best Bets, Edge Board or Position Matchups "
            "price props with book lines before a game starts — open one of those before the next slate, then come "
            "back here after the games.")
    st.stop()

# Nov 29 (grades: "one approve list"): what, if anything, needs the owner -- in one line above the tabs. Tunings and
# model weights apply themselves once they hold up on held-out days; the owner's only action is retiring one.
try:
    _act_t = [t for t in MS.list_tuning() if t.get("sport") == SPORT_KEY]
    _act_b = [b for b in getattr(MS, "list_blend", lambda **k: [])(active_only=True) if b.get("sport") == SPORT_KEY]
    st.info(f"**Nothing here needs your approval.** Adjustments apply themselves once they hold up on days they "
            f"weren't fitted on. {SPORT_KEY} has {len(_act_t)} active tuning(s) and {len(_act_b)} active model "
            "weight(s) — retire any of them on 🛠️ Active adjustments. Advice that needs a rule change is listed under "
            "📈 Patterns & suggestions.", icon="✅")
except Exception:                                                   # noqa: BLE001
    pass

tab_morning, tab_day, tab_trend, tab_week, tab_adj = st.tabs(["🌅 Morning report", "📋 One slate",
                                                              "📈 Patterns & suggestions", "📐 Weekly tuning",
                                                              "🛠️ Active adjustments"])


def _pct(x):
    return "—" if x is None else f"{x:.0%}"


def _money(x):
    return "—" if x is None else f"{x:+.0%}"


def _use_table(rows):
    """Use-tag record with the 🔒 Most probable (Best Bets' lock) row on top."""
    ur = PG.use_record(rows)
    lock = PG.lock_record(rows)
    money = PG.money_record(rows)
    out = ([money] if money else []) + ([lock] if lock else []) + ur
    import pick_records as _PR
    return [{"Use": r["Use"], "Record": f"{r['Hits']}-{r['Graded'] - r['Hits']}", "Hit rate": _pct(r["Hit rate"]),
             "Likely range": _PR.range_text(r["Hits"], r["Graded"]),
             "Model said": _pct(r.get("Model said")), "Profit per $1": _money(r.get("Profit per $1"))} for r in out]



def _auto_line(cal, side):
    """Nov 11: what the morning's automatic calibration decided for one side ("Over", "Under", "overall")."""
    d = next((x for x in (cal or {}).get("auto") or [] if x.get("side") == side), None)
    name = "Overall (ticket math)" if side == "overall" else f"{side}s"
    if not d:
        return f"🤖 {name}: decided automatically each morning — nothing for you to do."
    if d.get("applied"):
        return f"🤖 {name}: changed {d['active']:.2f} → {d['new']:.2f} this morning — {d['why']}."
    return f"🤖 {name}: kept at {d['active']:.2f} — {d['why']}. Nothing for you to do."


with tab_morning:
    mornings = MS.daily_review_mornings(SPORT_KEY)
    if not mornings:
        st.info("No morning report yet. One is written at 3:30 AM ET each day for every sport with a slate the day "
                "before (or open bets): yesterday graded against the box scores, the adjustments the last 30 days "
                "point to, and open Bet Log props settled.")
    else:
        mpick = st.selectbox("Morning", mornings, key="pgr_morning")
        rep = MS.load_daily_review(SPORT_KEY, mpick) or {}
        st.caption(f"Written {str(rep.get('created', ''))[:16].replace('T', ' ')} UTC.")
        for n in rep.get("notes") or []:
            st.markdown(f"- {n}")
        cal = rep.get("calibration") or {}
        if cal.get("buckets"):
            with st.expander(f"🎯 How honest the chances have been ({cal.get('n', 0)} graded reads)"):
                _cl.auto_table(pd.DataFrame([{"Chance shown": b["range"], "Reads": b["n"], "Avg shown": _pct(b["shown"]),
                                            "Hit": _pct(b["hit"]), f"Honest at {cal['s']:.2f}": _pct(b["honest"])}
                                           for b in cal["buckets"]]), hide_index=True, width="stretch")
                ll = cal.get("log_loss") or (None, None)
                st.caption(f"Best-fitting honest-chance factor: **{cal['s']:.2f}** (1.00 = trust the chances as "
                           f"shown; active now: {cal.get('active', 1.0):.2f}). Log loss {ll[0]} → {ll[1]}. Used in "
                           f"ticket math (Slip Lab's ticket checker); the boards keep showing the model's chance.")
                st.caption(_auto_line(cal, "overall"))
        bs = (cal or {}).get("by_side") or {}
        if bs.get("Over") or bs.get("Under"):
            act = (cal or {}).get("side_active") or [1.0, 1.0]
            with st.expander("⚖️ Overs vs Unders — is each side's chance honest?"):
                _cl.auto_table(pd.DataFrame([{
                    "Side": sd, "Reads": v.get("n", 0), "Chance shown": _pct(v.get("said")), "Hit": _pct(v.get("hit")),
                    "Best factor": f"{v['s']:.2f}" if v.get("enough") else "— (needs more reads)",
                    "Active now": f"{act[0 if sd == 'Over' else 1]:.2f}"} for sd, v in bs.items()]),
                    hide_index=True, width="stretch")
                st.caption("A factor below 1.00 pulls that side's chance toward 50% on the boards — the chance shown, its "
                           "value at the price and the Use tags all use it, so fewer weak reads on that side qualify. "
                           "1.00 = trust that side as shown.")
                for sd in ("Over", "Under"):
                    st.caption(_auto_line(cal, sd))
                if any(abs(a - 1.0) > 1e-9 for a in act) and st.button(f"Undo: turn per-side factors off for {SPORT_KEY}",
                                                                          key=f"pgr_side_off_{mpick}"):
                    for c in MS.list_calibration():
                        if c["sport"] in (f"{SPORT_KEY}:Over", f"{SPORT_KEY}:Under"):
                            MS.retire_calibration(int(c["id"]))
                    st.success("Turned off.")
                # Nov 17: trust in the model vs the books (calibration.trust) -- props, and TD scorers on their own
                _t, _ttd = CAL.trust(SPORT_KEY), CAL.trust(SPORT_KEY, "Anytime TD")
                st.caption(f"**Trust in the model vs the books:** props {_t:.2f}"
                           + (f", TD scorers {_ttd:.2f}" if SPORT_KEY in ("NFL", "NCAAF") else "")
                           + " (1.00 = the model as is; lower = each chance pulled toward the books' no-vig chance). "
                             "Refit every morning; a pull toward the books applies at once, a move back needs held-out proof.")
                _mt = CAL.market_trusts(SPORT_KEY)
                if _mt:
                    st.caption("**Markets with their own trust** (each earned on held-out days): "
                               + ", ".join(f"{m} {v:.2f}" for m, v in sorted(_mt.items()))
                               + ". Every other market uses the sport's.")
                if (_t < 1.0 or _ttd < 1.0 or _mt) and st.button(f"Undo: trust the model fully again for {SPORT_KEY}",
                                                                 key=f"pgr_trust_off_{mpick}"):
                    for c in MS.list_calibration():
                        if c["sport"] in (f"{SPORT_KEY}:trust", f"{SPORT_KEY}:trust:TD") \
                                or str(c["sport"]).startswith(f"{SPORT_KEY}:trust:m:"):
                            MS.retire_calibration(int(c["id"]))
                    st.success("Turned off.")
        for d, s in sorted((rep.get("slates") or {}).items()):
            c = s["counts"]
            st.markdown(f"##### Slate {d}")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Graded", c["hit"] + c["miss"] + c["push"])
            m2.metric("Hit rate", _pct(c["hit"] / (c["hit"] + c["miss"])) if c["hit"] + c["miss"] else "—")
            m3.metric("Model side right", _pct(s["model"]["right"] / s["model"]["graded"]) if s["model"]["graded"] else "—")
            m4.metric("Void / pending", f"{c['void']} / {c['pending']}")
            mp = s.get("most_probable") or {}
            use_rows = [{"Use": u["Use"], "Record": f"{u['Hits']}-{u['Graded'] - u['Hits']}",
                         "Hit rate": _pct(u["Hit rate"]), "Model said": _pct(u.get("Model said")),
                         "Profit per $1": "—"} for u in s.get("use") or []]
            mo = s.get("money") or {}
            if (mo.get("hits") or 0) + (mo.get("misses") or 0):
                use_rows.insert(0, {"Use": PE.MONEY_PICK, "Record": f"{mo['hits']}-{mo['misses']}",
                                    "Hit rate": _pct(mo.get("hit_rate")), "Model said": _pct(mo.get("chance")),
                                    "Profit per $1": _money(mo.get("profit"))})
            if (mp.get("hits") or 0) + (mp.get("misses") or 0):
                use_rows.insert(0, {"Use": PE.MOST_PROBABLE, "Record": f"{mp['hits']}-{mp['misses']}",
                                    "Hit rate": _pct(mp.get("hit_rate")), "Model said": _pct(mp.get("chance")),
                                    "Profit per $1": _money(mp.get("profit"))})
            if use_rows:
                _cl.auto_table(pd.DataFrame(use_rows), hide_index=True, width="stretch")
            if s.get("markets"):
                _cl.auto_table(pd.DataFrame([{"Market": mk["market"], "Graded": mk["graded"], "Hit rate": _pct(mk["hit_rate"]),
                                            "Model side": _pct(mk["model_side"]),
                                            "Results vs projection": "—" if mk["vs_projection"] is None
                                            else f"{mk['vs_projection']:+.0%}"} for mk in s["markets"]]),
                             hide_index=True, width="stretch")
            g, so = s["big_gap"], s["star_out"]
            st.caption(f"Line far from projection: {g['graded']} props, model right {_pct(g['model_right'])}. "
                       f"Star-out props: {so['graded']}, hit {_pct(so['hit_rate'])} (Overs {_pct(so['overs'])}, "
                       f"Unders {_pct(so['unders'])}). Misses by cause: "
                       + (", ".join(f"{k} {v}" for k, v in s["causes"].items()) or "none") + ".")
            if s.get("top_misses"):
                with st.expander(f"Biggest misses among Use-tagged picks ({len(s['top_misses'])})"):
                    _cl.auto_table(pd.DataFrame([{"Player": r["player"], "Game": r["game"], "Market": r["market"],
                                                "Pick": f"{r['side']} {r['line']}", "Proj": r["projection"],
                                                "Actual": r["actual"], "Use": r["use"], "Cause": r["cause"] or ""}
                                               for r in s["top_misses"]]), hide_index=True, width="stretch")
        tr = rep.get("trend") or {}
        if tr.get("beat"):
            st.markdown(f"##### 📈 Did players beat the model? (last {tr.get('days', 30)} days)")
            _cl.auto_table(pd.DataFrame([{
                "Market": b["market"], "Graded": b["n"], "Finished above projection": _pct(b["beat_proj"]),
                "Actual ÷ projection": "—" if b["median_ratio"] is None else f"{b['median_ratio']:.2f}",
                "Model took Under": _pct(b["under_share"]),
                "Unders beaten": _pct(b["under_beaten"]), "Unders said they'd lose": _pct(None if b["under_said"] is None
                                                                                          else 1 - b["under_said"]),
                "Overs hit": _pct(b["over_hit"]), "Overs said": _pct(b["over_said"])} for b in tr["beat"]]),
                hide_index=True, width="stretch")
            st.caption("Finished above projection under 50% = players fall SHORT of the model more often than they beat "
                       "it. The Under calls are fine when 'Unders beaten' is at or below what they said they'd lose; an "
                       "Over side that hits well below what it said is the one running hot (see ⚖️ Overs vs Unders above).")
        st.markdown(f"##### Suggestions (last {tr.get('days', 30)} days · {tr.get('graded', 0)} graded props)")
        sugg = rep.get("suggestions") or []
        if not sugg:
            st.caption("Nothing consistent enough to act on yet.")
        for i, sgt in enumerate(sugg):
            with st.container(border=True):
                st.markdown(sgt["text"])
                if sgt["kind"] == "tuning":
                    d = next((t for t in rep.get("auto_tuning") or [] if t.get("market") == sgt["market"]
                              and (t.get("slot") or "") == (sgt.get("slot") or "")), None)
                    st.caption(("🤖 Applied automatically this morning — " + d["why"] + "." if d and d.get("applied")
                                else "🤖 Automatic — not applied yet: " + d["why"] + ". It applies itself once it "
                                     "holds up; nothing for you to do." if d and d.get("why")
                                else "🤖 Automatic — the morning job decides; nothing for you to do."))
                elif sgt["kind"] == "info":
                    st.caption("For your information — no change suggested.")
                else:
                    st.caption("Advice — this one needs a rule change in the model; ask Claude to apply it.")
        stl = rep.get("settlement") or {}
        st.markdown("##### Bet Log settlement")
        done_rows = [{"Bet": x["description"], "Actual": x["actual"], "Result": x["result"]} for x in stl.get("settled") or []]
        done_rows += [{"Bet": f"Ticket {t['ticket']} (#{t['id']})", "Actual": None, "Result": t["result"]}
                      for t in stl.get("tickets") or []]
        if done_rows:
            _cl.auto_table(pd.DataFrame(done_rows), hide_index=True, width="stretch")
        else:
            st.caption("No open props were settled this morning.")
        left = (stl.get("unresolved") or []) + (stl.get("still_pending") or [])
        if left:
            st.warning(f"{len(left)} left open for a person — settle these in the Bet Log:")
            _cl.auto_table(pd.DataFrame([{"Bet": x["description"], "Why": x["why"]} for x in left]),
                         hide_index=True, width="stretch")

with tab_day:
    pick = st.selectbox("Slate date", dates, key="pgr_date")
    with st.spinner("Pulling the box scores..."):
        graded = graded_for(SPORT_KEY, [pick])
    done = [r for r in graded if r["result"] in ("hit", "miss", "push")]
    pending = sum(1 for r in graded if r["result"] == "pending")
    void = sum(1 for r in graded if r["result"] == "void")
    if not done:
        st.info("Nothing to grade yet for this date" + (f" — {pending} props are waiting on final box scores." if pending else "."))
    else:
        mh, mn = PG.model_record(done)
        hits = sum(r["result"] == "hit" for r in done)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Props graded", len(done), help=f"{void} void (no box-score line) · {pending} pending")
        m2.metric("Pick side record", f"{hits}-{len(done) - hits}")
        m3.metric("Model side (projection vs line)", f"{mh}/{mn}", f"{mh / mn:.0%}" if mn else None)
        cc = PG.cause_counts(done)
        model_misses = sum(cc.get(c, 0) for c in PG.MODEL_CAUSES)
        m4.metric("Misses on the model", f"{model_misses} of {sum(cc.values())}",
                  help="Volume or role misses (the model's opportunity call). The rest is the player or the game script.")
        st.markdown("##### Was the Use tag right?")
        ur = _use_table(done)
        if ur:
            _cl.auto_table(pd.DataFrame(ur), hide_index=True, width="stretch")
            st.caption(f"{PE.MOST_PROBABLE} = Best Bets' lock: 60%+ to hit, the projection 15%+ past the line, books "
                       "not far off. Profit is at the price saved before kickoff.")
        st.markdown("##### Why the misses missed")
        st.caption("**Volume** / **Role change**: the targets, carries, attempts or minutes were 25%+ off the model's "
                   "call — that's the model. **Player**: the chances came and weren't converted. **Blowout**: decided by "
                   "17+. **Usage absorbed**: an Under on a player a teammate's fresh absence moved, whose minutes came "
                   "in 10%+ above the call — the bump was too small. A volume swing that favored the bet doesn't count "
                   "against the model.")
        if cc:
            _cl.auto_table(pd.DataFrame([{"Cause": k, "Misses": v} for k, v in sorted(cc.items(), key=lambda kv: -kv[1])]),
                         hide_index=True)
        games = ["All games"] + sorted({r["game"] for r in done})
        gpick = st.selectbox("Game", games, key="pgr_game")
        rows = [r for r in graded if gpick == "All games" or r["game"] == gpick]
        C.hit_miss_breakdown(rows, "result", "chance", key="pgr_hm", title="Props that hit and missed")
        rows = C.show_filter(rows, "result", key="pgr_hm_show")    # Nov 19: all / only the hits / only the misses
        icon = {"hit": "✅", "miss": "❌", "push": "➖", "void": "∅ void", "pending": "⏳"}
        _cl.auto_table(pd.DataFrame([{
            "Game": r["game"], "Player": r["player"], "Market": r["market"], "Slot": r.get("slot") or "",
            "Proj": round(r["projection"], 1), "Line": r["line"], "Actual": r["actual"], "Pick": r["side"],
            "Chance": r.get("chance"), "Result": icon.get(r["result"], r["result"]),
            "Model side": "—" if r["model_hit"] is None else ("✅" if r["model_hit"] else "❌"),
            "Use": r.get("use_tag") or "—",
            "Volume": "—" if r.get("proj_opp") is None or r.get("actual_opp") is None
            else f"{r['proj_opp']:.1f} → {r['actual_opp']:.0f}",
            "Cause": r.get("cause") or "",
        } for r in rows]), hide_index=True, width="stretch",
            column_config={"Chance": st.column_config.NumberColumn(format="percent")})

with tab_trend:
    window = st.select_slider("Look back", options=[7, 14, 30, 60], value=30, key="pgr_window",
                              format_func=lambda d: f"{d} days")
    cutoff = (date.today() - timedelta(days=window)).isoformat()
    in_window = [d for d in dates if d >= cutoff]
    with st.spinner(f"Grading {len(in_window)} slates..."):
        graded_all = [r for r in graded_for(SPORT_KEY, in_window) if r["result"] in ("hit", "miss", "push")]
    if not graded_all:
        st.info("No graded props in this window yet.")
    else:
        st.caption(f"{len(graded_all)} graded props across {len(in_window)} slates.")
        st.markdown("##### Was the Use tag right? (whole window)")
        _cl.auto_table(pd.DataFrame(_use_table(graded_all)), hide_index=True, width="stretch")
        by_m = {}
        for r in graded_all:
            by_m.setdefault(r["market"], []).append(r)
        _cl.auto_table(pd.DataFrame([{
            "Market": m, "Graded": len(rs),
            "Model side": f"{sum(1 for r in rs if r['model_hit']) / max(1, sum(1 for r in rs if r['model_hit'] is not None)):.0%}",
            "Results vs projection": f"{(sum(r['actual'] for r in rs) / max(1e-9, sum(r['projection'] for r in rs))) - 1:+.0%}",
            "Volume misses": sum(1 for r in rs if r.get("cause") in PG.MODEL_CAUSES),
        } for m, rs in sorted(by_m.items())]), hide_index=True, width="stretch")
        active = {(t["sport"], t["market"], t.get("slot") or ""): float(t["factor"]) for t in MS.list_tuning()}
        sugg = PG.suggestions(graded_all, active)
        st.markdown("##### Suggestions")
        if not sugg:
            st.caption(f"Nothing consistent enough to act on yet (a market needs {PG.MIN_MARKET_N}+ graded props running "
                       f"{PG.MARKET_BIAS:.0%}+ off before a change is suggested).")
        for i, sgt in enumerate(sugg):
            with st.container(border=True):
                st.markdown(sgt["text"])
                if sgt["kind"] == "tuning":
                    st.caption("🤖 For reference — the morning job applies tunings like this by itself once they hold "
                               "up on enough slates (see 🌅 the morning report). Nothing for you to approve.")
                elif sgt["kind"] == "info":
                    st.caption("For your information — no change suggested.")
                else:
                    st.caption("Advice — this one needs a rule change in the model; ask Claude to apply it.")

with tab_week:
    weeks = MS.daily_review_mornings(f"{SPORT_KEY}-tuning")
    if not weeks:
        st.info("No tuning report yet. It runs every morning after the review (Nov 14; it was weekly): calibration by "
                "market and side, profit at the posted price, closing-line value for logged bets, and how much the "
                "model should count against the books' line in each market.")
    else:
        wpick = st.selectbox("Week of", weeks, key="pgr_week")
        wrep = MS.load_daily_review(f"{SPORT_KEY}-tuning", wpick) or {}
        st.markdown(wrep.get("markdown") or "")
        for p in wrep.get("proposals") or []:
            with st.container(border=True):
                st.markdown(f"**{p['market']}** — model weight {p['now']:.2f} → **{p['w']:.2f}** ({p['n']} graded reads)")
                if p.get("applied"):
                    st.caption(f"🤖 Applied automatically — {p.get('why', 'held up on held-out days')}. "
                               "Retire it any time on the next tab.")
                else:
                    st.caption(f"🤖 Not applied — {p.get('why', 'waiting for the automatic check')}. Nothing for "
                               "you to do; next week's report checks again.")

with tab_adj:
    # getattr: Streamlit Cloud can re-run this page with an older model_store still loaded (until the app reboots)
    for b in getattr(MS, "list_blend", lambda **k: [])(active_only=False):
        with st.container(border=True):
            st.markdown(f"**{b['sport']} · {b['market']}** — model weight {float(b['w']):.2f} vs the books"
                        f" · {'🟢 active' if b.get('active') else '⚪ retired'} · approved {str(b.get('approved_ts'))[:16]}")
            if b.get("active") and st.button("Retire", key=f"pgr_retire_blend_{b['id']}"):
                if getattr(MS, "retire_blend", lambda _i: False)(b["id"]):
                    st.success("Retired.")
                else:
                    st.error("Couldn't retire it.")
    rows = MS.list_tuning(active_only=False)
    if not rows:
        st.info("No adjustments active yet.")
    for t in rows:
        with st.container(border=True):
            st.markdown(f"**{t['sport']} · {t['market']}{' · ' + t['slot'] if t.get('slot') else ''}** — ×{float(t['factor']):.3f}"
                        f" · {'🟢 active' if t.get('active') else '⚪ retired'} · approved {str(t.get('approved_ts'))[:16]}")
            st.caption(t.get("reason") or "")
            if t.get("active") and st.button("Retire", key=f"pgr_retire_{t['id']}"):
                if MS.retire_tuning(t["id"]):
                    st.success("Retired.")
                else:
                    st.error("Couldn't retire it.")
