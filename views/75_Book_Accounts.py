"""
Book Accounts (Dec 1, owner: industry item 4) -- balances, limits and each sportsbook's record. Owner Office only.
Rules: book_accounts.py.
"""
import card_links as _cl  # Dec 2: every table opens its player / game card
import pandas as pd
import streamlit as st

import book_accounts as BA
import components as C
import odds_api as O

C.base_css()
C.page_header("🏦", "Book accounts", "Your outs: what each book will take, what's in it, and what it has earned you")
st.caption("Keep each account's balance, the most it takes on a prop and whether it has limited you. Getting limited "
           "is the industry's proof you're sharp — log the day it happens. **Best prices** uses this list when "
           "\"Only books I can bet\" is on: books that haven't limited you and have money in them. The record columns "
           "come from your Bet Log at each book.")

acc = BA.load()
books = [k for k in O.US_BOOKS if not O.is_pickem_book(k)] + [k for k in O.US_BOOKS if O.is_pickem_book(k)]
for k in acc:
    if k not in books:
        books.append(k)
df = pd.DataFrame([{"Book": O.book_label(k), "_key": k, "Balance": (acc.get(k) or {}).get("balance"),
                    "Max on a prop": (acc.get(k) or {}).get("max_bet"),
                    "Limited": bool((acc.get(k) or {}).get("limited")),
                    "Limited on": (acc.get(k) or {}).get("limited_on"), "Notes": (acc.get(k) or {}).get("notes"),
                    "Updated": (acc.get(k) or {}).get("updated")}
                   for k in books])
st.markdown("#### 📒 Accounts")
ed = st.data_editor(df, hide_index=True, width="stretch", key="ba_ed", disabled=["Book", "Updated"],
                    column_order=["Book", "Balance", "Max on a prop", "Limited", "Limited on", "Notes", "Updated"],
                    column_config={"Balance": st.column_config.NumberColumn(format="$%.2f", min_value=0),
                                   "Max on a prop": st.column_config.NumberColumn(format="$%.0f", min_value=0),
                                   "Limited on": st.column_config.TextColumn(help="YYYY-MM-DD")})
if st.button("💾 Save accounts", key="ba_save", type="primary"):
    new = {}
    for r in ed.to_dict("records"):
        v = {"balance": r["Balance"] if pd.notna(r["Balance"]) else None,
             "max_bet": r["Max on a prop"] if pd.notna(r["Max on a prop"]) else None,
             "limited": bool(r["Limited"]) or None, "limited_on": r["Limited on"] or None, "notes": r["Notes"] or None}
        if any(x is not None for x in v.values()):
            new[r["_key"]] = v
    if BA.save_all(new):
        st.success("Saved.")
    else:
        st.error("Couldn't save (database not reachable).")

st.markdown("#### 📈 Each book's record (from your Bet Log)")
try:
    import betlog as B
    pb = BA.per_book(B.list_bets())
except Exception:                                               # noqa: BLE001
    pb = {}
if not pb:
    st.caption("No bets in the Bet Log yet.")
else:
    _cl.auto_table(pd.DataFrame([{"Book": O.book_label(k), "Bets": v["bets"], "Settled": v["settled"],
                                "Profit": v["pnl"], "Return": v["roi"], "Beat the close": v["beat"],
                                "Closes logged": v["clv_n"], "Promo bets": v["promo_bets"], "Promo profit": v["promo_pnl"],
                                "Usable": "✅" if k in BA.usable(acc) else ("⛔ limited" if (acc.get(k) or {}).get("limited")
                                                                           else "—")}
                               for k, v in sorted(pb.items(), key=lambda kv: -kv[1]["bets"])]),
                 hide_index=True, width="stretch", column_config={
                     "Profit": st.column_config.NumberColumn(format="$%.2f"),
                     "Return": st.column_config.NumberColumn(format="percent"),
                     "Beat the close": st.column_config.NumberColumn(format="percent"),
                     "Promo profit": st.column_config.NumberColumn(format="$%.2f")})
    st.caption("Single bets and parlay tickets (legs counted once). Beat the close uses only bets with a closing price "
               "logged. A book where you beat the close a lot is the one most likely to limit you — spread action "
               "across books before it happens.")
