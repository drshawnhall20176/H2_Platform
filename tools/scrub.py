"""Dec 4 morning readiness (counts/sizes only)."""
import model_store as MS
import pick_ledger as PL
import official as OF
DAY = "2026-12-04"
for a in ("public", "owner"):
    m = MS.get_setting("memory:" + a, None) or {}
    print("mem", a, {k: m.get(k) for k in ("at", "rss_mb", "peak_mb", "clears")})
rows = OF.rows_between(DAY, DAY)
by = {}
for r in rows:
    by[r.get("sport")] = by.get(r.get("sport"), 0) + 1
print("official today", len(rows), by, "first kickoff", min((str(r.get("kickoff")) for r in rows), default=None))
print("discord today", sum(len(PL.rows("discord", s, DAY)) for s in ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")))
rs = MS.get_setting("rules:scoreboard", None) or {}
print("scoreboard", rs.get("day"), rs.get("at"), len(rs.get("rules") or []),
      [r["key"] for r in rs.get("rules") or [] if r["key"].endswith("|ALL")])
for k in ("morning_review:" + DAY, "daily_review:" + DAY):
    v = MS.get_setting(k, None)
    print(k, "saved" if v else "missing")
for sp in ("NBA", "NHL", "NCAAMB", "NFL", "NCAAF"):
    try:
        print(sp, "snapshot dates last", (MS.snapshot_dates(sp) or [None])[-1])
    except Exception as e:
        print(sp, "snapshot err", type(e).__name__)
