"""Dec 3: the official record's NBA picks for Dec 2 (public model data, shown on the members' site)."""
import official as OF
rows = [r for r in OF.rows_between("2026-12-02", "2026-12-02") if r.get("sport") == "NBA"]
print("NBA official picks Dec 2:", len(rows))
for r in sorted(rows, key=lambda r: (r.get("player") or "", r.get("market") or "")):
    print(f"{r.get('player')} | {r.get('market')} | {r.get('side')} {r.get('line')} | {r.get('app') or r.get('book')} "
          f"| {r.get('price')} | chance {r.get('chance')} | {r.get('result') or 'open'} | seen {str(r.get('first_seen'))[11:16]}")
