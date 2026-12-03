"""
data_moat.py -- what H2 owns that nobody else has, and the files it could license (Dec 1, owner: industry item 7).

The data companies got big selling access, not bets. H2's proprietary sets grow every day:
  * the line history (every book's prop lines through the day), the pre-game prop snapshots (the model's read of every
    prop), game picks with their open and close, the box-score archive, the shown-picks ledgers (each pick as it was
    first shown, graded, against the close), the Analyst Desk's locked calls and H2's own numbers.
inventory() counts them; the export builders turn the ledgers into the two files a buyer would ask for first.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List

LEDGER_KINDS = (("money", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")), ("strong", ("ALL",)), ("hot", ("ALL",)),
                ("games", ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")))
DESCRIBE = {
    "line_history": "Every sportsbook's prop line and price, captured through the day",
    "prop_snapshots": "The model's pre-game read of every prop: projection, line, chance, price",
    "game_picks": "Game picks with the open and close",
    "results_archive": "Final box scores, saved",
    "daily_reviews": "The morning review of every sport",
    "odds_archive": "Saved odds responses",
}


def inventory() -> List[Dict]:
    """[{"set", "what", "sport", "rows", "first", "last"}]."""
    import line_history as LH
    import model_store as MS
    out = []
    for r in LH.stats():
        out.append({"set": "line_history", "what": DESCRIBE["line_history"], "sport": r["group"], "rows": r["rows"],
                    "first": r["first"], "last": r["last"]})
    for t in ("prop_snapshots", "game_picks", "results_archive", "daily_reviews", "odds_archive"):
        for r in MS.table_stats(t):
            out.append({"set": t, "what": DESCRIBE[t], "sport": r["group"], "rows": r["rows"], "first": r["first"],
                        "last": r["last"]})
    n = MS.settings_count("LEDGER:")
    if n:
        out.append({"set": "shown_ledgers", "what": "Each pick as first shown, graded, against the close (by slate)",
                    "sport": "All", "rows": n, "first": "2026-11-21", "last": ""})
    return out


def shown_picks(start: date, end: date, get=None) -> List[Dict]:
    """Every shown pick start..end, one row each: the file a buyer checks a tout's claims against."""
    import pick_ledger as PL
    out, seen = [], set()
    d = max(start, date.fromisoformat(PL.SINCE))
    while d <= end:
        ds = d.isoformat()
        for kind, sps in LEDGER_KINDS:
            for sp in sps:
                for r in PL.rows(kind, sp, ds, get):
                    k = (ds, PL.row_key(r))
                    if k in seen:
                        continue
                    seen.add(k)
                    out.append({"slate": ds, "list": kind, "sport": r.get("sport") or sp, "pick": r.get("pick"),
                                "market": r.get("money_market") or r.get("market"), "line": r.get("line")
                                if r.get("line") is not None else r.get("money_line"), "price": r.get("price"),
                                "book": r.get("book"), "first_shown_utc": r.get("first_seen"),
                                "result": r.get("result"), "close_line": r.get("close_line"),
                                "close_price": r.get("close_price"), "vs_close": r.get("clv_mark")})
        d += timedelta(days=1)
    return out


def h2_numbers(start: date, end: date, get=None) -> List[Dict]:
    import h2_line as HL
    return [{"slate": r["_day"], "sport": r.get("sport"), "player": r.get("player"), "market": r.get("market"),
             "book_line": r.get("line"), "h2_number": r.get("projection"), "kept_utc": r.get("first_seen"),
             "close_line": r.get("close_line"), "moved": r.get("h2_move")}
            for r in HL.rows_between(start, end, get=get)]
