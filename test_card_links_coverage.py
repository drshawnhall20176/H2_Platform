"""Dec 2 (owner: "PLEASE check ALL tables so there are no more misses"): every table on the site opens its player /
game card. A table drawn with st.dataframe goes through card_links.auto_table (a plain table when it has no Player,
Game or Fighter column); an editor or tick table whose rows are players / games gets card_links.picker_for right under
it. Anything else must be on EXEMPT with its reason -- a new table that isn't fails here, so a miss is caught before it
ships. The numbered pages at the repo root are the old, unserved copies of views/ and aren't scanned."""
import ast
import glob
import os
import re

LEGACY = re.compile(r"^\d+_")

# (file, kind) -> (how many, why it doesn't link)
EXEMPT = {
    ("views/90_Live_Calculator.py", "editor"): (1, "the owner's typed-in live lines for a game in a league with no feed -- "
                                                   "the platform has no player or game card for it"),
    ("views/89_CTO_Picks.py", "dataframe"): (4, "the CTO's own tickets and their legs -- bets, not tonight's board; "
                                             "the Capper Filter's funnel counts (leagues, no players)"),
    ("views/10_Hot_Hand_Engine.py", "own-select"): (1, "King of the Court table: a tap already opens the player card"),
    ("views/38_Position_Matchups.py", "own-select"): (3, "taps already open the matchup / player card"),
    ("log_ui.py", "own-select"): (1, "tick-to-log table; picker_for under it opens the cards"),
    ("views/37_Slip_Lab.py", "editor"): (1, "hits-needed table: numbers only, no players"),
    ("views/74_Risk_Desk.py", "editor"): (1, "members' poll tally: pick text and vote counts"),
    ("views/75_Book_Accounts.py", "editor"): (1, "sportsbook balances: books, not players"),
    ("views/77_Business.py", "editor"): (1, "costs and revenue entries"),
    ("views/78_Responsible_Gaming.py", "editor"): (1, "compliance checklist"),
    ("views/79_Owners_Card.py", "editor"): (1, "has its own card chooser (Dec 1)"),
    ("views/80_Long_Shot_Finder.py", "editor"): (1, "has its own card chooser (Dec 1)"),
    ("log_ui.py", "editor"): (1, "price-entry box for picks already chosen above it"),
    ("components.py", "dataframe"): (2, "calibration bands (chance band, hits, misses): summaries"),
    ("hoops_games_page.py", "table"): (2, "spread-lean record by gap size: a summary"),
}


def _live_files():
    out = sorted(glob.glob("views/*.py"))
    out += sorted(f for f in glob.glob("*.py") if not LEGACY.match(os.path.basename(f))
                  and not f.startswith("test_") and f not in ("card_links.py", "conftest.py"))
    return out


def _raw(f):
    src = open(f, encoding="utf-8").read()
    if not re.search(r"dataframe\(|data_editor\(|st\.table\(", src):
        return []
    lines = src.splitlines()
    hits = []
    for n in ast.walk(ast.parse(src)):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
            continue
        a = n.func.attr
        if a not in ("dataframe", "data_editor", "table"):
            continue
        if a == "table" and not (isinstance(n.func.value, ast.Name) and n.func.value.id == "st"):
            continue
        if a == "dataframe" and any(k.arg == "on_select" for k in n.keywords):
            kind = "own-select"
        elif a == "data_editor":
            kind = "linked" if "picker_for(" in "\n".join(lines[n.end_lineno:n.end_lineno + 3]) else "editor"
        else:
            kind = a
        if kind != "linked":
            hits.append((n.lineno, kind))
    return hits


def test_every_table_opens_its_card_or_is_exempt_with_a_reason():
    found = {}
    for f in _live_files():
        for ln, kind in _raw(f):
            found.setdefault((f, kind), []).append(ln)
    misses = []
    for (f, kind), lns in sorted(found.items()):
        allowed = EXEMPT.get((f, kind), (0, ""))[0]
        if len(lns) > allowed:
            misses.append(f"{f} lines {lns}: {kind} -- route it through card_links.auto_table (or picker_for under an "
                          f"editor), or add it to EXEMPT with the reason it shows no players or games")
    assert not misses, "\n".join(misses)


def test_the_exempt_list_has_no_stale_entries():
    for (f, kind), (n, why) in EXEMPT.items():
        assert why
        got = sum(k == kind for _, k in _raw(f)) if os.path.exists(f) else 0
        assert got <= n, (f, kind, got, n)


def test_a_plain_table_draws_unchanged(monkeypatch):
    import pandas as pd
    import card_links as CL
    calls = []

    class _St:
        session_state = {}

        @staticmethod
        def dataframe(data, **kw):
            calls.append(kw)
            return "drawn"
    monkeypatch.setitem(__import__("sys").modules, "streamlit", _St)
    assert CL.auto_table(pd.DataFrame([{"Book": "DK", "Balance": 10}]), hide_index=True) == "drawn"
    assert calls == [{"hide_index": True}]                      # no selection, no key, no caption


def test_card_rows_keep_only_the_card_columns():
    import pandas as pd
    import card_links as CL
    _, items = CL._records(pd.DataFrame([{"Player": "A", "Game": "X @ Y", "Big": "z" * 500, "Edge": 0.1}]))
    assert items == [{"Player": "A", "Game": "X @ Y"}]


def test_a_table_links_only_where_the_sport_has_that_card():
    import card_links as CL
    assert CL.linkable({"Player": "Jokic"}, "NBA")
    assert not CL.linkable({"Player": "Judge"}, "MLB")                   # no MLB player card: a plain table
    assert not CL.linkable({"Fighter": "Jones"}, "UFC")
    assert CL.linkable({"Player": "Sinner", "Game": "Sinner vs Alcaraz"}, "TENNIS")   # tennis: the match card
    assert CL.linkable({"Game": "A @ B", "Sport": "NHL"}, "MLB")         # the row's own sport wins


def test_best_prices_rows_name_their_bet_for_the_card():
    # Dec 4 (owner): "when a player is selected from best prices, the player card does not open on the bet" -- the
    # All sports table (the default since Dec 3) and sharp-vs-retail carry each row's market (hidden) to the card
    src = open("views/66_Price_Edge.py").read()
    assert src.count('"Market": r["market"]}') >= 2 and src.count("column_order=") >= 2
    import card_links as CL
    assert "Market" in CL._CARD_FIELDS
