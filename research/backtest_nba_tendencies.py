"""
research/backtest_nba_tendencies.py -- pace and defensive style vs the NBA player props (Nov 28).

Owner, Nov 28 ("yes but also interested in NBA"): does a coach's scheme -- pace, what a defense concedes -- add to the
projections? Data: ESPN box scores via sportsdataverse (GitHub releases), seasons 2025 + 2026 to fit, 2027 (this
season, Oct 2026 on) held out. Per player-game, only games before it count:
  B1  per-minute rate (last 10) x his minutes (last 10)
  B2  B1 x what tonight's defense allows to his position per game vs league (shrunk n/(n+8)) -- like today's model
  P   B2 with the defense number per POSSESSION, times the game's expected pace (team + opp - league)
  S   B2 x the defense's style for the stat (threes: 3PA it allows per possession; assists: assists per made shot
      it allows), shrunk -- on top of B2
Metric: mean absolute error, and how often each candidate is closer than B2.
"""
import sys
import numpy as np
import pandas as pd

D = sys.argv[1] if len(sys.argv) > 1 else "."
STATS = {"points": "pts", "rebounds": "reb", "assists": "ast", "three_point_field_goals_made": "fg3m"}
N_FORM, K_DEF, K_STY, MIN_MIN = 10, 8, 10, 15


def pos(p):
    p = str(p or "")
    return "C" if p == "C" else "G" if "G" in p else "F" if p else None


def load(season):
    pb = pd.read_parquet(f"{D}/player_box_{season}.parquet")
    tb = pd.read_parquet(f"{D}/team_box_{season}.parquet")
    pb = pb[(pb["season_type"] == 2) & (~pb["did_not_play"].fillna(False)) & pb["minutes"].notna()].copy()
    tb = tb[tb["season_type"] == 2].copy()
    tb["poss"] = tb["field_goals_attempted"] - tb["offensive_rebounds"] + tb["total_turnovers"] + 0.44 * tb["free_throws_attempted"]
    opp = tb[["game_id", "team_id", "poss", "three_point_field_goals_attempted", "assists", "field_goals_made"]].rename(
        columns={"team_id": "opponent_team_id", "poss": "opp_poss", "three_point_field_goals_attempted": "opp_3pa",
                 "assists": "opp_ast", "field_goals_made": "opp_fgm"})
    tb = tb.merge(opp, on=["game_id", "opponent_team_id"], how="left")
    tb["pace"] = (tb["poss"] + tb["opp_poss"]) / 2
    pb["pos"] = pb["athlete_position_abbreviation"].map(pos)
    pb = pb[pb["pos"].notna()]
    return pb.sort_values("game_date_time"), tb.sort_values("game_date_time")


def run(season):
    pb, tb = load(season)
    rows = []
    games = sorted(pb["game_date"].unique())
    team_hist = {}          # team -> list of (pace, 3pa_allowed_per_poss, ast_per_fgm_allowed)
    def_pos = {}            # (defense, pos) -> {stat: [per game], "poss": [opp poss]}
    pl_hist = {}            # athlete -> list of (min, stats)
    lg = {"pace": [], "3pa": [], "astr": [], "pos": {}}
    tb_by_date = {d: g for d, g in tb.groupby("game_date")}
    for day in games:
        dg = pb[pb["game_date"] == day]
        tdg = tb_by_date.get(day, tb.iloc[0:0])
        lg_pace = np.mean(lg["pace"][-600:]) if len(lg["pace"]) > 50 else None
        lg_3pa = np.mean(lg["3pa"][-600:]) if len(lg["3pa"]) > 50 else None
        lg_astr = np.mean(lg["astr"][-600:]) if len(lg["astr"]) > 50 else None
        for r in dg.itertuples():
            h = pl_hist.get(r.athlete_id, [])[-N_FORM:]
            if len(h) < 5 or lg_pace is None:
                continue
            mins = np.mean([x[0] for x in h])
            if mins < MIN_MIN:
                continue
            th = team_hist.get(r.team_id, [])[-N_FORM:]
            oh = team_hist.get(r.opponent_team_id, [])[-N_FORM:]
            dp = def_pos.get((r.opponent_team_id, r.pos))
            if len(th) < 5 or len(oh) < 5 or not dp or len(dp["poss"]) < 3:
                continue
            t_pace, o_pace = np.mean([x[0] for x in th]), np.mean([x[0] for x in oh])
            exp_pace = t_pace + o_pace - lg_pace
            n = len(dp["poss"][-N_FORM:])
            w = n / (n + K_DEF)
            for col, s in STATS.items():
                rate = sum(x[1][s] for x in h) / sum(x[0] for x in h)
                b1 = rate * mins
                lgp = lg["pos"].get((r.pos, s))
                if not lgp or len(lgp) < 50:
                    continue
                lg_pg = np.mean(lgp[-900:])
                allowed = np.mean(dp[s][-N_FORM:])
                f_game = 1 + w * (allowed / lg_pg - 1) if lg_pg else 1
                b2 = b1 * f_game
                # per possession: what it allows per possession, scaled to tonight's expected pace
                allowed_pp = np.mean(np.array(dp[s][-N_FORM:]) / np.array(dp["poss"][-N_FORM:]))
                lg_pp = lg_pg / lg_pace
                f_pace = (1 + w * (allowed_pp / lg_pp - 1)) * (exp_pace / t_pace)
                p = b1 * f_pace
                sty = 1.0
                if s == "fg3m" and lg_3pa:
                    v = np.mean([x[1] for x in oh])
                    sty = 1 + (len(oh) / (len(oh) + K_STY)) * (v / lg_3pa - 1)
                elif s == "ast" and lg_astr:
                    v = np.mean([x[2] for x in oh])
                    sty = 1 + (len(oh) / (len(oh) + K_STY)) * (v / lg_astr - 1)
                rows.append({"stat": s, "actual": getattr(r, col), "b1": b1, "b2": b2, "p": p, "s": b2 * sty,
                             "ps": p * sty})
        # after the day: update histories
        for r in tdg.itertuples():
            ast_r = r.opp_ast / r.opp_fgm if r.opp_fgm else np.nan
            team_hist.setdefault(r.team_id, []).append((r.pace, r.opp_3pa / r.opp_poss, ast_r))
            lg["pace"].append(r.pace); lg["3pa"].append(r.opp_3pa / r.opp_poss)
            if ast_r == ast_r:
                lg["astr"].append(ast_r)
        pos_tot = dg.groupby(["opponent_team_id", "pos", "game_id"])[list(STATS)].sum().reset_index()
        poss_of = {(g.game_id, g.team_id): g.poss for g in tdg.itertuples()}
        for g in pos_tot.itertuples():
            team = dg[(dg["game_id"] == g.game_id) & (dg["opponent_team_id"] == g.opponent_team_id)]["team_id"]
            if team.empty:
                continue
            ps = poss_of.get((g.game_id, team.iloc[0]))
            if not ps:
                continue
            e = def_pos.setdefault((g.opponent_team_id, g.pos), {"poss": [], **{s: [] for s in STATS.values()}})
            e["poss"].append(ps)
            for col, s in STATS.items():
                v = getattr(g, col)
                e[s].append(v)
                lg["pos"].setdefault((g.pos, s), []).append(v)
        for r in dg.itertuples():
            pl_hist.setdefault(r.athlete_id, []).append(
                (float(r.minutes), {s: float(getattr(r, c)) for c, s in STATS.items()}))
    return pd.DataFrame(rows)


def report(d, label):
    print(f"--- {label}: {len(d)} player-stat games")
    for s, g in d.groupby("stat"):
        base = np.mean(np.abs(g["b2"] - g["actual"]))
        out = [f"{s:5} B2 {base:.3f}"]
        for c in ("b1", "p", "s", "ps"):
            m = np.mean(np.abs(g[c] - g["actual"]))
            closer = np.mean(np.abs(g[c] - g["actual"]) < np.abs(g["b2"] - g["actual"]))
            out.append(f"{c.upper()} {m:.3f} ({100 * (m - base) / base:+.2f}%, closer {closer:.0%})")
        print(" | ".join(out))


if __name__ == "__main__":
    for season, label in ((2025, "fit 2024-25"), (2026, "fit 2025-26"), (2027, "HELD OUT 2026-27")):
        report(run(season), label)
