"""
dmv_daily.py -- H2 DMV Daily: a short daily desk report on the Ravens, Commanders, Capitals and Wizards (Dec 2, owner:
"we are looking to try and score media passes for some of the games in the DMV next season ... One of the criteria is
to show a media presence ... A daily summary of DMV sports?" -> "Build it").

How it works:
  * draft(day) builds the morning's facts per team from ESPN: the last result, the next game (date, time, TV, venue)
    with the books' line when ESPN carries one, the team's record and standing, the injury report and the team's
    headlines from the last two days (headline and link only, never the article).
  * The owner's build edits the draft, adds the writer's own take and a byline, and publishes it. Only published
    editions are public; each is kept forever (DMV:edition:{day}) and listed in DMV:index, newest first. That archive
    is the publication record a credentials office asks to see.
  * News, not picks: no H2 picks, chances or betting advice in an edition. The line is reported as news, like a
    newspaper's agate.
Every fetch fails soft: a team ESPN can't reach says so and the rest of the edition still builds.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

import pytz

ET = pytz.timezone("US/Eastern")
BASE = "https://site.api.espn.com/apis/site/v2/sports/"
TEAMS = (  # key, name, sport, ESPN league path, ESPN abbreviation
    {"key": "ravens", "name": "Baltimore Ravens", "short": "Ravens", "sport": "NFL", "path": "football/nfl",
     "abbr": "bal", "icon": "🏈"},
    {"key": "commanders", "name": "Washington Commanders", "short": "Commanders", "sport": "NFL",
     "path": "football/nfl", "abbr": "wsh", "icon": "🏈"},
    {"key": "capitals", "name": "Washington Capitals", "short": "Capitals", "sport": "NHL", "path": "hockey/nhl",
     "abbr": "wsh", "icon": "🏒"},
    {"key": "wizards", "name": "Washington Wizards", "short": "Wizards", "sport": "NBA", "path": "basketball/nba",
     "abbr": "wsh", "icon": "🏀"},
)
INDEX_KEY = "DMV:index"
EDITION_KEY = "DMV:edition:{day}"
BYLINE_KEY = "DMV:byline"
NEWS_HOURS = 48
NEWS_N = 3
INJURY_N = 6
TTL = 900
_cache: Dict[str, tuple] = {}


# --------------------------------------------------------------------------- fetch
def _get(url: str, params: Optional[Dict] = None) -> Dict:
    import requests
    return requests.get(url, params=params or {}, timeout=8).json() or {}


def _cached(url: str, params: Optional[Dict] = None, get: Optional[Callable] = None) -> Dict:
    k = url + json.dumps(params or {}, sort_keys=True)
    hit = _cache.get(k)
    if get is None and hit and time.time() - hit[0] < TTL:
        return hit[1]
    js = (get or _get)(url, params)
    if get is None:
        _cache[k] = (time.time(), js)
    return js


# --------------------------------------------------------------------------- parse
def _when(iso: str) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _comp(e: Dict) -> Dict:
    return (e.get("competitions") or [{}])[0] or {}


def _done(e: Dict) -> bool:
    st = (_comp(e).get("status") or e.get("status") or {}).get("type") or {}
    return bool(st.get("completed")) or st.get("state") == "post"


def _score(c: Dict) -> Optional[str]:
    s = c.get("score")
    if isinstance(s, dict):
        s = s.get("displayValue", s.get("value"))
    if s is None or s == "":
        return None
    try:
        return f"{float(s):g}"
    except (TypeError, ValueError):
        return str(s)


def _sides(e: Dict, abbr: str):
    """(us, them) competitor dicts for this team in event e."""
    cs = _comp(e).get("competitors") or []
    us = next((c for c in cs if str((c.get("team") or {}).get("abbreviation", "")).lower() == abbr.lower()), None)
    them = next((c for c in cs if c is not us), None)
    return us, them


def _team_name(c: Optional[Dict]) -> str:
    t = (c or {}).get("team") or {}
    return t.get("displayName") or t.get("shortDisplayName") or t.get("location") or "?"


def last_result(events: List[Dict], abbr: str) -> Optional[Dict]:
    done = sorted((e for e in events if _done(e)), key=lambda e: e.get("date") or "")
    if not done:
        return None
    e = done[-1]
    us, them = _sides(e, abbr)
    if not us or not them:
        return None
    a, b = _score(us), _score(them)
    won = us.get("winner")
    if won is None and a is not None and b is not None:
        try:
            won = float(a) > float(b)
        except ValueError:
            won = None
    detail = ((_comp(e).get("status") or {}).get("type") or {}).get("shortDetail") or ""
    extra = " (OT)" if "OT" in detail else (" (SO)" if "SO" in detail else "")
    return {"date": _when(e.get("date")), "home": us.get("homeAway") == "home", "opp": _team_name(them),
            "us": a, "them": b, "won": won, "extra": extra, "id": str(e.get("id") or "")}


def next_game(events: List[Dict], abbr: str, now: datetime) -> Optional[Dict]:
    ahead = sorted((e for e in events if not _done(e) and (_when(e.get("date")) or now) >= now - timedelta(hours=6)),
                   key=lambda e: e.get("date") or "")
    if not ahead:
        return None
    e = ahead[0]
    us, them = _sides(e, abbr)
    if not us or not them:
        return None
    comp = _comp(e)
    tv = [((b.get("media") or {}).get("shortName") or (b.get("names") or [None])[0]) for b in comp.get("broadcasts") or []]
    venue = comp.get("venue") or {}
    st = ((comp.get("status") or {}).get("type") or {})
    return {"date": _when(e.get("date")), "home": us.get("homeAway") == "home", "opp": _team_name(them),
            "tv": ", ".join(t for t in tv if t), "venue": venue.get("fullName") or "", "id": str(e.get("id") or ""),
            "tbd": bool(st.get("detail") and "TBD" in str(st.get("detail"))), "line": None}


def odds_line(board: Dict, event_id: str) -> Optional[str]:
    """The books' line for one game from an ESPN scoreboard: 'WSH -3.5 · O/U 44.5 (ESPN BET)'."""
    for e in (board or {}).get("events") or []:
        if str(e.get("id")) != str(event_id):
            continue
        for o in _comp(e).get("odds") or []:
            parts = []
            if o.get("details"):
                parts.append(str(o["details"]))
            if o.get("overUnder") not in (None, ""):
                parts.append(f"O/U {float(o['overUnder']):g}")
            if parts:
                prov = (o.get("provider") or {}).get("name")
                return " · ".join(parts) + (f" ({prov})" if prov else "")
    return None


def headlines(news: List[Dict], team: Dict, now: datetime, hours: float = NEWS_HOURS, n: int = NEWS_N) -> List[Dict]:
    import news as NW
    out = []
    for it in news or []:
        pub = it.get("published")
        if pub is not None and (now - pub).total_seconds() > hours * 3600:
            continue
        if NW._team_hit(it, team["name"], team["sport"]):
            out.append(it)
        if len(out) >= n:
            break
    return out


# --------------------------------------------------------------------------- the draft
def team_report(team: Dict, now: datetime, get: Optional[Callable] = None, injuries: Optional[List[Dict]] = None,
                news: Optional[List[Dict]] = None) -> Dict:
    """Everything the edition says about one team; {"error": ...} parts when ESPN can't be reached."""
    out = {"team": team, "record": "", "standing": "", "last": None, "next": None, "injuries": [], "news": []}
    try:
        js = _cached(f"{BASE}{team['path']}/teams/{team['abbr']}/schedule", None, get)
        t = js.get("team") or {}
        out["record"] = t.get("recordSummary") or ""
        out["standing"] = t.get("standingSummary") or ""
        events = js.get("events") or []
        out["last"] = last_result(events, team["abbr"])
        out["next"] = nxt = next_game(events, team["abbr"], now)
        if nxt and nxt["id"] and nxt["date"] and (nxt["date"] - now) < timedelta(days=8):
            d = nxt["date"].astimezone(ET).strftime("%Y%m%d")
            try:
                nxt["line"] = odds_line(_cached(f"{BASE}{team['path']}/scoreboard", {"dates": d}, get), nxt["id"])
            except Exception:                                   # noqa: BLE001 -- the line is a bonus
                nxt["line"] = None
    except Exception as e:                                      # noqa: BLE001
        out["error"] = f"schedule unavailable ({type(e).__name__})"
    try:
        import injury_check as IC
        rep = injuries if injuries is not None else IC.entries(team["sport"])
        out["injuries"] = IC.for_team(team["sport"], team["name"], rep)[:INJURY_N]
    except Exception:                                           # noqa: BLE001
        pass
    try:
        import news as NW
        out["news"] = headlines(news if news is not None else NW.items(team["sport"]), team, now)
    except Exception:                                           # noqa: BLE001
        pass
    return out


def _day_label(d: datetime, now: datetime) -> str:
    loc, today = d.astimezone(ET), now.astimezone(ET).date()
    if loc.date() == today:
        word = "Tonight" if loc.hour >= 17 else "Today"
    elif loc.date() == today + timedelta(days=1):
        word = "Tomorrow"
    else:
        word = loc.strftime("%A")
    return f"{word}, {loc:%b} {loc.day}, {loc:%-I:%M %p} ET"


def team_markdown(r: Dict, now: datetime) -> str:
    t = r["team"]
    head = f"### {t['icon']} {t['short']}"
    rec = " · ".join(x for x in (r.get("record"), r.get("standing")) if x)
    lines = [head + (f" ({rec})" if rec else "")]
    if r.get("error"):
        lines.append(f"_Schedule couldn't be reached this morning ({r['error']})._")
    last = r.get("last")
    if last:
        verb = {True: "Beat", False: "Lost to", None: "Played"}[last["won"]]
        score = f" {last['us']}–{last['them']}{last['extra']}" if last["us"] is not None else ""
        bits = ["home" if last["home"] else "away"]
        if last.get("date"):
            d = last["date"].astimezone(ET)
            bits.insert(0, f"{d:%a %b} {d.day}")
        lines.append(f"- **Last:** {verb} the {last['opp']}{score} ({', '.join(bits)})")
    nxt = r.get("next")
    if nxt:
        where = "vs." if nxt["home"] else "at"
        when = _day_label(nxt["date"], now) if nxt.get("date") else "date TBD"
        if nxt.get("tbd") and nxt.get("date"):
            when = f"{nxt['date'].astimezone(ET):%a %b} {nxt['date'].astimezone(ET).day}, time TBD"
        extra = " · ".join(x for x in (nxt.get("tv"), nxt.get("venue")) if x)
        lines.append(f"- **Next:** {where} {nxt['opp']} — {when}" + (f" · {extra}" if extra else ""))
        if nxt.get("line"):
            lines.append(f"- **The line:** {nxt['line']}")
    elif not r.get("error"):
        lines.append("- **Next:** no game on the schedule yet.")
    inj = r.get("injuries") or []
    if inj:
        bits = [f"{i['name']}" + (f" ({i['pos']})" if i.get("pos") else "") + f" — {i.get('label') or i['status']}"
                for i in inj]
        lines.append("- **Injury report:** " + "; ".join(bits))
    else:
        lines.append("- **Injury report:** nobody listed.")
    for it in r.get("news") or []:
        link = f" ([ESPN]({it['url']}))" if it.get("url") else ""
        lines.append(f"- 📰 {it['headline']}{link}")
    lines.append("- **Our take:** _(writer: add yours here)_")
    return "\n".join(lines)


def title_for(day: str) -> str:
    d = date.fromisoformat(day)
    return f"H2 DMV Daily — {d:%A, %B} {d.day}, {d.year}"


def draft(day: Optional[str] = None, now: Optional[datetime] = None, get: Optional[Callable] = None,
          injuries: Optional[Dict[str, List[Dict]]] = None, news: Optional[Dict[str, List[Dict]]] = None) -> Dict:
    """{"day", "title", "teams": [team_report...], "body": markdown} -- the morning's facts, ready to edit."""
    now = now or datetime.now(timezone.utc)
    day = day or now.astimezone(ET).strftime("%Y-%m-%d")
    reps = [team_report(t, now, get, (injuries or {}).get(t["sport"]) if injuries is not None else None,
                        (news or {}).get(t["sport"]) if news is not None else None) for t in TEAMS]

    def soon(r):
        n = r.get("next")
        return (0, n["date"]) if n and n.get("date") else (1, now + timedelta(days=999))
    reps.sort(key=soon)                                         # who plays first leads the edition
    intro = "_The day in DMV pro sports: Ravens, Commanders, Capitals and Wizards._"
    body = "\n\n".join([intro] + [team_markdown(r, now) for r in reps])
    return {"day": day, "title": title_for(day), "teams": reps, "body": body}


# --------------------------------------------------------------------------- editions
def _store(get=None, save=None):
    import model_store as MS
    return get or MS.get_setting, save or MS.save_setting


def publish(day: str, title: str, body: str, byline: str, get=None, save=None,
            now: Optional[datetime] = None) -> Dict:
    """Saves the day's edition (a re-publish the same day replaces it and notes the update) and indexes it."""
    get, save = _store(get, save)
    now = now or datetime.now(timezone.utc)
    if not str(body or "").strip() or not str(byline or "").strip():
        raise ValueError("an edition needs a body and a byline")
    old = get(EDITION_KEY.format(day=day), None) or {}
    ed = {"day": day, "title": str(title).strip() or title_for(day), "body": str(body).strip(),
          "byline": str(byline).strip(), "published": old.get("published") or now.isoformat(timespec="seconds")}
    if old:
        ed["updated"] = now.isoformat(timespec="seconds")
    save(EDITION_KEY.format(day=day), ed)
    idx = [d for d in (get(INDEX_KEY, None) or []) if d != day]
    save(INDEX_KEY, sorted(idx + [day], reverse=True))
    save(BYLINE_KEY, ed["byline"])
    return ed


def editions(get=None) -> List[str]:
    get, _ = _store(get, None)
    return list(get(INDEX_KEY, None) or [])


def edition(day: str, get=None) -> Optional[Dict]:
    get, _ = _store(get, None)
    return get(EDITION_KEY.format(day=day), None)


def plain_text(ed: Dict) -> str:
    """A shareable plain-text copy (Discord, email, a credentials application)."""
    body = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 <\2>", ed.get("body") or "")
    body = re.sub(r"[*_#]", "", body)
    return f"{ed.get('title')}\nBy {ed.get('byline')}\n\n{body}\n"
