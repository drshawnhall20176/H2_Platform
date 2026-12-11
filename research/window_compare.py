"""research/window_compare.py -- Dec 11 read-only: the rule scoreboard and the shut-off for the weekly sports (NFL,
NCAAF), scored on the current 60-day window vs season-to-date. Nothing is saved; model data and counts only."""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily_review as DR  # noqa: E402
import model_store as MS  # noqa: E402
import money_score as MSC  # noqa: E402
import rule_scoreboard as RS  # noqa: E402
import shutoff as SO  # noqa: E402
import todays_best as TB  # noqa: E402

TODAY = "2026-12-11"
SEASON = {"NFL": "2026-08-01", "NCAAF": "2026-08-01"}
stages = RS.load_stages()


def graded(sp, since):
    dates = [d for d in MS.snapshot_dates(sp) if since <= d < TODAY]
    g = DR.grade_dates(sp, dates)
    return [r for rs in g.values() for r in rs], dates


def games(since):
    out, d0, d1 = [], date.fromisoformat(since), date.fromisoformat(TODAY)
    while d0 < d1:
        try:
            out += [dict(r, _day=d0.isoformat()) for r in TB.winner_rows(d0.isoformat(), leagues=list(MSC.MONEY_LEAGUES), past=True)
                    if r.get("sport") in SEASON or r.get("league") in SEASON]
        except Exception:  # noqa: BLE001
            pass
        d0 += timedelta(days=1)
    return out


w60 = (date.fromisoformat(TODAY) - timedelta(days=RS.WINDOW)).isoformat()
res = {}
for label, since_of in (("60-day", lambda sp: w60), ("season", lambda sp: SEASON[sp])):
    gb, info = {}, {}
    for sp in SEASON:
        gb[sp], dates = graded(sp, since_of(sp))
        info[sp] = (len(dates), dates[0] if dates else None, len(gb[sp]))
    gm = games(min(since_of(sp) for sp in SEASON))
    rec = RS.build(gb, gm, TODAY, stages=stages)
    so = {}
    for sp in SEASON:
        so.update(SO.score_props(sp, gb[sp]))
    so.update(SO.score_games(gm))
    res[label] = (rec, so, info)
    print(f"[{label}] snapshot days / first / graded reads: {info}; game rows {len(gm)}")

r60 = {r["key"]: r for r in res["60-day"][0]["rules"] if r["sport"] in SEASON}
rss = {r["key"]: r for r in res["season"][0]["rules"] if r["sport"] in SEASON}
print("RULES (key | stage | 60-day: n roi ready health -> move | season: n roi ready health -> move)")
for k in sorted(set(r60) | set(rss)):
    a, b = r60.get(k), rss.get(k)
    def s(r):
        if not r:
            return "-"
        m = r["m"]; mv = RS.next_stage(r)
        roi = m.get("roi")
        return (f"n={m.get('n')} roi={roi:+.1%} " if roi is not None else f"n={m.get('n')} roi=- ") + \
               f"ready={r['ready']} {r['health'][:18]} -> {mv[0] if mv else 'stays'}"
    print(f"RULE {k} | {(a or b)['stage']} | {s(a)} | {s(b)}")
s60, sss = res["60-day"][1], res["season"][1]
print("SHUTOFF (group: 60-day state n roi | season state n roi)")
for k in sorted(set(s60) | set(sss)):
    if not any(k.startswith(sp) for sp in SEASON) and "NFL" not in k and "NCAAF" not in k:
        continue
    a, b = s60.get(k) or {}, sss.get(k) or {}
    if a.get("state") != b.get("state") or a.get("state") != "ok":
        print(f"SO {k}: {a.get('state')} {a.get('n')} {a.get('roi', 0):+.1%} | {b.get('state')} {b.get('n')} {b.get('roi', 0):+.1%}")
print("done")
