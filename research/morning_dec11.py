"""research/morning_dec11.py -- Dec 11 morning check: overnight memory on both sites, and the Capper Filter's first
graded day (Dec 10). Memory numbers and model/market data only -- no owner bets."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import model_store as MS  # noqa: E402
import pick_ledger as PL  # noqa: E402
for aud in ():
    hist = MS.get_setting(f"memory_history:{aud}", None) or []
    if not hist:
        continue
    print(f"HIST {aud}: {len(hist)} points; last 16:")
    for p in hist[-16:]:
        print(f"   {json.dumps(p)[:160]}")
for sp in ("NBA", "NHL", "NCAAMB", "NFL"):
    got = PL.load("capper", sp, "2026-12-10")
    for r in sorted(got["rows"].values(), key=lambda r: r.get("first_seen") or ""):
        print(f"CAPPER {sp} {r.get('player')} {r.get('side')} {r.get('line')} {r.get('market')} "
              f"{r.get('price')} -> {r.get('result')} | close {r.get("close_line")} {r.get("close_price")} {r.get("clv_mark")} {r.get("clv_pct")} {r.get("close_src")}")
    print(f"CAPPER {sp} graded_at {got['graded_at']}")
