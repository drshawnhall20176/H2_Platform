"""Read-only: why the morning review graded 0 Price Edge rows and no pick'em boards (Nov 30 audit). Counts only."""
import collections
import ev_board as EV
import pickem as PK
import pickem_slip as PKS
import postgame as PG

for day in ("2026-11-29", "2026-11-28"):
    rows = [r for r in EV.load(day) if r.get("day") == day]
    print(f"[EV] {day}: {len(rows)} rows, graded already {sum(1 for r in rows if r.get('result'))}, "
          f"with game {sum(1 for r in rows if r.get('game'))}, sports {dict(collections.Counter(r.get('sport') for r in rows))}")
    todo = [r for r in rows if r.get("game") and not r.get("result")]
    by = collections.defaultdict(list)
    for r in todo:
        by[r["sport"]].append(r)
    for sp, xs in by.items():
        games = list(dict.fromkeys(PKS._teams(x["game"]) for x in xs if PKS._teams(x["game"])))
        try:
            res = PG.fetch_results(sp, day, games)
        except Exception as e:                                  # noqa: BLE001
            print(f"   {sp}: fetch_results failed {type(e).__name__}: {str(e)[:120]}")
            continue
        found = sum(1 for g in games if res.get(g))
        final = sum(1 for g in games if (res.get(g) or {}).get("final"))
        print(f"   {sp}: {len(games)} games asked, {found} found, {final} final; keys sample {list(res)[:2]} asked sample {games[:2]}")
    for app in PK.APPS:
        rec = PKS.board(app, day)
        if rec:
            first = list((rec.get("first") or {}).values())
            print(f"[PICKEM] {app} {day}: {len(first)} first lines, graded={bool(rec.get('graded'))}, "
                  f"sports {dict(collections.Counter(x.get('sport') for x in first))}, game sample {[x.get('game') for x in first[:2]]}")
        else:
            print(f"[PICKEM] {app} {day}: no saved board")
