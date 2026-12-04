"""Dec 4: how the MODEL's public ledgers graded on Dec 3 (counts only; model picks, never the owner's bets)."""
import pick_ledger as PL
import official as OF
import discord_picks as DP

DAY = "2026-12-03"
SP = ("NBA", "NHL", "NFL", "NCAAF", "NCAAMB", "WNBA")


def agg(rs):
    w = sum(r.get("result") == "win" for r in rs); l_ = sum(r.get("result") == "loss" for r in rs)
    v = sum(r.get("result") in ("void", "push") for r in rs)
    return f"{w}-{l_} void {v} open {len(rs) - w - l_ - v}" + (f" hit {w / (w + l_):.0%}" if w + l_ else "")


for kind, sports in (("official", SP), ("discord", SP), ("money", SP), ("games", SP), ("cand", SP),
                     ("strong", ("ALL",)), ("hot", ("ALL",))):
    allr = []
    for sp in sports:
        rs = PL.rows(kind, sp, DAY)
        if rs:
            print(f"{kind:9s} {sp:7s} n={len(rs):3d}  {agg(rs)}")
            allr += rs
    print(f"{kind:9s} TOTAL   n={len(allr):3d}  {agg(allr)}")
    if kind == "official":
        s = OF.summarize(allr)
        print("  official summary:", {k: v for k, v in s.items() if not isinstance(v, (list, dict))})
        lanes = {}
        for r in allr:
            lanes.setdefault(r.get("lane"), []).append(r)
        for ln, rs in lanes.items():
            print(f"  lane {ln}: {agg(rs)}")
    if kind == "discord":
        s = DP.summarize(allr)
        for a in ("keep", "flip", "swap"):
            print(f"  {a}: {s['by'][a]}")
        for c in DP.LABELS:
            print(f"  {c}: {s['label'][c]}")
    print()
off = OF.summarize(OF.rows_between(OF.BASELINE_DAY, DAY))
print("official to date:", {k: v for k, v in off.items() if not isinstance(v, (list, dict))})
