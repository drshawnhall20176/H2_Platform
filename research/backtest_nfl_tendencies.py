"""
research/backtest_nfl_tendencies.py -- does the OPPONENT's effect on play calling improve team volume? (Nov 28)

Owner, Nov 28: does the model account for "the coaches' scheme or game plans ... frequencies of plays"? The props
already read each player's own volume (recency-weighted) and the spread's game script. What they can't see: some
defenses make every offense throw more (or run more plays) than it usually does.

Per team-game (regular season, nflreadpy play-by-play):
  baseline   = the team's mean over its prior <=8 games this season, scaled by the spread script the model uses
               (SCRIPT_PASS / SCRIPT_RUSH per point)
  opp_adj    = over the defense's prior games this season, the mean of (what offenses did vs it) - (those offenses'
               own baselines at the time); shrunk n / (n + K)
  candidate  = baseline + k * opp_adj
Fit K and k on 2023-2025, test on 2026 (held out). Metric: mean absolute error of dropbacks, rushes, plays.
Also the neutral-situation pass rate over expected (PROE) of the defense, as a second candidate.
"""
import sys
import numpy as np
import polars as pl
import nflreadpy as nfl

SCRIPT_PASS, SCRIPT_RUSH = 0.006, 0.008
N_FORM = 8


def team_games(seasons):
    pbp = nfl.load_pbp(seasons).filter((pl.col("season_type") == "REG") & pl.col("posteam").is_not_null())
    pbp = pbp.with_columns(neutral=((pl.col("wp") > 0.2) & (pl.col("wp") < 0.8) & (pl.col("qtr") <= 3)))
    g = (pbp.group_by(["season", "week", "game_id", "posteam", "defteam"])
            .agg(db=pl.col("pass").sum(), ru=pl.col("rush").sum(),
                 proe=pl.when(pl.col("neutral")).then(pl.col("pass_oe")).otherwise(None).mean())
            .with_columns(pl_=pl.col("db") + pl.col("ru")))
    sch = nfl.load_schedules(seasons).select(["game_id", "home_team", "away_team", "spread_line"])
    g = g.join(sch, on="game_id", how="left").with_columns(
        spread=pl.when(pl.col("posteam") == pl.col("home_team")).then(-pl.col("spread_line"))
                 .otherwise(pl.col("spread_line")))
    return g.sort(["season", "week"]).to_pandas()


def build(df):
    rows = []
    for season, sd in df.groupby("season"):
        hist = {}                                  # team -> list of (week, db, ru, pl, proe)
        resid = {}                                 # defense -> list of residuals (db, ru, pl)
        dproe = {}                                 # defense -> list of offense proe vs it
        for week, wd in sd.groupby("week"):
            snap = []
            for r in wd.itertuples():
                h = hist.get(r.posteam, [])[-N_FORM:]
                if len(h) < 3 or r.spread != r.spread:
                    snap.append((r, None))
                    continue
                b = {k: float(np.mean([x[i] for x in h])) for i, k in ((1, "db"), (2, "ru"), (3, "pl"))}
                b["db"] *= 1 + SCRIPT_PASS * r.spread
                b["ru"] *= 1 - SCRIPT_RUSH * r.spread
                b["pl"] = b["db"] + b["ru"]
                o = resid.get(r.defteam, [])
                rows.append({"season": season, "week": week, "team": r.posteam, "def": r.defteam,
                             "db": r.db, "ru": r.ru, "pl": r.pl_, "b_db": b["db"], "b_ru": b["ru"], "b_pl": b["pl"],
                             "n_def": len(o),
                             "o_db": float(np.mean([x[0] for x in o])) if o else 0.0,
                             "o_ru": float(np.mean([x[1] for x in o])) if o else 0.0,
                             "o_pl": float(np.mean([x[2] for x in o])) if o else 0.0,
                             "d_proe": float(np.nanmean(dproe.get(r.defteam) or [np.nan]))})
                snap.append((r, b))
            for r, b in snap:                      # after the week: update histories
                if b is not None:
                    resid.setdefault(r.defteam, []).append((r.db - b["db"], r.ru - b["ru"], r.pl_ - b["pl"]))
                hist.setdefault(r.posteam, []).append((week, r.db, r.ru, r.pl_, r.proe))
                if r.proe == r.proe:
                    dproe.setdefault(r.defteam, []).append(r.proe)
    import pandas as pd
    return pd.DataFrame(rows)


def mae(pred, act):
    return float(np.mean(np.abs(np.asarray(pred) - np.asarray(act))))


def evaluate(d, K, k, what):
    w = d["n_def"] / (d["n_def"] + K)
    pred = d["b_" + what] + k * w * d["o_" + what]
    return mae(pred, d[what])


def main():
    df = team_games([2023, 2024, 2025, 2026])
    d = build(df)
    d = d[d["n_def"] >= 2]
    train, test = d[d["season"] < 2026], d[d["season"] == 2026]
    print(f"team-games: train {len(train)}, test {len(test)}")
    for what in ("db", "ru", "pl"):
        base_tr, base_te = mae(train["b_" + what], train[what]), mae(test["b_" + what], test[what])
        best = min(((evaluate(train, K, k, what), K, k) for K in (2, 4, 6, 8, 12) for k in (0.25, 0.5, 0.75, 1.0)),
                   key=lambda x: x[0])
        _, K, k = best
        te = evaluate(test, K, k, what)
        print(f"{what}: baseline MAE train {base_tr:.3f} test {base_te:.3f} | with opponent effect (K={K}, k={k}) "
              f"train {best[0]:.3f} test {te:.3f}  -> test change {100 * (te - base_te) / base_te:+.2f}%")
    # defense PROE allowed as an alternative signal for dropbacks
    t2 = test.dropna(subset=["d_proe"])
    for c in (0.0, 0.5, 1.0, 1.5):
        pred = t2["b_db"] * (1 + c * t2["d_proe"] / 100)
        print(f"db with defense PROE x{c}: test MAE {mae(pred, t2['db']):.3f} (baseline {mae(t2['b_db'], t2['db']):.3f})")


if __name__ == "__main__":
    sys.exit(main())
