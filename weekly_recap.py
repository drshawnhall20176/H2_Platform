"""
weekly_recap.py -- the Tuesday-morning weekly recap in the members' Discord (Dec 3, owner: "Can we adjust the discord
posts to be one weekly recap on Tuesday morning" -> with one daily card kept; discord_plan.py).

One message, once a week (analyst_ledger.claim_post "weekly"): the official record for the last seven days (Tuesday
through Monday) -- record, units, ROI, by lane and by sport, the best hits -- the record since the Dec 2 baseline, and
links to the site's 📡 Edge reports and 📰 DMV Daily. Only the official record's model picks; never anyone's own bets.

    python weekly_recap.py            # print it
    python weekly_recap.py post       # post it (DISCORD_WEBHOOK_URL), once a week
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import pytz

ET = pytz.timezone("US/Eastern")
LANES = {"core": "🛡️ Core", "value": "💲 Value", "pickem": "🎟️ Pick'em"}
BEST_N = 3


def week_of(today: date) -> tuple:
    """(start, end): the seven days ending yesterday."""
    end = today - timedelta(days=1)
    return end - timedelta(days=6), end


def _rec(s: Dict) -> str:
    r = f"{s['w']}–{s['l']}" + (f"–{s['p']}" if s.get("p") else "")
    roi = "" if s.get("roi") is None else f" · ROI {s['roi']:+.1%}"
    return f"{r} · {s['units']:+.2f} u{roi}"


def _nice(d: date) -> str:
    return f"{d:%b} {d.day}"


def text(today: date, get=None, url: str = "") -> Optional[str]:
    import official as OF
    import analyst_tools as AT
    start, end = week_of(today)
    lo = max(start, date.fromisoformat(OF.BASELINE_DAY))
    rows = OF.rows_between(lo.isoformat(), end.isoformat(), get) if lo <= end else []
    week = OF.summarize(rows)
    if not (week["w"] + week["l"]):
        return None
    lines = [f"📅 **H2 SPORTS WEEKLY RECAP** · {_nice(start)} – {_nice(end)}", "",
             f"**Official record this week:** {_rec(week)}"]
    lanes = [f"{LANES.get(k.split(':', 1)[1], k)} {_rec(v)}" for k, v in week["by"].items()
             if k.startswith("lane:") and v["w"] + v["l"]]
    sports_ = [f"{k.split(':', 1)[1]} {v['w']}–{v['l']} ({v['units']:+.1f} u)" for k, v in week["by"].items()
               if k.startswith("sport:") and v["w"] + v["l"]]
    if lanes:
        lines.append("By lane: " + " · ".join(lanes))
    if sports_:
        lines.append("By sport: " + " · ".join(sports_))
    wins = sorted((r for r in rows if r.get("result") == "win" and OF.pnl(r) is not None),
                  key=lambda r: -(OF.pnl(r) or 0))[:BEST_N]
    if wins:
        lines += ["", "✅ **Best hits**"] + [f"• {r.get('sport')} · {r.get('pick')} ({float(r['price']):+.0f})"
                                            for r in wins]
    season = OF.summarize(OF.rows_between(OF.BASELINE_DAY, end.isoformat(), get))
    lines += ["", f"**Since the Dec 2 baseline:** {_rec(season)}",
              "Every pick is captured before its game at the price shown and graded from the box score — wins and "
              "losses alike."]
    base = (url or "").rstrip("/")
    if base:
        lines += ["", f"📡 Every edge report, as it happened: {base}/edge_reports",
                  f"🏁 The full official record: {base}/official_record",
                  f"📰 H2 DMV Daily: {base}/dmv_daily"]
    lines += ["", f"_{AT.DISCLAIMER}_"]
    return "\n".join(lines)


def run(post: bool = False, today: Optional[date] = None, webhook: Optional[str] = None, send=None, get=None,
        url: Optional[str] = None, out=print) -> int:
    import discord_plan as DP
    today = today or datetime.now(ET).date()
    url = url if url is not None else os.environ.get("PUBLIC_APP_URL", "")
    t = text(today, get, url)
    if not t:
        out("no settled official picks in the last seven days -- nothing to recap")
        return 0
    if not post:
        out(t)
        return 0
    if not DP.allowed("weekly_recap") or not (webhook or "").strip():
        out("weekly recap not posted (no webhook, or posting is off)\n" + t)
        return 0
    import analyst_ledger as AL
    import analyst_tools as AT
    key = week_of(today)[1].isoformat()
    if not AL.claim_post("weekly", "ALL", key):
        out("this week's recap is already posted")
        return 0
    try:
        AT.post_to_discord(webhook, t, post=send)
    except RuntimeError as exc:
        AL.release_post("weekly", "ALL", key)
        out(f"weekly recap failed: {exc}")
        return 1
    out("weekly recap posted")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    return run(post=bool(argv) and argv[0] == "post", webhook=os.environ.get("DISCORD_WEBHOOK_URL"))


if __name__ == "__main__":
    sys.exit(main())
