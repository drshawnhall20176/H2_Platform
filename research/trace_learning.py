"""research/trace_learning.py -- Dec 9 trace audit, part 2. For every learning loop: when it last fitted, on how many
samples, and its current value; then whether the game corrections WORK (graded games, last 14 days: raw vs corrected
total bias and margin slope). Model data only -- no bets."""
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402

TODAY = date.today()


def q(sql, args=()):
    with MS._conn(None) as (con, ph):
        cur = con.cursor()
        cur.execute(sql, list(args))
        return cur.fetchall()


print("== analyst_calls", q("SELECT count(*), max(logged_at), max(call_date) FROM analyst_calls"))
for t, c in (("calibration_fits", "fitted_at"), ("player_calibration_fits", "fitted_at")):
    for sp, n, last, rows_last in q(f"SELECT sport, count(*), max({c}), sum(CASE WHEN {c} >= %s THEN 1 ELSE 0 END) "
                                    f"FROM {t} GROUP BY sport ORDER BY sport", [(TODAY - timedelta(days=2)).isoformat()]):
        print(f"FIT {t:<24} {sp:<7} rows={n:>6} last={str(last)[:19]} fits_last48h={rows_last}")
for t in ("calibration", "model_tuning", "blend_weights"):
    for sp, n, act, last in q(f"SELECT sport, count(*), sum(active), max(approved_ts) FROM {t} GROUP BY sport ORDER BY sport"):
        print(f"FIT {t:<24} {sp:<7} rows={n:>4} active={act} last={str(last)[:19]}")
for sp, last, n in q("SELECT sport, max(morning), count(*) FROM daily_reviews WHERE morning >= %s GROUP BY sport ORDER BY sport",
                     [(TODAY - timedelta(days=7)).isoformat()]):
    print(f"REVIEW {sp:<12} last={last} reviews_7d={n}")
for k, v in q("SELECT key, value FROM app_settings WHERE key LIKE 'gamecal:%%' OR key LIKE 'game_calibration:%%' "
              "OR key = 'tennis_calibration' OR key LIKE 'script_learn:%%' OR key IN ('shown_cal:v1','bet_timing:v1',"
              "'money_score:coefs','money_score:props') ORDER BY key"):
    try:
        d = json.loads(v)
    except Exception:                                           # noqa: BLE001
        d = {}
    if isinstance(d, dict):
        keep = {x: d.get(x) for x in ("k", "scale", "raw_scale", "total_shift", "raw_shift", "n", "n_tot", "fitted", "at",
                                      "fitted_at", "n_days", "updated", "asof", "day") if x in d}
        hist = d.get("history")
        if isinstance(hist, list) and hist:
            keep["changes"] = len(hist)
            keep["last_change"] = str(hist[-1].get("at") or hist[-1].get("day") or "")[:10] if isinstance(hist[-1], dict) else ""
        print(f"SET {k:<32} {json.dumps(keep)[:230]}  keys={len(d)}")

# do the game corrections work? graded games of the last 14 days
since = (TODAY - timedelta(days=14)).isoformat()
for sp in ("NBA", "NCAAMB", "NHL", "NFL", "NCAAF"):
    raw_t, cor_t, raw_m, cor_m, act_m, neutral_n = [], [], [], [], [], 0
    for payload, fh, fa in q("SELECT payload, final_home, final_away FROM game_picks WHERE sport=%s AND kickoff >= %s "
                             "AND final_home IS NOT NULL", [sp, since]):
        try:
            p = json.loads(payload)
        except Exception:                                       # noqa: BLE001
            continue
        tot, mar = fh + fa, fh - fa
        if p.get("neutral"):
            neutral_n += 1
        if p.get("model_total") is not None:
            cor_t.append(p["model_total"] - tot)
            raw_t.append(p.get("model_total_raw", p["model_total"]) - tot)
        if p.get("model_margin") is not None:
            cor_m.append(p["model_margin"])
            raw_m.append(p.get("model_margin_raw", p["model_margin"]))
            act_m.append(mar)

    def slope(xs, ys):
        if len(xs) < 10:
            return None
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        return round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx, 2) if sxx else None
    avg = (lambda xs: round(sum(xs) / len(xs), 2) if xs else None)
    print(f"WORKS {sp:<7} n={len(act_m):>4} total_bias raw={avg(raw_t)} corrected={avg(cor_t)} | "
          f"margin slope raw={slope(raw_m, act_m)} corrected={slope(cor_m, act_m)} | neutral games={neutral_n}")

# the Jimmy V neutral-site check (Dec 8-9): was each neutral game flagged?
for payload, kick in q("SELECT payload, kickoff FROM game_picks WHERE sport='NCAAMB' AND kickoff >= %s AND kickoff < %s",
                       ["2026-12-08", "2026-12-10"]):
    p = json.loads(payload)
    names = f"{p.get('home')} {p.get('away')}"
    if any(x in names for x in ("Houston", "Alabama", "Florida", "Kansas")):
        print(f"NEUTRAL? {kick[:16]} {p.get('away')} @ {p.get('home')} neutral={p.get('neutral')}")
print("PAYLOAD KEYS", sorted(json.loads(q("SELECT payload FROM game_picks WHERE sport='NBA' ORDER BY ts DESC LIMIT 1")[0][0]).keys()))
