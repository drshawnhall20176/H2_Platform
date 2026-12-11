"""
page_guides.py -- one "How to read this page" fold under every page's header (Nov 29, grades plan 4).

The page-by-page grading found most pages explain themselves only in long captions, and the few with a guide each did it
differently. Every page that uses components.page_header now gets the same collapsed fold right under its title, with
three short lines: what the page is for, how to read it, and what to do with it.

The guide is picked by the page file's number (views/39_Analyst_Desk.py -> "39"), read from the caller of page_header,
so no page has to opt in. Pages that already carry their own full guide (My Coach, Position Matchups, Test list, NCAAF
Game Lab) are left out so there is never two. Wording stays plain and never names a page (the customer build renames
some pages).
"""
from __future__ import annotations

import os
import re
from typing import Dict, Optional, Tuple

# lead number -> (what it's for, how to read it, what to do with it)
GUIDES: Dict[str, Tuple[str, str, str]] = {
    "0": ("The one-screen overview of the whole model: how it prices, sizes and keeps itself honest.",
          "Proof panels fill in only from real logged results; an empty panel means there isn't enough record yet, not a "
          "bad record.",
          "Use it to explain the platform to someone new, then go to the day's picks."),
    "1": ("The model's strongest leans across the whole slate, with the reasons behind each.",
          "Chance is the model's estimate the pick hits; Edge compares it with the book's price. The Use tag says how "
          "the tested rules would play it (single, parlay leg, or ⚪ No edge).",
          "Start with the plays tagged for singles, check the reason, then open the player card before you bet."),
    "2": ("Every game on the slate, graded, so no game gets lost behind the two or three busiest matchups.",
          "Games are sorted by their best play. Inside each game, plays run strongest first, with the same Chance, "
          "Edge and Use columns as the main board.",
          "Pick the game you care about and read down its list; skip anything marked ⚪ No edge."),
    "3": ("Ready-made parlays built from the model's top graded plays, from safer two-leg tickets to long shots.",
          "Each tier shows the ticket's combined chance of hitting and what it pays. More legs means a lower chance, "
          "even when every leg looks strong.",
          "Choose the tier that matches the risk you want, and keep parlay stakes smaller than singles."),
    "4": ("Several small, independent long-shot positions, sized like a trader would size speculative buys.",
          "Each position wins or loses on its own; the basket's range shows how many usually land on a normal night.",
          "Stake each position small and expect most to miss: the point is that one or two hits cover the rest."),
    "5": ("Which side of each baseball game has the fresher bullpen tonight.",
          "Workload over the last few days is turned into a freshness read for each pen; the gap between the two sides "
          "is what matters.",
          "Use it as a check on a moneyline before you bet it, not as a pick by itself."),
    "6": ("Each baseball game's key signals side by side, plus injuries.",
          "Each signal says which side it favors; the summary only leans a side when several independent signals agree.",
          "Use it to sanity-check a game-level bet and to spot games worth a closer look."),
    "7": ("Starting pitchers: who is due to regress, and what each projects against tonight's lineup.",
          "ERA well above FIP points to better days ahead, and well below points to worse. Projections are adjusted for "
          "how often the opposing lineup strikes out and walks.",
          "Compare a starter's projected strikeouts or outs with the posted line."),
    "8": ("Every projected hitter on the slate ranked for a home run tonight.",
          "Rankings blend the hitter's power, the pitcher he faces and the handedness matchup. The badge says whether "
          "the lineup is confirmed or projected.",
          "Wait for confirmed lineups before betting a home run prop."),
    "9": ("One pitcher's arsenal against one hitter's weak spots, pitch type by pitch type.",
          "Green marks a pitch the hitter struggles with; the more the pitcher throws it, the more it matters.",
          "Use it to back or fade a hitter's prop in a single matchup."),
    "10": ("Basketball players whose form and matchup line up tonight, ranked slate-wide.",
           "Each row shows the player's recent average, how much the opponent allows at that stat, and the adjusted "
           "projection against the line.",
           "Look for a projection clearly past the line with a soft opponent, then check minutes and injuries."),
    "11": ("One basketball player against one opponent: recent form, head-to-head this season, and the defense's trend.",
           "The trend chart shows recent games against the line; the defense read says whether the opponent has been "
           "getting looser or tighter lately.",
           "Use it to confirm or talk yourself out of a single prop."),
    "12": ("One football player against one opponent: recent form, head-to-head, and the defense's recent trend.",
           "The chart shows each recent game against the line; the defense read compares the last few weeks with the "
           "season.",
           "Use it before betting a single player prop, and check the injury report it shows."),
    "13": ("Who is most likely to score a touchdown this week.",
           "The chance is shrunk toward the position's normal rate so a lucky few weeks don't overstate it. Fair odds "
           "are what that chance would pay with no house edge.",
           "Bet only when the book's price is longer than the fair odds shown."),
    "14": ("Quarterbacks: passing-yard projections for this matchup, and who is due for touchdown or interception "
           "regression.",
           "Projections scale each quarterback's recent form by how much this defense allows. A touchdown-to-"
           "interception ratio far from his normal tends to come back.",
           "Compare the projection with the posted passing-yards line."),
    "15": ("Every prop priced by the model, and, once odds are fetched, ranked by value at the book's own line.",
           "Model board: chance and fair price with no odds needed. Live edges: EV% after the book's margin is "
           "removed.",
           "Fetch odds only when you're ready to bet (it uses credits), then work down the EV% list."),
    "16": ("How the model's board held up against what actually happened on an earlier day.",
           "Hits and misses are graded against the pre-game chance, and you can see where the players who produced were "
           "ranked.",
           "Use it to judge the model over many days, not to chase a single surprise."),
    "17": ("The model's real bets and its own recommendations from last night, by market.",
           "Real bets and the model's recommendations are kept apart on purpose; each chart shows hits against misses.",
           "Use it to show the record, and keep in mind how few bets a small sample holds."),
    "18": ("Your betting ledger: log bets, record closing lines, settle results and see what works.",
           "ROI is profit per dollar staked. CLV says whether you beat the closing line, the best early sign of an edge. "
           "The calibration chart checks whether 60% picks hit about 60% of the time.",
           "Log every bet as you place it; the coach check at the top tells you where you stand for the day."),
    "19": ("The proof page: closing-line value, results by market, calibration and graded picks.",
           "Every number comes straight from logged bets. Markets with few bets have wide ranges.",
           "Lean into the markets that hold up over a real sample, and cut the ones that don't."),
    "20": ("Is everything the day's picks depend on fresh right now?",
           "🟢 fresh, 🟡 late, 🔴 missing or failing, each with when it last ran.",
           "Anything red or yellow: check it before trusting the day's picks."),
    "21": ("Selections worth talking about on a show or in Discord, with the reasoning behind each.",
           "Conviction ranks by how far the model is from a typical line; Live value ranks by real value against live "
           "prices.",
           "Pick a few that tell a story, and present them as interesting, not as locks."),
    "22": ("A full show rundown, built fresh each day.",
           "Segments run in order: yesterday's results, the slate, top selections, sleepers and fades, a teaching "
           "segment and the game plan.",
           "Copy the rundown into your show notes and fill in the prompts."),
    "23": ("Tonight's fights with their odds and the chance each price implies.",
           "Implied chance is what the price says after the house margin; there is no model pick here yet.",
           "Use it to ground community picks in the real price."),
    "24": ("Saved filters that flag matching plays on today's board automatically.",
           "Each named filter lists today's plays that match it; an empty list means nobody fits today.",
           "Build a filter once for an idea you check often, then look here each day."),
    "25": ("Football players whose form and matchup line up this week, ranked slate-wide.",
           "Each row shows recent form, what the opponent allows at that stat, and the adjusted projection against the "
           "line.",
           "Look for a projection clearly past the line against a soft defense, then check the injury report."),
    "26": ("A baseball player's recent games against the line, with venue and time-of-day splits.",
           "Bars above the line are games that cleared it. The splits filter to home or away, day or night.",
           "Use it to see whether a player is trending toward or away from tonight's number."),
    "27": ("A team's runs over the first three or five innings, one game and one side at a time.",
           "The projection is compared with the posted team-total line for that part of the game.",
           "Bet only when the projection clears the line by a real margin."),
    "28": ("The season's schedule for the selected sport, week by week or day by day.",
           "Each game shows its time and teams; tap through to the game card where one exists.",
           "Use it to plan which slates to work on."),
    "29": ("College quarterbacks: passing-yard projections for this matchup, and touchdown-to-interception regression.",
           "Projections scale each quarterback's recent form by how much this defense allows.",
           "Compare the projection with the posted passing-yards line."),
    "30": ("One college football player against one opponent: recent form, head-to-head and the defense's trend.",
           "The chart shows recent games against the line; the defense read compares recent weeks with the season.",
           "Use it to confirm or talk yourself out of a single prop."),
    "31": ("College football players' recent games against the line, every market for their position at once.",
           "Bars above the line are games that cleared it.",
           "Browse by position to spot a trend quickly, then check the matchup."),
    "33": ("Football players' recent games against the line, every market for their position at once.",
           "Bars above the line are games that cleared it.",
           "Browse by position to spot a trend quickly, then check the matchup."),
    "34": ("Football game-level reads: win chance, projected spread and total, and both teams' injury reports.",
           "The model's spread and total are compared with the posted lines; injuries are the league's own report.",
           "Bet a side or total only when the model's number is clearly away from the line."),
    "35": ("College football players whose form and matchup line up this week, ranked slate-wide.",
           "Each row shows recent form, what the opponent allows, and the adjusted projection against the line.",
           "Look for a projection clearly past the line against a soft defense."),
    "36": ("Who is most likely to score a college football touchdown this week.",
           "The chance is shrunk toward the position's normal rate; fair odds are what that chance would pay.",
           "Bet only when the book's price is longer than the fair odds shown."),
    "37": ("Build and pressure-test singles and parlays from one book's real lines, then lock them in.",
           "Suggested tickets come first. Each leg shows its chance and price, and the ticket shows its combined chance "
           "and payout.",
           "Pick the book you'll bet at, build the ticket, and log it from here."),
    "39": ("The day's slate read like a handicapper: angles, hidden gems and a written read on each game.",
           "An angle is one reason a play looks good. A 💎 gem is a play where several independent angles agree. Every "
           "call is locked before kickoff and graded on the public record.",
           "Start with the gems, read the cautions under each, then check the player card."),
    "40": ("The analyst's public track record: every call locked before kickoff and graded afterwards.",
           "Hit rate is compared with the chance the model stated, and each kind of angle has its own record.",
           "Trust the angles with a long, steady record more than the newest ones."),
    "41": ("What the model said at kickoff against the box score, and what the misses point to.",
           "Each graded play shows why it hit or missed; suggested adjustments come from patterns across many plays.",
           "Approve only adjustments backed by a real sample."),
    "42": ("The plan for growing the bankroll in stages: prove, then scale, then go.",
           "Shows which stage the record has earned, the gates still open, and the bankroll path against the plan.",
           "Move up a stage only when the page says the gate is cleared."),
    "43": ("Tennis match model, tracked until its record proves itself.",
           "The model's win chance is compared with the market's no-vig chance, plus total games and handicaps.",
           "Watch the record build; don't bet it until it clears its gate."),
    "44": ("EuroLeague and Australia's NBL game model, tracked until its record proves itself.",
           "The model's margin and total are compared with the consensus lines.",
           "Watch the record build; don't bet it until it clears its gate."),
    "45": ("College basketball spreads, totals and moneylines for every game the books price.",
           "The model's margin and total are compared with the posted lines; tracked picks appear where it clears its "
           "bar.",
           "Treat it as tracking until the record says otherwise."),
    "46": ("Basketball spreads, totals and moneylines for every game the books price.",
           "The model's margin and total are compared with the posted lines; picks appear only where testing found an "
           "edge.",
           "Bet only the flagged picks, and keep stakes small until the record is long."),
    "47": ("Hockey puck lines, totals and moneylines for every game the books price.",
           "The model's margin and total are compared with the posted lines; picks appear only where testing found an "
           "edge.",
           "Bet only the flagged picks, and keep stakes small until the record is long."),
    "48": ("Profit-and-loss statements for any period, from the Bet Log.",
           "Starting balance, winnings and losses, deposits and withdrawals, then the ending balance, with breakdowns "
           "below.",
           "Pick the period, then download the CSV or PDF for your records."),
    "49": ("The evidence an investor would ask for: does the model have an edge, and how sure can anyone be yet?",
           "Every number carries its sample size and a 95% range. A range that crosses zero means it's too early to "
           "tell.",
           "Lead with the results whose range sits clearly above zero."),
    "50": ("Every prop re-read under how the game is likely to play out.",
           "Choose a game script (a blowout either way or a close game) to see which side each prop favors under it.",
           "Use it when you have a strong view on how a game will go."),
    "53": ("Alternate lines (8+ assists, 30+ points ...) where the book's price is longer than the model's honest "
           "chance.",
           "Chance is the model's estimate of the higher line; the price is the book's. Value is how far the price "
           "beats the chance. Most of these miss: that is what long shots are.",
           "Stake small and spread out; tick the rows you play and log them from the box below the table."),
    "54": ("Games in progress: win chance, projected final score and fair live lines.",
           "The fair spread and total are what the score and time left imply; compare them with the books' live lines.",
           "Act only on a clear gap, and remember live lines move fast."),
    "55": ("Soccer match model across the major leagues, tracked until its record proves itself.",
           "The model's read is compared with Pinnacle's fair chance and the best US price.",
           "Watch the record build; don't bet it until it clears its gate."),
    "56": ("How the model's own picks have graded over the last 30 days.",
           "A hit rate is before the price: above 50% isn't a profit on its own. Each pick type shows its record and "
           "return.",
           "Trust the pick types with both a good record and a decent sample."),
    "57": ("The day's picks across every sport in season, each with its pick type's 30-day record.",
           "Each pick shows its chance and its type's recent record; tap a pick for the player or game card.",
           "Start at the top and check the record beside each pick type."),
    "58": ("Every player tool for the selected sport in one place.",
           "Choose a view from the switcher; each one works exactly as its own page does.",
           "Use it to look up a player before you bet."),
    "59": ("The sportsbooks' promotions today, and the tool that plays each one best.",
           "Each promotion lists its rules and the page that helps use it.",
           "Play the promotions that add value to bets you'd make anyway."),
    "61": ("Pick'em app lines with the model's chance at the app's line, and the strongest entries.",
           "A pick needs to clear the app's break-even chance to be worth it. Lines also priced at a sportsbook are "
           "the most trustworthy.",
           "Build your entry from the strongest checked lines, run the coach check, then log it."),
    "62": ("Tonight's softest defense-against-position matchups.",
           "Each defense's allowed-per-game to guards, forwards and centers, ranked across the league, with the players "
           "who line up there.",
           "Use it as context for a pick, not a pick by itself."),
    "63": ("Every alternate line's last-10 hit rate next to the hit rate its price needs.",
           "A rung that hits more often than its break-even has been paying; this is history, not a forecast.",
           "Use it alongside the long-shot picks to see which rungs have held up."),
    "69": ("Which markets have earned a bet, sport by sport: ✅ Play, 👀 Watch or ⛔ Pass, from every pick the boards "
           "showed in the last 45 days.",
           "Record and Return are at the price each pick first showed, one unit each. Beat the close = how often the "
           "line or price moved our way before the game.",
           "Bet the ✅ markets, follow the 👀 ones on paper, skip the ⛔ ones until their record turns."),
    "81": ("Everything only you can do today, found and ranked: bets with the best price at your books, the long-shot "
           "finder's side bets, book housekeeping and calls outside the conductor's rules.",
           "Each item has choices and a default (what happens if you don't answer). Prices are the latest saved at each "
           "book for the same line; side bets are the long-shot finder's best singles and same-game parlays.",
           "Tap a choice and press its button: bets go to your Bet Log at that book and price. Paste capper picks "
           "from Discord to lock them, and copy the members' poll."),
    "90": ("Live math for games the platform has no feed for: projected final, fair live lines and the edge on each bet.",
           "The same in-game model as Live Games: the pre-game spread and total plus the score so far, the rest of the "
           "game at the pre-game rate. It needs the pre-game line -- note it before tip-off.",
           "Type the pre-game line, the score, quarter and clock, then the books' live lines; tick a bet to log it "
           "(tracking, tagged live-calc) and settle it in the Bet Log after the game."),
    "89": ("The CTO's own picks, graded like any bet: tickets, every read, and you over the same stretch.",
           "A CTO pick is a Bet Log ticket or single whose name or notes start with \"CTO\". Tickets count once; "
           "reads count every leg; \"You\" is your other bets since the CTO's first pick.",
           "Log a CTO pick in the Bet Log with a ticket name starting \"CTO\" -- it settles itself."),
    "87": ("Every pick section's record in one table: the total, yesterday's, and a stoplight for each.",
           "One row per place the platform makes picks: the official record, Discord picks, the tested groups, Hot "
           "Tickets, Pocket Plays, the Long-shot finder and the members' Long Shots. One unit a pick at its price.",
           "Check it each morning: green is winning, yellow is even or too few to call, red is losing."),
    "86": ("The official record's picks, checked against each player's recent games: kept, flipped or swapped.",
           "One pick per player. Kept when his recent games back the official pick, flipped when they clearly back the "
           "other side, swapped to another prop the model has at 60%+ that his games also back. Its own graded record.",
           "Use the 📣 picks for slips; check the full record below, winners and losers, before you trust one."),
    "85": ("Every price edge and newly ruled-out player the alert bot found, newest first.",
           "The bot checks every half hour from 11 AM to 2 AM ET; a price edge is a major book paying 4%+ over the other "
           "books' fair price, a ruled-out player one ESPN newly lists out who has props posted.",
           "Pick a day to see what it found. Prices move fast, so check yours before betting."),
    "84": ("A short daily report on the Ravens, Commanders, Capitals and Wizards: last result, next game, the line, "
           "the injury report and the day's headlines.",
           "Facts come from ESPN each morning; the writer adds a take and a byline and publishes it. Every edition is "
           "kept in the archive below.",
           "Pick a date to read an older edition, or download one as text to share."),
    "83": ("Where the soft corners are: every entry point the scout found, graded, ranked by kind, venue and timing.",
           "Every 20 minutes during game windows the scout compares each sportsbook price with the exchanges' and the "
           "other books' no-vig price, and each pick'em line with the sportsbooks' line. Logged as paper, first "
           "sighting only; graded each morning from the box scores.",
           "Look for a ground with a positive ROI over 150+ graded entries: that is the next candidate for the "
           "Official record. Nothing here is a pick."),
    "82": ("The official record: every pick H2 presents as a bet from Dec 2, 11 AM ET, with its profit and ROI.",
           "Each pick is captured the first time it is shown, before its game, at the price and book (or app) shown "
           "then, at a fixed stake (Core 1 u, Value ½ u, pick'em 1 u), and graded from the box score. Pick'em legs "
           "are scored at the price that breaks the app's 3-pick power entry even.",
           "Judge H2 by this page: nothing is removed, re-priced or added after a game starts. The archive below is "
           "what the records said before the baseline."),
    "70": ("The day's decisions in one place: what to publish, pause, keep testing and bet.",
           "Each order says why (its 45-day record and the close). Approve a ⏸ Pause and that market leaves 💰, 🔒 and "
           "the strongest list from today.",
           "With 🤖 Auto-conductor on, the platform makes every call each morning and writes why, with the rule it used — "
           "read the reasons, change any you disagree with, and switch it off when you're ready to decide yourself. "
           "The Experiment log shows what happened after."),
    "79": ("Every pick the tool is suggesting today, with the conductor's call on each: 🟢 Bet, 🟡 Small test, "
           "📝 Paper or ⛔ Skip.",
           "🟢 = on tonight's card or a proven market (full stake). 🟡 = a market still proving itself (half stake). "
           "📝 = a rule still on paper. ⛔ = its market is paused or losing. Each row says why in one line.",
           "Place the 🟢 rows at your book, untick what you skipped, and press Log. The Test list has the full numbers."),
    "80": ("Side bets the bot finds in every player's alt ladder: singles and same-game parlays.",
           "Singles are rungs worth more than their price at the honest chance. Each parlay is built on one or two value "
           "long shots plus the likeliest legs of the same game, and says what price your book must pay to be worth it.",
           "Pocket stakes only (two to five dollars). Log what you play; the record shows singles, parlays and parlays one leg short."),
    "71": ("Every change to the model and its rules, dated.",
           "Pick a change to see the shown picks' record in the 30 days before and after it.",
           "Log your own changes by hand too, so every result has a reason next to it."),
    "72": ("H2's own number on every prop it has a view on, kept the first time a board sees it.",
           "Beat the move = how often the line later moved toward H2's number (50% is a coin).",
           "The biggest gaps are where H2 disagrees most with the book: watch which way they move."),
    "73": ("Cappers scored the way the model is: one unit a pick at their price, and the close.",
           "Picks lock when saved and before the game; the morning job grades them.",
           "Rank by beat-the-close over a real sample before you hand anyone a bigger chair."),
    "74": ("Where tonight's action is stacked: H2's published picks by game, your open tickets, what members played.",
           "A stack is 3+ picks on one game leaning the same way: one game script sinks them together.",
           "Size stacked games down, and tally members' plays from Discord to see what the room follows."),
    "75": ("Your sportsbook accounts: balances, limits and each book's record from your Bet Log.",
           "Usable = not limited, with money in it. Best prices can route to only those books.",
           "Log the day a book limits you, and spread action before it happens."),
    "76": ("What H2 owns that nobody can rebuild, counted, and the files a buyer would ask for.",
           "Timestamped data can't be recreated later; that's what makes it licensable.",
           "Build the shown-picks file before any partner conversation: it's what they audit first."),
    "77": ("Members, usage and unit economics.",
           "Usage is counted by the sites (counts only); the month-by-month numbers are yours.",
           "Enter each month; the cost and revenue per member are worked out for you."),
    "78": ("The responsible-gaming checklist, the members' footer switch and the helpline every page quotes.",
           "Items the site can check are ticked for you; tick the rest when done and note how.",
           "Turn the footer on before any partner or paid launch; have a lawyer review terms and state rules."),
    "68": ("Tonight's pocket plays: small-stake long shots still worth their price on a normal night.",
           "Chance is the honest chance after the long shots' own record; Book says is the price's chance. ✅ Proven "
           "market = long shots there have made money; 🧪 Unproven = a value read in a market that hasn't yet.",
           "A few dollars each, one per player; expect most to miss. Tick the box at the left of a row for his card, and check the price first."),
    "66": ("Every book price that pays more than the market says the bet is worth.",
           "Fair chance is the no-vig chance from the other books at the same line. Edge is what each dollar bet is worth "
           "above that. The model's own chance shows beside it but plays no part in the edge.",
           "Bet the edges at your book while the price is still there, in small, equal stakes; they pay off over many "
           "bets, not each one."),
    "67": ("Ask how a kind of read has done: a market, a side, a chance range, a player.",
           "Hit is how often the reads in your slice won; The model said is the chance it gave them; Return is what "
           "each dollar made at the prices they carried.",
           "Trust slices with hundreds of reads. A small slice you found by trying many filters will often not repeat."),
    "65": ("Every rule's stage, forward record and distance to its next gate.",
           "Stages run 📝 Paper, 🧪 Live test, ✅ Proven; ⏸ Paused and ⛔ Retired rules are off. A rule moves up only "
           "when its forward record clears the gate.",
           "Bet the rules at their earned stage, and watch the ones close to a gate."),
}


def lead_of(path: Optional[str]) -> Optional[str]:
    """'.../views/39_Analyst_Desk.py' -> '39'; anything not under views/ -> None."""
    if not path:
        return None
    parts = os.path.normpath(str(path)).split(os.sep)
    if len(parts) < 2 or parts[-2] != "views":
        return None
    m = re.match(r"(\d+)_", parts[-1])
    return m.group(1) if m else None


def guide_for(path: Optional[str]) -> Optional[Tuple[str, str, str]]:
    return GUIDES.get(lead_of(path) or "")


def markdown(g: Tuple[str, str, str]) -> str:
    what, read, do = g
    return f"**What it's for:** {what}\n\n**How to read it:** {read}\n\n**What to do with it:** {do}"


def show(path: Optional[str]) -> bool:
    """Render the fold for the page at `path`. Never raises; False when the page has no guide."""
    g = guide_for(path)
    if not g:
        return False
    try:
        import streamlit as st
        with st.expander("📖 How to read this page", expanded=False):
            st.markdown(markdown(g))
        return True
    except Exception:                                                   # noqa: BLE001
        return False
