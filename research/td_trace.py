"""research/td_trace.py (Dec 6): where do Anytime TD reads drop out of the NFL board? Model data only."""
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import best_bets_data as BBD
    import slate_props as SP
    day = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%d")
    reads = BBD.saved_reads("NFL", day)
    print("saved reads:", type(reads).__name__, len(reads or {}))
    if not reads:
        return 0
    c, src, out, drop = Counter(), Counter(), Counter(), Counter()
    for (pid, mk), row in reads.items():
        c[mk] += 1
        if mk == "player_anytime_td":
            src[(row.get("line"), row.get("line_src"), bool(row.get("out")), row.get("over_price") is not None)] += 1
            p = SP.play_from_row(row, None, "NFL")
            out["play" if p else "None"] += 1
            if p is None:
                sp = SP.side_probs(row)
                drop[("side_probs_none" if sp is None else "other", row.get("p_final") is None)] += 1
    print("markets in reads:", dict(c))
    print("anytime_td (line, line_src, out, has_price):", dict(src))
    print("anytime_td play_from_row:", dict(out), "drops:", dict(drop))
    return 0


if __name__ == "__main__":
    sys.exit(main())
