"""
66_Price_Edge.py -- every book price that beats the market's own fair price (Nov 29, owner: "build 1-3 and 6").

The +EV board: each sportsbook's (and exchange's) price on a player prop against the no-vig chance of the OTHER books
at the same line, sharper prices weighted up (ev_board.py). The model plays no part in the number; its own chance shows
beside it. Every row shown is kept at its first sighting and graded the next morning, so the board has its own record.
Reads the same cached props feed the Pick'em board uses -- no new Odds API spend.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
from datetime import datetime, timedelta

import pandas as pd
import pytz
import streamlit as st

import best_bets_data as BBD
import components as C
import ev_board as EV
import sports

ET = pytz.timezone("US/Eastern")
_active = sports.active()
C.page_header("💲", "Best prices", "Every book price that beats the market's own fair price — the bets that pay more "
                                 "than they should, whatever the model thinks")
SPORTS = ("NBA", "NFL", "NHL", "NCAAF", "NCAAMB")
import sport_scope as _SC
_ALL = _SC.current() == _SC.ALL                                 # Dec 2 (owner): "All sports" on Best prices
if not _ALL and not sports.require_sport(list(SPORTS), "Price Edge"):
    st.stop()
SK = _active.key if _active.key in SPORTS else "NBA"
api = BBD.get_odds_api_key()
if not api:
    st.info("No odds key on this build, so there are no prices to compare.")
    st.stop()
date_str = datetime.now(ET).strftime("%Y-%m-%d")

c1, c2, c3, c4, c5 = st.columns([1, 1, 1, 1, 1])
min_ev = c1.select_slider("Smallest edge", options=[0.01, 0.02, 0.03, 0.05, 0.08], value=0.02,
                          format_func=lambda v: f"{v:.0%} per $1", key="pe_min_ev")
mine_only = c2.toggle("Only my sportsbook", value=False, key="pe_mine",
                      help="Off: the best price at any book. On: only prices at your sportsbook (sidebar).")
with_ex = c4.toggle("Exchanges as a price", value=False, key="pe_ex",
                    help="Novig and ProphetX: their quotes always count toward the fair price. On, their own prices can "
                         "be the edge too — an exchange takes almost no margin, so one side often beats the books' fair "
                         "price by a few percent. Only useful if you have an account there.")
with_off = c5.toggle("Include offshore books", value=False, key="pe_off",
                     help="Bovada, BetOnline, MyBookie, LowVig and BetUS. Off by default: their prop lines move slowly, "
                          "so most of their \"edges\" are a stale number — on this board's own record they lost "
                          "money while the licensed books' rows didn't. Their prices still count toward the fair price.")
hide_stale = c3.toggle("Hide likely-stale prices", value=True, key="pe_stale",
                       help=f"An edge of {EV.STALE_EV:.0%}+ usually means one book hasn't moved its line yet — real "
                            "for a minute, then gone, and often voided. Off shows them, flagged.")


def _load(sk=None):
    sk = sk or SK
    main = BBD.fetch_generic_offers(sk, date_str, api)
    ids = tuple(sorted({o["event_id"] for o in main if o.get("event_id")}))
    return BBD.merge_offers(main, BBD.fetch_pickem_extra_offers(sk, date_str, api, ids))   # the exchanges' prices


def _log_box(rs, sport_of, key):
    """Dec 7 (owner: "on best prices I can open the player card but not log the bet"): owner build only -- choose the
    rows you placed and log them with the usual log panel, at this row's book and price."""
    if not C.is_owner() or not rs:
        return
    import log_ui as _LU
    with st.expander("📝 Log bets from this board", expanded=False):
        lab = [f"{sport_of(r)} · {r['player']} {r['side']} {r['line']:g} {r['market']} · {float(r['price']):+.0f} "
               f"{BBD.O.book_label(r['book'])}" for r in rs]
        by = dict(zip(lab, rs))                                 # chosen by label, so a re-sorted board can't swap rows
        pick = st.multiselect("Bets you placed", lab, key=f"{key}_pick", placeholder="Choose the rows you bet")
        items = [{"sport": sport_of(r), "kind": "Prop", "player": r["player"], "market": r["market"],
                  "side": r["side"], "line": r["line"], "game": r.get("game"), "price": r["price"], "book": r["book"],
                  "chance": r.get("fair"), "pick": f"{r['player']} {r['market']} {r['side']} {float(r['line']):g}"}
                 for r in (by[x] for x in pick if x in by)]
        _LU.panel(items, f"{key}_panel", date_str, tag="best-prices")


def _all_sports_board():
    """Dec 2 (owner: "when I try to look at all sports I am not allowed"): the best prices across every sport playing
    today, one table, the same toggles. The full board for one sport (model check, coach, sharp vs retail, arbs) opens
    when a sport is picked in the sidebar."""
    _now = datetime.now(pytz.utc)
    out = []
    for sk in SPORTS:
        try:
            if not sports.in_season(sk):
                continue
            offs = _load(sk)
        except Exception:                                       # noqa: BLE001
            continue
        nm = {v: k for k, v in (sports.get(sk).market_map or {}).items()}
        bks = None
        if mine_only:
            try:
                import my_books as MB
                bks = [MB.book()]
            except Exception:                                   # noqa: BLE001
                bks = None
        for r in EV.find(offs, sk, nm, min_ev=min_ev, books=bks,
                         exclude=(() if with_ex else EV.EXCHANGES) + (() if with_off else EV.OFFSHORE)):
            try:
                if datetime.fromisoformat(str(r["kickoff"]).replace("Z", "+00:00")) <= _now:
                    continue
            except (TypeError, ValueError, KeyError):
                pass
            if hide_stale and r.get("stale"):
                continue
            out.append(dict(r, _sport=sk))
    if not out:
        st.info("No price beats the market's fair price by that much in any sport right now. Edges come and go as "
                "books move — check back, or lower the smallest edge.")
        return
    out.sort(key=lambda r: -(r.get("ev") or 0))
    _bk = BBD.O.book_label

    def _when(r):
        try:
            import todays_best as _TBk
            return C.kickoff_label(_TBk.listed(datetime.fromisoformat(str(r["kickoff"]).replace("Z", "+00:00"))
                                               .astimezone(ET)))
        except (TypeError, ValueError, KeyError):
            return ""
    _cl.auto_table(pd.DataFrame([{                              # each row's Sport opens the right player card
        "Sport": r["_sport"], "Player": r["player"], "Bet": f"{r['side']} {r['line']:g} {r['market']}",
        "Price": f"{float(r['price']):+.0f}", "Book": _bk(r["book"]), "Edge per $1": r["ev"],
        "Fair chance": r["fair"], "Starts": _when(r), "Game": r.get("game"),
        "Market": r["market"]} for r in out[:150]]),                # Dec 4 (owner): the card opens on this bet
        hide_index=True, width="stretch",
        column_order=["Sport", "Player", "Bet", "Price", "Book", "Edge per $1", "Fair chance", "Starts", "Game"],
        column_config={"Sport": st.column_config.TextColumn("League"),   # Dec 7: same header as the other tables
                       "Edge per $1": st.column_config.NumberColumn(format="percent"),
                       "Fair chance": st.column_config.NumberColumn(format="percent")})
    st.caption(f"{len(out)} prices across every sport playing today, best edge first. Pick one sport in the sidebar for "
               "its full board: the model's check on each row, My Coach's grade, sharp vs retail, and arbs.")
    _log_box(out[:150], lambda r: r["_sport"], "pe_all_log")


@st.cache_data(ttl=600, show_spinner=False, max_entries=2)
def _record(since, off):
    # Nov 29: read once per 10 minutes, not every visit. Nov 30: the record of the board as shown (offshore rows only
    # with the offshore toggle on)
    return EV.record(r for r in EV.load(since) if off or r.get("book") not in EV.OFFSHORE)


@st.cache_data(ttl=600, show_spinner=False, max_entries=2)
def _record_pair(yday, off):
    # Dec 6 (owner): total W-L since the board's record began + yesterday's -- summaries only are cached
    return EV.record_pair(EV.load(EV.SINCE), yday, off)


def _show_record():
    """Dec 6 (owner): the board's W-L -- total and yesterday -- on every view, All sports included."""
    try:
        _yd = C.yesterday_et()
        _rp = _record_pair(_yd, with_off)
        C.record_pair(_rp["total"], _rp["yday"], _yd, total_label=f"Record ({C.since_label(EV.SINCE)})",
                      total_help="Every row this board showed, kept at its first sighting and graded the next morning — "
                                 "one unit a row at the price it first showed. Units in the small print.")
    except Exception:                                               # noqa: BLE001 -- never costs the page
        pass

    try:
        rec = _record(EV.SINCE, with_off)                 # Dec 8 (QC 3): total, like every record
        _rec = (f"{rec['w']}–{rec['l']}, {rec['units']:+.1f} units ({rec['roi']:+.1%} a bet)" if rec["n"]
                else "no graded rows yet — the first grades come with tomorrow morning's review")
    except Exception:                                               # noqa: BLE001
        _rec = "not available"
    st.caption(f"📒 This board's record ({C.since_label(EV.SINCE)}), one unit a row at the price it first showed: **{_rec}**")


_show_record()

if _ALL:
    with st.spinner("Comparing every book's prices in every sport…"):
        _all_sports_board()
    st.stop()


with st.spinner("Comparing every book's prices…"):
    try:
        offers = _load()
    except Exception as e:                                      # noqa: BLE001
        st.warning(f"The odds feed couldn't be read just now ({type(e).__name__}).")
        st.stop()
names = {v: k for k, v in (_active.market_map or {}).items()}
books = None
_usable = None
try:                                                            # Dec 1 (owner: Book accounts): route to books he can bet
    if st.secrets.get("AUDIENCE", "owner") == "owner":
        import book_accounts as _BA
        _acc = _BA.load()
        if _acc and st.toggle("Only books I can bet", value=False, key="pe_usable",
                              help="From Book accounts: books that haven't limited you and have money in them."):
            _usable = _BA.usable(_acc)
except Exception:                                               # noqa: BLE001
    _usable = None
if mine_only:
    try:
        import my_books as MB
        books = [MB.book()]
    except Exception:                                           # noqa: BLE001
        books = None
if _usable is not None:
    books = [b for b in (books or _usable) if b in _usable] or ["-none-"]
rows = EV.find(offers, SK, names, min_ev=min_ev, books=books,
               exclude=(() if with_ex else EV.EXCHANGES) + (() if with_off else EV.OFFSHORE))   # Nov 29/30 defaults
now = datetime.now(pytz.utc)


def _started(r, at=None):
    try:
        return datetime.fromisoformat(str(r["kickoff"]).replace("Z", "+00:00")) <= (at or now)
    except (TypeError, ValueError):
        return False


rows = [r for r in rows if not _started(r)]
@st.cache_resource(show_spinner=False)
def _last_saved():
    return {}                                                   # sport -> time of the last save, shared by visitors


if hide_stale:
    rows = [r for r in rows if not r["stale"]]

# the model's chance beside the market's, where it read the same line
try:
    reads = BBD.load_slate_reads(SK, date_str, BBD.O.DEFAULT_BOOK) or {}
except Exception:                                               # noqa: BLE001
    reads = {}
import props_engine as PE
_by = {}
for (_pid, mk), rd in reads.items():
    _by[(PE.norm_name(rd.get("player") or ""), mk)] = rd


def _model(r):
    """The model's chance of the row's bet AT THE ROW'S LINE. Nov 29 (owner: Allen Graves graded A here, D on his
    card): the row is often a different line than the card's main prop (Under 4.5 at one book vs Under 5.5 at -122),
    so at another line the model's spread is read there, shifted by the same blend toward the books the card's chance
    carries at the main line. None when the model has no read on the player's market."""
    rd = _by.get((PE.norm_name(r["player"] or ""), r["market_key"]))
    if not rd or rd.get("line") is None or rd.get("p_final") is None:
        return None
    p = float(rd["p_final"])
    if float(rd["line"]) != float(r["line"]):
        try:
            fl = rd.get("sd_floor") or (0.25, 1.0)
            at = PE.prob_over(rd["projection"], rd.get("values") or [], float(r["line"]), rd.get("dist") or "normal", *fl)
            here = PE.prob_over(rd["projection"], rd.get("values") or [], float(rd["line"]), rd.get("dist") or "normal",
                                *fl)
            if at is None or here is None:
                return None
            p = min(0.99, max(0.01, at + (p - here)))
        except Exception:                                       # noqa: BLE001
            return None
    return p if r["side"] == "Over" else 1 - p


# the board's own record: keep what the DEFAULT board shows (Nov 30: it kept whatever this visitor's toggles showed --
# one book only, a 1% edge -- so the record mixed boards), with the model's chance so agree / disagree can be graded
try:
    _ls = _last_saved()                                         # Nov 29: at most every 5 minutes (was every visit)
    if now.timestamp() - _ls.get(SK, 0) > 300:
        _keep = [r for r in EV.find(offers, SK, names, exclude=EV.EXCHANGES + EV.OFFSHORE) if not _started(r)]
        EV.record_new(date_str, [dict(r, model=_model(r)) for r in _keep], now.isoformat())
        _ls[SK] = now.timestamp()
except Exception:                                               # noqa: BLE001
    pass


def _check(r) -> str:
    """Nov 30 (pro-desk audit): a stale price, or the model reading the bet clearly worse than the market."""
    out = []
    if r["stale"]:
        out.append("⚠ Price may be stale")
    if EV.model_disagrees(_model(r), r["fair"]):
        out.append("⚠️ Model disagrees")
    return " · ".join(out)


def _kick(r) -> str:
    try:
        import todays_best as _TBk
        return C.kickoff_label(_TBk.listed(datetime.fromisoformat(str(r["kickoff"]).replace("Z", "+00:00")).astimezone(ET)))
    except (TypeError, ValueError, KeyError):
        return ""



# Dec 1 (owner: industry items 1-2): where the sharp books disagree with retail, and two-book arbs / middles
def _market_tools():
    _live = [o for o in offers if not _started({"kickoff": o.get("commence_time")})]
    _bk = BBD.O.book_label
    t1, t2 = st.tabs(["🧠 Sharp vs retail", "🔀 Arbs & middles"])
    with t1:
        sv = EV.sharp_vs_retail(_live, SK, names)
        if not sv:
            st.caption(f"No line where the sharp books sit {EV.SHARP_GAP:.0%}+ away from the retail books right now.")
        else:
            _cl.auto_table(sport=SK, data=pd.DataFrame([{
                "Player": r["player"], "Bet": f"{r['side']} {r['line']:g} {r['market']}",
                "Sharp chance": r["sharp"], "Retail chance": r["retail"], "Gap": r["gap"],
                "Sharp books": ", ".join(_bk(b) for b in r["sharp_books"]),
                "Best retail price": f"{r['best_price']:+.0f} at {_bk(r['best_book'])}",
                "Edge there": r["ev_at_best"], "Game": r["game"],
                "Market": r["market"]} for r in sv[:25]]),          # Dec 4 (owner): the card opens on this bet
                hide_index=True, width="stretch",
                column_order=["Player", "Bet", "Sharp chance", "Retail chance", "Gap", "Sharp books",
                              "Best retail price", "Edge there", "Game"], column_config={
                    "Sharp chance": st.column_config.NumberColumn(format="percent"),
                    "Retail chance": st.column_config.NumberColumn(format="percent"),
                    "Gap": st.column_config.NumberColumn(format="percent"),
                    "Edge there": st.column_config.NumberColumn(format="percent")})
        st.caption("Sharp books = the exchanges (Novig, ProphetX), Pinnacle and FanDuel — where professional money moves "
                   "the number first. A retail book still on the old number is usually the next to move. Edge there = "
                   "the sharp chance at the best retail price.")
    with t2:
        ex = EV.OFFSHORE + EV.EXCHANGES
        ab, md = EV.arbs(_live, exclude=ex), EV.middles(_live, exclude=ex)
        if ab:
            st.markdown("**Arbitrage** — the two sides at two books pay more than they cost")
            _cl.auto_table(sport=SK, data=pd.DataFrame([{
                "Player": r["player"], "Market": names.get(r["market_key"], r["market_key"]), "Line": r["line"],
                "Over": f"{r['over']:+.0f} at {_bk(r['over_book'])}",
                "Under": f"{r['under']:+.0f} at {_bk(r['under_book'])}", "Locked": r["margin"],
                "Game": r["game"]} for r in ab[:20]]), hide_index=True, width="stretch",
                column_config={"Locked": st.column_config.NumberColumn(format="percent")})
        if md:
            st.markdown("**Middles** — Over the low line at one book, Under the high line at another: both win if it "
                        "lands between")
            _cl.auto_table(sport=SK, data=pd.DataFrame([{
                "Player": r["player"], "Market": names.get(r["market_key"], r["market_key"]),
                "Over": f"{r['low']:g} {r['over']:+.0f} at {_bk(r['over_book'])}",
                "Under": f"{r['high']:g} {r['under']:+.0f} at {_bk(r['under_book'])}", "Window": r["window"],
                "Costs if it misses": -r["miss_cost"], "Pays if it hits": r["hit_both"],
                "Game": r["game"]} for r in md[:20]]), hide_index=True, width="stretch",
                column_config={"Costs if it misses": st.column_config.NumberColumn(format="percent"),
                               "Pays if it hits": st.column_config.NumberColumn(format="percent")})
        if not ab and not md:
            st.caption("No arbitrage or cheap middle across the licensed books right now — they come and go in minutes.")
        st.caption("Licensed sportsbooks only. Both prices must still be there when you bet — place the harder side "
                   "first; books limit accounts that arb often. Per $1 on each side.")


try:
    _market_tools()
except Exception:                                               # noqa: BLE001 -- never costs the page
    pass

if not rows:
    st.info("No price beats the market's fair price by that much right now. Edges come and go as books move — "
            "check back, or lower the smallest edge.")
    st.stop()

import log_ui as LU
_cg = LU.coach_grader(date_str)                                 # Nov 29 (owner): My Coach's call on each row


def _coach(r):
    """My Coach judges the MODEL's chance against the price, as on the player card -- never the market's own fair
    chance (that would grade every row here as good by construction)."""
    m = _model(r)
    if m is None:
        return "— no model read"
    return _cg({"sport": SK, "kind": "Prop", "player": r["player"], "market": r["market"], "side": r["side"],
                "line": r["line"], "price": r["price"], "book": r["book"], "chance": m,
                "pick": f"{r['player']} {r['market']} {r['side']} {r['line']:g}"})


import card_links as CL
_open_card = CL.open_player_named(SK)


def _open_row(it):
    """Nov 29 (owner: the row and the card disagreed): the card is told this row's exact bet and coach grade, and
    shows them beside its own grade (his main line at your book)."""
    import time
    import player_card as PCD
    st.session_state[PCD.FROM_ROW_KEY] = {
        "at": time.time(), "player": it["player"], "market": it["market"], "side": it["side"], "line": it["line"],
        "bet": f"{it['side']} {it['line']:g} {it['market']}", "book": BBD.O.book_label(it["book"]),
        "price": it["price"], "model": _model(it), "coach": _coach(it) if _cg else ""}
    _open_card(it)




def _stake(r):
    """Nov 30 (capper item 2): quarter Kelly on the fair chance, at most 1 unit; halved when the model disagrees."""
    import staking as SK
    u = SK.units(r.get("fair"), r.get("price"), cap=1.0)
    if u and EV.model_disagrees(_model(r), r.get("fair")):
        u = round(u / 2 / SK.STEP) * SK.STEP
    return u


@st.fragment(run_every=60)
def _board():
    """Nov 30 (owner: started games stayed on the board until a reload): the table checks the clock every minute and
    drops rows whose game has started, without reloading the page."""
    live = [r for r in rows if not _started(r, datetime.now(pytz.utc))]
    if not live:
        st.info("Every game on this board has started. New edges show up as books post tomorrow's lines.")
        return
    df = pd.DataFrame([{
        # Dec 2 (scrub: on a phone the bet, price and edge sat off the right edge): what to bet first
        "League": SK,                                           # Dec 7 (owner): the league leads, like the other tables
        "Player": r["player"], "Bet": f"{r['side']} {r['line']:g} {r['market']}", "Price": int(r["price"]),
        "Book": BBD.O.book_label(r["book"]), "Edge per $1": r["ev"],
        **({"Coach": _coach(r)} if _cg else {}), "Time": _kick(r), "Game": r["game"],
        "Fair price": r["fair_price"], "Fair chance": r["fair"],
        "Books": r["n_books"], "Model": _model(r), "Stake (u)": _stake(r),
        "Check": _check(r)} for r in live])
    items = [dict(r, Player=r["player"], Market=r["market"], Game=r["game"]) for r in live]
    CL.table(df, "pe_tbl", items, _open_row, hide_index=True, width="stretch",
             caption="Tick the box at the left of a row to open the player card. The card shows this row's exact bet and grade at the top; its "
                     "own grade is his main line at your book's price.", column_config={
                 "Price": st.column_config.NumberColumn(format="%+d"),
                 "Fair price": st.column_config.NumberColumn(format="%+d"),
                 "Fair chance": st.column_config.NumberColumn(format="percent"),
                 "Edge per $1": st.column_config.NumberColumn(format="percent"),
                 "Stake (u)": st.column_config.NumberColumn(format="%.2f", help="Quarter Kelly on the fair chance, "
                                                            "1 unit = 1% of your bankroll, at most 1 unit; halved when "
                                                            "the model disagrees"),
                 "Model": st.column_config.NumberColumn(format="percent", help="The model's own chance of this bet at "
                                                        "this row's line (the same chance My Coach grades). Blank: no "
                                                        "model read on this player's market.")})


_board()
_log_box([r for r in rows if not _started(r, datetime.now(pytz.utc))], lambda r: SK, "pe_log")  # outside the
# fragment, so the minute refresh never reshuffles the rows under a half-filled choice
st.caption(f"Fair chance = the no-vig chance from the other books at the same line (at least {EV.MIN_BOOKS}), the "
           "exchanges (Novig, ProphetX) counted double and FanDuel 1.5x. Edge = fair chance × the price's payout − 1. "
           f"**⚠️ Model disagrees**: the model's own chance is {EV.DISAGREE:.0%}+ below the fair chance — two reads "
           "pulling apart, so size down or pass. "
           "These are price edges, not predictions: they win by being paid more than the market says the bet is "
           "worth, over many bets. Lines move fast — check the price before you bet.")
