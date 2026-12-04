"""Dec 4: are the money/games/strong/hot ledgers still being written? (counts only)"""
import pick_ledger as PL
import model_store as MS
SP = ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB")
for day in ("2026-11-28", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"):
    out = []
    for kind, sps in (("money", SP), ("games", SP), ("strong", ("ALL",)), ("hot", ("ALL",)), ("official", SP)):
        out.append(f"{kind}={sum(len(PL.rows(kind, s, day)) for s in sps)}")
    print(day, " ".join(out))
print("KEY", PL.KEY)
