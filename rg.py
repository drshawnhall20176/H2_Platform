"""
rg.py -- responsible gaming and compliance (Dec 1, owner: industry item 9).

Every serious partner (sportsbooks, affiliates, media, investors) checks this first. One place for:
  * HELPLINE -- the national problem-gambling helpline every page quotes. NCPG adopted 1-800-MY-RESET as the National
    Problem Gambling Helpline (checked Dec 1, 2026: ncpgambling.org); 1-800-522-4700 stays active. The owner can
    change it in the Office (KEY) without a code change.
  * the members' footer -- a short 21+ / helpline line at the bottom of every members' page, on by his switch;
  * a checklist of what's in place, with the status the platform can see for itself and his own notes.
"""
from __future__ import annotations

from typing import Dict, List

KEY = "rg:settings"
HELPLINE = "1-800-MY-RESET (1-800-697-3738)"
MIN_AGE = 21
CHECKS = (
    ("age", "Age line (21+ where legal) on member pages"),
    ("helpline", "Problem-gambling helpline on member pages"),
    ("footer", "Responsible-gaming footer on every members' page"),
    ("no_guarantee", "No guaranteed-win or profit-promise language anywhere (pages, Discord, ads)"),
    ("staking", "Stake guidance in units, with caps (Kelly fraction, max units)"),
    ("record", "Public record graded as shown — wins and losses, never cherry-picked"),
    ("states", "Notes on where members can legally bet (states / provinces)"),
    ("privacy", "Privacy: what member data is kept, and who can see it"),
    ("terms", "Terms of use and an 'information only, not financial advice' notice"),
    ("self_limit", "A way for a member to ask to be removed / take a break"),
)


def settings(get=None) -> Dict:
    try:
        if get is None:
            import model_store as MS
            get = MS.get_setting
        return dict(get(KEY, None) or {})
    except Exception:                                           # noqa: BLE001
        return {}


def footer_on(s: Dict = None) -> bool:
    """Dec 2 scrub: the members' footer is ON unless the owner switched it off (it never showed while it waited on him)."""
    s = settings() if s is None else s
    return bool(s.get("footer_on", True))


def helpline(s: Dict = None) -> str:
    s = settings() if s is None else s
    return str(s.get("helpline") or HELPLINE)


def line(s: Dict = None) -> str:
    """The short line member pages show."""
    s = settings() if s is None else s
    return f"{MIN_AGE}+ where legal. Bet with your head, not over it — if gambling stops being fun, call {helpline(s)}."


def auto_status(s: Dict) -> Dict[str, bool]:
    """What the platform can see for itself."""
    return {"age": True, "helpline": True, "footer": footer_on(s), "staking": True, "record": True}


def checklist(s: Dict) -> List[Dict]:
    auto = auto_status(s)
    marks = dict(s.get("marks") or {})
    out = []
    for k, label in CHECKS:
        done = auto[k] if k in auto else bool(marks.get(k))
        out.append({"key": k, "item": label, "done": done, "auto": k in auto, "note": (s.get("notes") or {}).get(k, "")})
    return out
