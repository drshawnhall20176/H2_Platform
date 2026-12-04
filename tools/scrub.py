"""Dec 4 evening: saved long-shot scans, NBA + NHL, +400 or longer, games not started (model data)."""
import os, sys; sys.path.insert(0, os.getcwd())
from datetime import datetime, timezone
import long_shots_scan as S
now = datetime.now(timezone.utc)
for sp in ("NHL",):
    sv = S.load(sp, "2026-12-04")
    print("SCAN", sp, (sv or {}).get("at"), len(S.sorted_rows(sv)))
    for r in S.sorted_rows(sv):
        try:
            pr = float(r.get("price") or 0)
        except (TypeError, ValueError):
            continue
        if pr < 400:
            continue
        print("LS", sp, "|", r.get("time"), "|", r.get("pick") or f"{r.get('player')} {r.get('market')} {r.get('side')} {r.get('line')}",
              "|", f"{pr:+.0f}", "|", r.get("book_name") or r.get("bookmaker") or "", "| honest", r.get("chance") or r.get("honest"),
              "| book", r.get("implied") or r.get("book"), "| value", r.get("value") or r.get("edge"), "| agrees", S.agrees(r), "|", r.get("game"))
import injury_check as IC
for nm in ("Joel Embiid", "Stephon Castle", "VJ Edgecombe", "LeBron James"):
    try:
        print("INJ", nm, IC.status("NBA", nm))
    except Exception as e:
        print("INJ", nm, "err", type(e).__name__)
