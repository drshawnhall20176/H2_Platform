"""Dec 4: is game_calibration fixing NBA totals / NCAAMB margins? Corrected vs raw on games since the fix (model data)."""
import model_store as MS
def slope(pairs):
    if len(pairs) < 20: return None
    mx = sum(a for a, _ in pairs) / len(pairs); my = sum(b for _, b in pairs) / len(pairs)
    sxx = sum((a - mx) ** 2 for a, _ in pairs)
    return round(sum((a - mx) * (b - my) for a, b in pairs) / sxx, 2) if sxx else None
for lg in ("NBA", "NCAAMB", "NHL", "NFL", "NCAAF"):
    print(lg, "fit", {k: v for k, v in (MS.get_setting(f"gamecal:{lg}", None) or {}).items() if k != "at"},
          (MS.get_setting(f"gamecal:{lg}", None) or {}).get("at"))
    recs = MS.load_game_picks(lg)
    for since, lab in (("2026-11-20", "14d window"), ("2026-12-01", "since fix")):
        g = [r for r in recs if str(r.get("kickoff") or "")[:10] >= since and r.get("final_home") is not None
             and r.get("model_margin") is not None]
        if not g: print(" ", lab, "none"); continue
        has_raw = sum(r.get("model_total_raw") is not None for r in g)
        tot = [(float(r["model_total"]) - (r["final_home"] + r["final_away"])) for r in g if r.get("model_total") is not None]
        raw = [(float(r.get("model_total_raw", r["model_total"])) - (r["final_home"] + r["final_away"])) for r in g if r.get("model_total") is not None]
        mkt = [(float(r["line_total"]) - (r["final_home"] + r["final_away"])) for r in g if r.get("line_total") is not None]
        act = lambda r: r["final_home"] - r["final_away"]
        print(f"  {lab}: n={len(g)} with_raw={has_raw} total err model {sum(tot)/len(tot):+.1f} raw {sum(raw)/len(raw):+.1f}"
              f" market {sum(mkt)/len(mkt) if mkt else float('nan'):+.1f}  margin slope model {slope([(float(r['model_margin']), act(r)) for r in g])}"
              f" raw {slope([(float(r.get('model_margin_raw', r['model_margin'])), act(r)) for r in g])}"
              f" market {slope([(-float(r['home_spread']), act(r)) for r in g if r.get('home_spread') is not None])}")
    up = [r for r in recs if str(r.get("kickoff") or "")[:10] >= "2026-12-04"]
    print("  upcoming", len(up), "with_raw", sum(r.get("model_total_raw") is not None for r in up))
