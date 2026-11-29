"""research/time_model_record.py -- which parts of Model Record take the 112 s (Nov 29)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def t(name, fn):
    t0 = time.time()
    try:
        v = fn()
        n = len(v) if hasattr(v, "__len__") else "-"
    except Exception as e:                                      # noqa: BLE001
        n = f"ERR {type(e).__name__}: {str(e)[:80]}"
    print(f"{name:40s} {time.time() - t0:7.1f}s  {n}", flush=True)


def main() -> int:
    import props_engine as PE
    import sports
    import model_record as MR
    import report_card as RC
    import pick_ledger as PL
    import money_scoreboard as MSB
    import picks_performance as PP
    from datetime import date, timedelta
    day = PE._et_today()
    live = [s.key for s in sports.enabled_sports() if sports.in_season(s.key)]
    proj = [k for k in live if sports.get(k).has_projections]
    for name in [n for n in dir(PP) if not n.startswith("_") and callable(getattr(PP, n))][:0]:
        pass
    end = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    for g in PP.GROUPS:
        t(f"picks_performance {g['key']}", lambda g=g: PP.ledger_picks(g["kind"], g["sports"], g["from"], end))
    t("report_card.card", lambda: RC.card(proj, today=day))
    t("pick_ledger.rule_records", lambda: PL.rule_records((date.fromisoformat(day) - timedelta(days=1)).isoformat()))
    t("money_scoreboard.scoreboard", lambda: MSB.scoreboard())
    t("model_record.props_table", lambda: MR.props_table(proj))
    t("model_record.lines_table", lambda: MR.lines_table([k for k in live if k in MR.LINE_LEAGUES]))
    t("model_record.line_history_table", lambda: MR.line_history_table(proj))
    return 0


if __name__ == "__main__":
    sys.exit(main())
