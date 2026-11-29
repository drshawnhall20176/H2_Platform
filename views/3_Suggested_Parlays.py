"""
Suggested Parlays — ready-made parlay options for people who don't want to comb through the
graded board themselves, built directly from the model's own top graded plays.

Seven tiers by risk (Safer/Steady/Balanced/Bold/Longshot/Aggressive/Max, 2 through 8 legs), all
sharing the SAME real objective — ranked by real probability of hitting, not a market-typical-
relative edge and not payout size. Risk still genuinely increases from Safer through Max, but
because more real, validated legs are being compounded together, not because any individual leg
was deliberately chosen for being unlikely to hit. Balanced and up require progressively
stricter grade floors ("B" for Balanced, "C" for the rest — a wider floor for the larger tiers
since they draw from whatever real candidates the smaller tiers haven't already claimed). No
leg, and no player, ever appears in more than one tier. Two earlier versions of this feature
(cumulative tiers, then non-overlapping
slices of one ranking) both got real feedback that led here — see
grading.build_suggested_parlays' own docstring for the full history and reasoning.

THE CORE SAFEGUARD, NOT AN AFTERTHOUGHT: a parlay's combined probability is only honestly the
product of each leg's own probability if the legs are independent. Two legs on the same player
almost never are (a home run leg and a total-bases leg on the same hitter are so tightly coupled
that treating them as independent would badly overstate how safe the combination looks). Every
parlay here draws from grading.build_parlay_leg_pool, which never puts two legs on the same
player into one parlay, and caps how many legs come from one game or one market — see that
function's own docstring for the full reasoning. This matters MORE here, not less: this page
exists specifically for people who don't want to dig into why a number is what it is, so the
number itself has to be honest on its own.

Works across every sport on this platform from day one — grading.py's parlay logic is genuinely
sport-agnostic, the same as the rest of grading.py.
"""

import streamlit as st
import styling  # installs theme-proof .theme_gradient (readable in light + dark)
import components as C
from datetime import datetime
import pytz

import sports
import best_bets_data as BBD
import grading
import quick_log
from streamlit_page_cache import compute_once, invalidate_page

game_dt, slot_of, SLOT_ORDER = sports.game_dt, sports.slot_of, sports.SLOT_ORDER   # shared with
                                                                                   # Graded Picks
                                                                                   # and every
                                                                                   # Matchup Lab
                                                                                   # variant

_active = sports.active()
E, P = _active.engine, _active.projections

C.base_css()
C.page_header("🎫", "Suggested Parlays",
             f"A few ready-made parlay options built from tonight's graded board — no digging "
             f"required — {_active.icon} {_active.label}")
st.page_link("views/4_Speculative_Basket.py", label="Prefer independent positions over a chained parlay? See Speculative Basket →",
            icon="🧺")

if not sports.require_live_engine("Suggested Parlays"):
    st.stop()

eastern = pytz.timezone("US/Eastern")


# --- controls ---------------------------------------------------------------
if _active.key == "MLB":
    c1, c2 = st.columns([2, 1])
    with c1: target = st.date_input("Slate date", datetime.now())
    date_str = target.strftime("%Y-%m-%d")
    with c2: preferred_book = BBD.render_book_selector(key_prefix="suggested_parlays", date_str=date_str)
    venue_split, time_split = BBD.render_split_selector(key_prefix="suggested_parlays")
    with st.spinner("Building parlay options..."):
        plays, meta, rows, available_books = BBD.load_mlb_graded_picks_board(
            date_str, E.FIP_CONSTANT_DEFAULT, preferred_book, venue_split, time_split)
    BBD.ensure_mlb_offers_session_state(date_str, BBD.get_odds_api_key(), preferred_book)
    plays = BBD.filter_by_split_situation(plays, venue_split, time_split)
    ss_key = f"_available_books_{date_str}"
    if st.session_state.get(ss_key) != available_books:
        st.session_state[ss_key] = available_books
        st.rerun()
else:
    # UFC and other outcome-based sports have no projections pipeline -- redirect immediately
    # before any loader is called, to avoid AttributeError on sport.projections.
    if not _active.has_projections:
        st.info("🥊 This page doesn't apply to UFC — fights are outcome-based, not "
                "counting-stat-based. Head to **UFC Fight Card** in the sidebar for "
                "tonight's bouts, moneyline odds, method of victory lines, and fight "
                "duration props.")
        st.stop()
    target = st.date_input("Slate date", datetime.now(eastern))
    date_str = target.strftime("%Y-%m-%d")
    C.season_notice(_active.key, date_str)   # NBA preseason / early-season data warning (no-op otherwise)
    # No book-selector widget of its own on this real branch -- reads whichever real book was
    # last chosen on a page that does (Best Bets, etc.), same real pattern Command Center's own
    # _board_generic already uses.
    preferred_book = st.session_state.get(f"_preferred_book_{_active.key.lower()}", BBD.O.DEFAULT_BOOK)
    with st.spinner("Building parlay options..."):
        try:
            plays, meta, _books = BBD.load_generic_best_bets_board(_active.key, date_str, preferred_book)
        except Exception:
            st.warning(f"No slate data available for {_active.label} on {date_str}. "
                      "Normal during off-season. Try a date when games are scheduled.")
            st.stop()

if not plays:
    if not _active.has_projections:
        st.info("🥊 This page doesn't apply to UFC — head to **UFC Fight Card** in the sidebar.")
    else:
        st.info(
            f"No {_active.label} games found for {date_str}. "
            "Try a different date, hit Refresh, or switch sports in the selector above.",
            icon="📅")
    st.stop()

# Exclude plays from a game that's already started or finished -- added directly on request
# (prepping for a 1:40 game while an earlier game was already underway). A suggested parlay leg
# on a game already in progress isn't a real, actionable suggestion; the book itself has usually
# already pulled that game's pre-game props by first pitch/kickoff. Deliberately sport-agnostic
# and placed here, after both the MLB and generic loading paths above, so it applies uniformly
# and starts working automatically for any other sport the moment GameDate is wired into its own
# build_best_bets too -- currently MLB only, a real, honest limitation, not silently pretended
# otherwise. has_started's own None case (an unknown/malformed game date) is deliberately NEVER
# filtered out here -- "can't tell" isn't the same as "already started," and dropping a real,
# valid play over a missing timestamp would be its own new bug.
_n_before_start_filter = len(plays)
plays = [pl for pl in plays if sports.has_started(pl.get("GameDate")) is not True]
_n_started_removed = _n_before_start_filter - len(plays)
if _n_started_removed > 0:
    st.caption(f"⏱️ {_n_started_removed} play(s) removed — their game has already started or "
              "finished.")
if not plays:
    st.info("Every play on tonight's board is from a game that's already started or finished. "
           "Check back once new games are on the board.")
    st.stop()

# --- time slot + game filter --------------------------------------------------
# The same shared helpers (game_dt/slot_of/SLOT_ORDER) Best Bets, every Matchup Lab variant, and
# Graded Picks already use -- added directly on request, to match Matchup Lab's own filtering
# here too. A REAL, DELIBERATE REVERSAL of an earlier decision, not an oversight: an earlier
# version of this page deliberately omitted this filter, reasoned that narrowing to one game
# would usually make it impossible to fill the bigger tiers. That's still true and still honest
# -- build_suggested_parlays already skips a tier it can't fill rather than padding it, so a
# narrow slot/game selection will naturally produce fewer or smaller tiers, not broken ones.
plays, meta = C.scope_plays(_active.key, _active.label, plays, meta, date_str)
if not plays:
    st.info("No plays for the games in this view — switch Games shown to This week, or pick another date.")
    st.stop()
for m in meta:
    m["_slot"] = slot_of(game_dt(m.get("game_date")))
slots_present = sorted({m["_slot"] for m in meta}, key=lambda s: SLOT_ORDER.get(s, 9))

c_slot, c_game = st.columns(2)
with c_slot:
    slot_pick = st.selectbox("Time slot", ["All slate"] + slots_present)
slot_meta = meta if slot_pick == "All slate" else [m for m in meta if m["_slot"] == slot_pick]

if not slot_meta:
    st.info(f"No games in the {slot_pick} slot — try a different time slot or \"All slate\".")
    st.stop()

game_date_by_label = {m["label"]: m.get("game_date") for m in slot_meta}
games_present = sorted(game_date_by_label, key=lambda g: game_date_by_label[g] or "~")


def _game_label_fmt(g: str) -> str:
    dt = game_dt(game_date_by_label.get(g))   # already Eastern-localized by game_dt itself
    if dt is None:
        return g
    return f"{C.kickoff_label(dt)} — {g}"


with c_game:
    game_pick = st.selectbox("Game", ["All games in this slot"] + games_present,
                             format_func=lambda g: _game_label_fmt(g) if g != "All games in this slot" else g)

selected_labels = ({m["label"] for m in slot_meta} if game_pick == "All games in this slot"
                   else {game_pick})
plays = [pl for pl in plays if pl.get("Game") in selected_labels]
C.weather_note(_active.key, date_str, sorted(selected_labels))  # Nov 8: kickoff weather (football)

if not plays:
    st.info("No graded plays match the current time slot/game filter — try a different selection.")
    st.stop()

# --- market selection --------------------------------------------------------
# A REAL, DELIBERATE PRODUCT DECISION, not just a nice-to-have filter: an early version of this
# page auto-selected legs purely by conviction, and on a real slate three different real base
# stealers' Stolen Bases legs alone filled the Safer tier before any other market appeared —
# mathematically defensible (Stolen Bases genuinely is a more skewed market than Home Runs, so an
# elite burner's conviction ratio can legitimately run higher than an elite slugger's for a
# similar raw probability), but it read as far less realistic than what a person would actually
# build themselves. Rather than Claude unilaterally re-tuning the model's own reference
# probabilities to "fix" a skew that isn't actually wrong, the honest fix is letting a person
# choose what they want to see — the same principle behind grading.build_parlay_leg_pool's own
# max_per_market default (also tightened from 3 to 2 for the same real reason).
markets_present = sorted({pl.get("Market") for pl in plays if pl.get("Market")})
# A real, deliberate curation for credibility, not an arbitrary trim: _active.default_markets
# (set for MLB specifically -- see sports.py's own comment for the full reasoning) excludes the
# rare-event markets (Stolen Bases, HR, Doubles, Triples, Singles) that were the real drivers of
# combined parlay odds running into the millions. Intersected with markets_present so a market
# that's curated-in but genuinely absent from tonight's board never appears as a phantom
# default. None (any sport without a curation yet) falls back to every market on the board,
# unchanged from the original behavior.
_default_markets = (_active.default_markets or markets_present)
markets_present = C.market_group_filter(markets_present, key="sp_market_unit")   # Nov 1: football Offense/Defense/ST
_default_selected = [m for m in _default_markets if m in markets_present] or markets_present
selected_markets = st.multiselect("Markets to include", options=markets_present,
                                  default=_default_selected)
_side_pick = C.side_filter(plays, key="sp_side_filter")
if not selected_markets:
    st.info("Select at least one market above to see parlay suggestions.")
    st.stop()
plays = [pl for pl in plays if pl.get("Market") in selected_markets and C.side_ok(pl, _side_pick)]

# --- min probability floor ----------------------------------------------------
# A separate, ABSOLUTE floor from every tier's own grading floor below -- added directly on
# request, same shared helper Best Bets/Graded Picks/Speculative Basket all use. Applied to the
# ELIGIBLE POOL here, before either parlay mode builds from it, so it narrows what every tier
# (and Game Coverage) can even draw from, not just what's displayed after the fact. Defaults to
# 0 (no floor) so nobody's existing parlays change unless they actively set one.
min_prob_pct = st.slider("Min probability %", 0, 100, 0, 5,
                         help="Raw ModelProb floor on which legs are even eligible for a parlay "
                             "-- 0 means no floor. Independent of each tier's own real grading "
                             "floor (Bold/Longshot's \"C\" minimum, etc.).")
plays = grading.filter_min_probability(plays, min_prob_pct / 100.0)

if not plays:
    st.info("No plays clear the current min probability floor — try lowering it.")
    st.stop()

# ADDED DIRECTLY ON REQUEST, the same real fix already wired into Best Bets and Graded Picks --
# see either page's own comment for the full reasoning. Per-leg here (not a per-game banner like
# Graded Picks), matching this page's own real structure: a parlay's own legs can span several
# real, different games at once, so a per-leg marker next to each leg's own Team is the natural
# fit, the same way TeamTrend already appears there.
_show_blowout_risk = False
_spreads: dict = {}
if hasattr(P, "blowout_risk_tag"):
    _show_blowout_risk = st.checkbox(
        "⚠️ Show blowout risk (uses live odds API quota)", key=f"{_active.key.lower()}_sp_blowout",
        help="Fetches tonight's real, live point spreads and flags each leg's own team as "
            "elevated blowout risk when that game looks lopsided -- the real, structural reason "
            "stars can see reduced minutes and props can fail even on a genuinely good read. A "
            "real, separate signal, never folded into any grade above.")
    if _show_blowout_risk:
        import basketball_shared_cache as BSC
        _spreads, _spreads_info = BSC.load_team_spreads_cached(_active.key, date_str, BBD.get_odds_api_key())

# --- parlay mode: Suggested tiers vs Game Coverage parlay ---------------------------------
# Added directly on request, after the same real gap Speculative Basket's own Game Coverage
# mode was built to answer: even Suggested Parlays' own "safety"-objective tiers (Safer/Steady)
# still require clearing conviction_to_grade's real edge floor, and a real, reported strategy
# (one safe pick per game) mostly doesn't clear it -- Total Hits' own reference (0.65) is already
# high, so a real, good 65-77% pick barely beats "typical." Chained here (unlike Speculative
# Basket's independent positions) since this page's whole point is a single, combined, all-must-
# hit ticket -- and it's SAFE to chain this way: build_game_coverage_picks already guarantees at
# most one leg per game, so every leg comes from a genuinely different game, the same level of
# independence every other tier on this page already accepts.
mode = st.radio("Parlay mode", ["Suggested tiers (5 objectives)", "Game Coverage parlay (one safest pick per game)"],
                horizontal=True,
                help="Suggested tiers: the original 5-tier behavior (Safer/Steady/Balanced/Bold/"
                    "Longshot), each with its own objective, among plays that already clear a "
                    "real edge floor. Game Coverage parlay: one safest pick per game, chained "
                    "into a single ticket -- no edge floor, since the point is covering every "
                    "game, not finding the biggest edge.")

if mode == "Game Coverage parlay (one safest pick per game)":
    c_mkt, c_side = st.columns(2)
    sorted_markets = sorted(selected_markets)
    default_idx = sorted_markets.index("Batter Total Hits") if "Batter Total Hits" in sorted_markets else 0
    with c_mkt:
        coverage_market = st.selectbox("Market", options=sorted_markets, index=default_idx)
    with c_side:
        coverage_side = st.selectbox("Side", options=["Over", "Under"])
    parlays = [grading.build_game_coverage_parlay(plays, market=coverage_market, side=coverage_side)]
    if not parlays[0]["legs"]:
        st.info(f"No {coverage_market} {coverage_side} play found for any game in the current "
                f"filter — try a different market/side, or check back closer to first pitch.")
        st.stop()
    st.caption(f"One pick per game, chained into a single parlay — the highest-probability "
              f"{coverage_market} {coverage_side} play in each game currently in view. No edge "
              f"floor: some legs may show \"No edge floor\" instead of a letter grade, which is "
              f"expected — it means that specific leg doesn't carry validated edge over what's "
              f"typical for this market, even though it's still the safest real option in that "
              f"game.")
else:
    parlays = grading.build_suggested_parlays(plays)

    if not parlays:
        st.info("Not enough diverse graded plays match the selected markets to safely build a "
                "parlay — try including more markets, or check back closer to first pitch.")
        st.stop()

st.info(
    "⚠️ **Parlays are high-variance, even when every leg looks good.** A 60% chance on each of "
    "6 legs is still only about a 5% chance of hitting all six — the odds below reflect that "
    "real math, not a guarantee. Combined odds assume each leg is independent; legs here never "
    "share a player (the single biggest way that assumption breaks), but two legs from the same "
    "game can still carry some real, smaller correlation the math below doesn't fully capture.\n\n"
    "📊 **What \"Fair\" means, per leg**: when marked 📊, it's a real captured sportsbook price "
    "for that specific leg — the number a book is actually offering right now. Without the "
    "marker, it's the model's own break-even estimate, not a real price. A big negative number "
    "(like -480) means the model thinks this is VERY likely to happen, which is exactly why it "
    "can still earn a high grade — it's not a bad price, it's the model saying it's confident.\n\n"
    "**Combined Fair Odds** (the parlay-level number) is ALWAYS the model's own theoretical "
    "figure, even when every individual leg has a real price — a real sportsbook's own parlay "
    "price isn't just those real prices multiplied together (books apply their own correlation "
    "and parlay-specific vig on top), so there's no honest way to call a combined number "
    "\"real.\" Compare it to what your actual book quotes for the same combination to see if "
    "there's real value."
)

GRADE_COLOR = {"A": "#16783c", "B": "#2e7d32", "C": "#b8860b", "D": "#6b7280"}
TIER_ICON = {"Safer": "🟢", "Steady": "🔵", "Balanced": "🟡", "Bold": "🟠", "Longshot": "🔴",
            "Aggressive": "🔥", "Max": "💥", "Game Coverage": "🗺️"}


def _grade_badge(grade) -> str:
    # Handles None honestly, not by hiding it -- a Game Coverage pick with no real edge over
    # typical still gets shown (it's still the safest option in that game), just labeled as
    # such rather than crashing. Same fix already applied to Speculative Basket.
    if grade is None:
        return ("<span style='background:#374151;color:#d1d5db;padding:1px 8px;border-radius:6px;"
               "font-weight:700;font-size:0.85em;'>No edge floor</span>")
    color = GRADE_COLOR.get(grade["letter"], "#6b7280")
    return (f"<span style='background:{color};color:white;padding:1px 8px;border-radius:6px;"
           f"font-weight:700;font-size:0.85em;'>{grade['letter']}</span>")


# Nov 29 (owner: My Coach's grade on every table): the coach's call on each pick as a single (owner build)
try:
    import log_ui as _LUg
    import player_card as _PCg
    _cg_fn = _LUg.coach_grader(date_str)
except Exception:                                               # noqa: BLE001
    _cg_fn = None


def _coach_of(p):
    if not _cg_fn:
        return ""
    try:
        return _cg_fn(_PCg.log_item(p, _active.key))
    except Exception:                                           # noqa: BLE001
        return ""


for parlay in parlays:
    icon = TIER_ICON.get(parlay["tier"], "🎫")
    legs = parlay["legs"]

    # Count projected (unconfirmed) legs -- the void risk number shown at the parlay level.
    # Black_Hammer had 2 of 8 legs voided yesterday, cutting a large payout to $10. A single
    # parlay-level warning is far more visible than per-leg captions that are easy to scroll past.
    n_projected = sum(1 for leg in legs if leg.get("Lineup") == "Projected")
    n_confirmed = sum(1 for leg in legs if leg.get("Lineup") == "Confirmed")
    n_unknown = len(legs) - n_projected - n_confirmed

    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        with c1:
            st.markdown(f"### {icon} {parlay['tier']} — {parlay['size']}-leg parlay")
        with c2:
            fair = parlay["combined_fair_american"]
            # A real, reported problem, not a cosmetic one: chaining several already-longshot
            # legs (each individually a real, validated pick -- that part isn't the issue) can
            # compound into combined odds in the MILLIONS, a number no real sportsbook has ever
            # posted for a parlay and never will -- books cap maximum payouts well below where
            # this math runs unchecked. Showing that raw number as "Combined Fair Odds" doesn't
            # read as an honest theoretical calculation, it reads as the tool being broken --
            # and on a page whose whole premise is producing real, usable numbers for real
            # money, that's a genuine credibility problem, not just an eyesore.
            MAX_DISPLAYABLE_FAIR_ODDS = 50_000   # real sportsbooks generally don't post parlay
            # prices anywhere near this size either -- this is already a generous ceiling, not a
            # narrow one. Past it, the honest thing to show isn't a bigger number, it's that no
            # real market equivalent exists.
            if fair is None:
                st.metric("Combined Fair Odds", "—")
            elif abs(fair) > MAX_DISPLAYABLE_FAIR_ODDS:
                st.metric("Combined Fair Odds", "Off the board")
            else:
                st.metric("Combined Fair Odds", f"{fair:+,d}")
        prob = parlay["combined_prob"]
        # Same real problem, one level down: "0.0%" for a genuinely tiny-but-real probability
        # reads as "impossible," a different and false claim from "technically possible, but
        # vanishingly unlikely." Enough precision to show what's actually true, without turning
        # into an unreadable string of decimal places for the common (non-tiny) case.
        if prob is None:
            prob_str = "—"
        elif prob >= 0.001:
            prob_str = f"{prob:.1%}"
        elif prob > 0:
            prob_str = f"{prob:.4%}"
        else:
            prob_str = "0%"
        st.caption(f"Model's combined win probability: {prob_str} "
                  f"(assuming independent legs — see the note above)")
        if fair is not None and abs(fair) > MAX_DISPLAYABLE_FAIR_ODDS:
            st.caption(f"⚠️ **\"Off the board\"** means the real math (every leg's own probability "
                      f"multiplied together) produces combined odds beyond {MAX_DISPLAYABLE_FAIR_ODDS:+,d} "
                      f"— no real sportsbook prices a parlay anywhere near that size, they cap "
                      f"maximum payouts well before this point. Every individual leg above is "
                      f"still a real, validated pick; chaining this many longshot-leaning legs "
                      f"together is just genuinely, mathematically close to impossible as a "
                      f"single combined bet — {prob_str} is the honest real number to weigh, not "
                      f"a price to compare against a book.")

        # Void risk banner -- shown prominently ABOVE the legs list so it's impossible to miss.
        # A projected leg isn't a bad pick -- it just means the lineup hasn't posted yet and
        # the player could be scratched, turning a potential 8x win into a reduced payout.
        if n_projected > 0:
            void_pct = n_projected / len(legs)
            if void_pct >= 0.5:
                risk_level = "🔴 HIGH"
            elif void_pct >= 0.25:
                risk_level = "🟡 MODERATE"
            else:
                risk_level = "⚪ LOW"
            st.warning(
                f"**Void risk {risk_level}** — {n_projected} of {len(legs)} legs "
                f"{'is' if n_projected == 1 else 'are'} on unconfirmed lineups (🟡). "
                f"If scratched before first pitch, those legs void and your payout recalculates "
                f"on the remaining {len(legs) - n_projected} legs. "
                f"{'Check lineups closer to first pitch before locking this in.' if n_projected >= 2 else 'Confirm before locking in.'}"
            )

        # Ranking, added directly on request: multiple legs can share the same letter grade
        # while still having meaningfully different real probabilities behind them. Ranked by
        # ModelProb (real probability of hitting), not rank_value/letter grade -- this page is
        # explicitly framed around "which of these is more likely to actually hit," a different
        # question than "which has the better edge relative to typical," so the ranking follows
        # the question this page actually answers, not Graded Picks' own letter-grade framing.
        grading.rank_flat_plays(parlay["legs"], key="ModelProb")

        try:                                                    # Nov 29 (owner): My Coach's grade on the ticket
            if _cg_fn:
                import betlog as _Bp
                import coach as _COp
                _its = [it for it in (_PCg.log_item(l, _active.key) for l in parlay["legs"]) if it]
                if _its:
                    _ck = _COp.ticket_check(_its, "Parlay", 0.0, 10.0, None, _LUg._bets_for_coach(), date_str,
                                            tag_records_for=_LUg._tag_records)
                    st.markdown(f"🧑‍🏫 **Coach: {_ck.get('grade') or '—'}** — {_ck.get('headline') or ''}")
        except Exception:                                       # noqa: BLE001
            pass
        for leg in parlay["legs"]:
            grade_html = _grade_badge(leg["_grade"])
            leg_fair_str = (f"📊 {leg['RealPrice']:+.0f}" if leg.get("PriceSource") == "book"
                                                            and leg.get("RealPrice") is not None
                           else f"{leg['Fair']:+.0f}" if leg.get("Fair") is not None else "—")
            lineup = leg.get("Lineup")
            lineup_icon = "🟡 " if lineup == "Projected" else ("🟢 " if lineup == "Confirmed" else "")
            rank_prefix = f"**#{leg['_rank']}** · " if leg.get("_rank") else ""
            _team_trend = leg.get("TeamTrend")
            _trend_str = f" {_team_trend}" if _team_trend and _team_trend != "➡️ Steady" else ""
            _blowout_str = ""
            if _show_blowout_risk:
                _risk = BSC.blowout_risk_for_team(leg.get("Team"), _spreads, P)
                _blowout_str = " ⚠️" if _risk == "⚠️ Blowout risk" else ""
            st.markdown(
                f"{rank_prefix}{grade_html} {lineup_icon}**{leg['Player']}** ({leg['Team']}{_trend_str}{_blowout_str}) — {leg['Market']} "
                f"{leg['Side']} {leg['Line']:g} · Fair odds {leg_fair_str}"
                + (f" · 🧑‍🏫 Coach **{_coach_of(leg)}**" if _coach_of(leg) not in ("", "—") else ""),
                unsafe_allow_html=True,
            )
            # The opposing starter's real name/ERA, straight from the same play dict, added
            # directly on request -- so the actual matchup being faced is visible right here,
            # without needing to separately cross-reference Pitching Lab to check whether the
            # model's read on that pitcher matches who's actually expected to start.
            opp_name, opp_era = leg.get("Opp"), leg.get("OppERA")
            opp_str = f" · vs {opp_name} ({opp_era:.2f} ERA)" if opp_name and opp_era is not None else ""
            st.caption(f"{leg.get('Game', '')}{opp_str} · {leg.get('Why', '')}")
            if lineup == "Projected":
                # A REAL, confirmed reason this matters, not a routine caveat: this platform's
                # own lineup source falls back to a team's full active roster when the actual
                # posted batting order for THIS specific game isn't available yet -- a real,
                # confirmed doubleheader case showed a player still appearing here despite
                # reportedly being questionable for that specific game, since he was still on
                # the active roster even though he may not have been in that game's own lineup.
                st.caption("🟡 Lineup not yet confirmed for this game — a player shown here "
                          "could still be scratched before first pitch.")

        # Quick-log widget, added directly on request: during a real, narrow pick-making
        # window, having to separately re-enter a pick into Bet Log is real friction that gets
        # skipped in favor of just making the pick. Owner-only (quick_log itself enforces this),
        # keyed per tier so each tier's own multiselect/button don't collide with another tier's.
        _real_offers = st.session_state.get(f"_real_offers_{_active.key}_{date_str}") or []
        quick_log.render_quick_log(parlay["legs"], date_str, _active.key,
                                   key_prefix=f"parlays_{parlay['tier']}",
                                   is_parlay=True,
                                   parlay_tier=parlay["tier"],
                                   offers=_real_offers)
