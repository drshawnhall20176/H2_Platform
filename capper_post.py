"""capper_post.py -- Dec 11 (owner: "Let's do the Capper posts to Discord now so the members get used to it ... the
initial posts and any revisions when they run").

The Capper Filter (capper_filter.py) runs at 4:00 PM and 6:15 PM ET, plus 10:50 AM on weekends for the noon games
(Dec 11). After each run this posts to the Discord channel
(DISCORD_WEBHOOK_URL):

  * the FIRST run of the day posts the card: the record so far leads it (wins and losses, 1 unit a play at the posted
    price, and how often the plays beat the closing line), then yesterday's graded plays, then today's plays by league.
    A day with nothing through the funnel says so -- no plays is an answer too;
  * a LATER run posts only what changed against everything already posted that day: plays added, plays dropped. A run
    that changed nothing posts nothing. A dropped play stays on the record (the ledger's first sighting wins), and the
    post says so -- the record counts everything ever shown.

Nothing is posted twice (analyst_ledger.claim_post, one claim for the card and one per later run). The Actions log
prints counts only (the repo is public).

    python capper_post.py           # dry run: print what would be posted
    python capper_post.py post      # post
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence

START = "2026-12-10"            # the Capper Filter's first graded day
CARD = "capper_card"            # claim kinds (analyst_ledger.claim_post)
UPDATE = "capper_update"
SPORT_ICON = {"NBA": "🏀", "NHL": "🏒", "NCAAMB": "🏀", "NFL": "🏈"}
SPORT_NAME = {"NCAAMB": "College hoops"}
CHUNK = 1900                    # under Discord's 2,000-character message limit
SEEN = "capper_post:{day}"      # {"card_at": the run the day's card came from}


def _price(p) -> str:
    try:
        return f"{int(p):+d}"
    except (TypeError, ValueError):
        return "?"


def _nice_day(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d:%a} {d:%b} {d.day}"


def _time_et(kickoff) -> str:
    try:
        t = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00")) - timedelta(hours=5)
        return t.strftime("%-I:%M %p")
    except (TypeError, ValueError):
        return ""


def play_key(p: Dict) -> str:
    return f"{p.get('player')}|{p.get('market')}|{p.get('side')}|{float(p.get('line') or 0):g}"


def run_plays(run: Dict) -> List[Dict]:
    """[play with "sport"] of one saved run, in league order, biggest edge first within a league."""
    out = []
    for sk, res in (run.get("leagues") or {}).items():
        for p in res.get("picks") or []:
            out.append(dict(p, sport=sk))
    return out


def book_name(key) -> str:
    try:
        from odds_api import ALL_BOOKS
        return ALL_BOOKS.get(key, key) or "best price"
    except Exception:                                           # noqa: BLE001
        return key or "best price"


def play_line(p: Dict) -> str:
    when = _time_et(p.get("kickoff"))
    return (f"• **{p.get('player')} {p.get('side')} {float(p.get('line')):g} {p.get('market')}** "
            f"{_price(p.get('price'))} ({book_name(p.get('book'))}) · edge {float(p.get('edge') or 0):+.1%}"
            + (f" · {p.get('game')}" if p.get("game") else "") + (f" · {when}" if when else ""))


# --------------------------------------------------------------------------- the record
def units(result: Optional[str], price) -> float:
    if result == "loss":
        return -1.0
    if result != "win":
        return 0.0
    p = int(price)
    return p / 100 if p > 0 else 100 / abs(p)


def graded(day: str, get=None) -> List[Dict]:
    import capper_filter as CF
    import pick_ledger as PL
    rows = []
    for sk in CF.SPORTS:
        for r in PL.rows(CF.KIND, sk, day, get):
            rows.append(dict(r, sport=r.get("sport") or sk))
    return rows


def record(through: str, get=None, graded_fn=None) -> Dict:
    """Every graded Capper Filter play from START through `through` (inclusive): W-L, units at the posted price, and
    how many beat / lost to the closing line."""
    graded_fn = graded_fn or graded
    rec = {"w": 0, "l": 0, "p": 0, "units": 0.0, "beat": 0, "lost": 0}
    d, end = date.fromisoformat(START), date.fromisoformat(through)
    while d <= end:
        for r in graded_fn(d.isoformat(), get):
            res = r.get("result")
            if res == "win":
                rec["w"] += 1
            elif res == "loss":
                rec["l"] += 1
            elif res in ("push", "void"):
                rec["p"] += 1
            if res in ("win", "loss"):
                rec["units"] += units(res, r.get("price"))
            if r.get("clv_mark") == "beat":
                rec["beat"] += 1
            elif r.get("clv_mark") == "lost":
                rec["lost"] += 1
        d += timedelta(days=1)
    return rec


def record_line(rec: Dict) -> str:
    if not (rec["w"] + rec["l"]):
        return "📒 **Capper Filter record:** no graded plays yet — this is where it starts."
    line = (f"📒 **Capper Filter record:** {rec['w']}–{rec['l']}" + (f"–{rec['p']}" if rec["p"] else "")
            + f" ({rec['units']:+.2f}u, 1u a play at the posted price)")
    if rec["beat"] + rec["lost"]:
        line += f" · beat the closing line on {rec['beat']} of {rec['beat'] + rec['lost']}"
    return line


def recap_lines(day: str, rows: Sequence[Dict]) -> List[str]:
    """Yesterday's plays, graded; [] when there were none. Ungraded plays show as pending."""
    if not rows:
        return []
    mark = {"win": "✅", "loss": "❌", "push": "➖", "void": "➖"}
    out = [f"🧾 **{_nice_day(day)}:**"]
    for r in rows:
        clv = {"beat": " · beat the close", "lost": " · lost to the close"}.get(r.get("clv_mark"), "")
        out.append(f"{mark.get(r.get('result'), '⏳')} {r.get('pick')} ({_price(r.get('price'))}){clv}")
    return out


# --------------------------------------------------------------------------- the posts
def card_text(day: str, run: Dict, rec: Dict, yesterday: str, y_rows: Sequence[Dict]) -> str:
    import analyst_tools as AT
    plays = run_plays(run)
    lines = [f"🎯 **H2 CAPPER FILTER** · {_nice_day(day)} · {run.get('label') or ''}".rstrip(" ·"),
             "Plays where the sharp books' price beats the best retail price AND the model agrees, after the news "
             "check. One play a game.", "", record_line(rec), ""]
    rc = recap_lines(yesterday, y_rows)
    if rc:
        lines += rc + [""]
    if not plays:
        lines += ["**Today:** nothing cleared the filter. No plays is an answer too — we don't force one.", ""]
    else:
        for sk in dict.fromkeys(p["sport"] for p in plays):
            lines.append(f"{SPORT_ICON.get(sk, '•')} **{SPORT_NAME.get(sk, sk)}**")
            lines += [play_line(p) for p in plays if p["sport"] == sk]
            lines.append("")
        lines.append("Bet them early: the edge is the price now, and it tends to move toward these plays by game "
                     "time. Later checks today post anything that changes.")
    lines += ["Every play is saved before its game and graded the next morning — wins and losses, in this channel.",
              f"_{AT.DISCLAIMER}_"]
    return "\n".join(lines)


def update_text(day: str, run: Dict, posted_keys: Sequence[str], posted_plays: Sequence[Dict]) -> str:
    """Only what changed against everything already posted today; "" when nothing did."""
    now = run_plays(run)
    now_keys = {play_key(p) for p in now}
    added = [p for p in now if play_key(p) not in set(posted_keys)]
    dropped = [p for p in posted_plays if play_key(p) not in now_keys and not _started(p, run)]
    if not added and not dropped:
        return ""
    lines = [f"🎯 **CAPPER FILTER UPDATE** · {_nice_day(day)} · {run.get('label') or ''}".rstrip(" ·"), ""]
    if added:
        lines.append("➕ **Added**")
        lines += [f"{SPORT_ICON.get(p['sport'], '•')} " + play_line(p).lstrip("• ") for p in added]
        lines.append("")
    if dropped:
        lines.append("➖ **Dropped** (the price moved or the news changed — no longer clears the filter; still counts "
                     "on the record)")
        lines += [f"{SPORT_ICON.get(p['sport'], '•')} " + play_line(p).lstrip("• ") for p in dropped]
        lines.append("")
    lines.append("Everything else from today's card stands.")
    return "\n".join(lines)


def _started(p: Dict, run: Dict) -> bool:
    """A posted play whose game starts within the filter's buffer of this run is gone from the run because it's
    starting, not because it stopped clearing -- not a drop."""
    import capper_filter as CF
    try:
        ko = datetime.fromisoformat(str(p.get("kickoff")).replace("Z", "+00:00"))
        at = datetime.fromisoformat(str(run.get("at")))
        return ko <= at + timedelta(minutes=CF.START_BUFFER_MIN)
    except (TypeError, ValueError):
        return False


def chunks(text: str, limit: int = CHUNK) -> List[str]:
    """Split on lines so no message passes Discord's limit."""
    out, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + 1 + len(line) > limit:
            out.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        out.append(cur)
    return out


# --------------------------------------------------------------------------- running
def _get_setting(key, default=None):
    import model_store as MS
    return MS.get_setting(key, default)


def _save_setting(key, value):
    import model_store as MS
    MS.save_setting(key, value)


def run(post: bool = False, now: Optional[datetime] = None, webhook: Optional[str] = None, send=None,
        get=None, save=None, claim=None, release=None, posted=None, out=print) -> int:
    import analyst_ledger as AL
    import analyst_tools as AT
    import capper_filter as CF
    now = now or datetime.now(timezone.utc)
    day = (now - timedelta(hours=5)).strftime("%Y-%m-%d")
    claim = claim or AL.claim_post
    release = release or AL.release_post
    posted = posted or AL.posted
    runs = CF.runs(day, get)
    if not runs:
        out("no Capper Filter run today yet: nothing to post")
        return 0
    if post and not (webhook or "").strip():
        out("DISCORD_WEBHOOK_URL not set: nothing posted")
        return 0
    newest = runs[-1]
    if not posted(CARD, "ALL", day):                            # the day's first post is the card, whichever run
        yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        text = card_text(day, newest, record(yesterday, get), yesterday, graded(yesterday, get))
        kind, sport = CARD, "ALL"
    else:
        card_at = str(((get or _get_setting)(SEEN.format(day=day), None) or {}).get("card_at") or "")
        since = [r for r in runs[:-1] if str(r.get("at")) >= card_at]
        if not since:
            out("no run since the card: nothing to update")
            return 0
        posted_keys, posted_plays = [], []
        for r in since:
            for p in run_plays(r):
                if play_key(p) not in posted_keys:
                    posted_keys.append(play_key(p))
                    posted_plays.append(p)
        text = update_text(day, newest, posted_keys, posted_plays)
        kind, sport = UPDATE, str(newest.get("at"))[:16]
        if not text:
            out(f"run {len(runs)} of the day changed nothing: no update posted")
            return 0
    if not post:
        out(text)
        return 0
    if not claim(kind, sport, day, now):
        out("already posted for this run")
        return 0
    try:
        for part in chunks(text):
            AT.post_to_discord(webhook, part, post=send)
    except Exception as exc:                                    # noqa: BLE001
        release(kind, sport, day)
        out(f"post failed: {exc}")
        return 1
    if kind == CARD:
        (save or _save_setting)(SEEN.format(day=day), {"card_at": str(newest.get("at"))})
    out(f"posted the {'card' if kind == CARD else 'update'}: {len(run_plays(newest))} plays in the run")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(run(post=len(sys.argv) > 1 and sys.argv[1] == "post", webhook=os.environ.get("DISCORD_WEBHOOK_URL")))
