"""Court Vision – full-system backtest.
Replays rounds A..B as if a manager had followed Court Vision: start with the model's best squad before round A,
then each round make up to 3 transfers using ONLY the pre-round prediction file (data/predictions_round<N>.csv),
and score with the REAL box scores under Sport5 rules (bench 50%, auto-sub at 100% for a starter who didn't play,
captain ×2, vice-captain takes over, coach ±(5+margin)).
Compares with your teams' real pace (friends league totals) and with the best possible lineup in hindsight.
Usage: python3 backtest_system.py [A] [B]   → data/backtest_system.json + backtest-system.md
"""
import glob, json, os, re, sys
import numpy as np
import pandas as pd
import optimizer as O

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")
MULT = {"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1}


def actuals(r):
    a = pd.read_csv(os.path.join(D, "player_games_E2026.csv")); a = a[a["round"] == r]
    g = a.drop_duplicates(["game_code", "team"])[["team", "team_score", "opp_score"]].copy()
    m = g["team_score"] - g["opp_score"]; g["coach_actual"] = m + 5 * np.sign(m)
    return a, g


def score_round(lineup, a, g):
    """actual Sport5 points of a 9-man lineup with roles, applying auto-sub and vice-captain"""
    act = lineup.merge(a[["team", "player", "s5_pts", "minutes"]], left_on=["team", "el_player"], right_on=["team", "player"], how="left")
    act = act.merge(g[["team", "coach_actual"]], on="team", how="left")
    act["played"] = act["minutes"].fillna(0) > 0
    act["pts"] = np.where(act["position"] == "Coach", act["coach_actual"].fillna(0), act["s5_pts"].fillna(0))
    total = 0.0
    starters = act[act["role"].isin(["קפטן", "חמישייה"])]; bench = act[act["role"] == "ספסל"].copy(); used = set()
    cap = starters[starters["role"] == "קפטן"]
    vice = starters[starters["role"] == "חמישייה"].sort_values("pred", ascending=False).head(1)
    cap_played = bool(len(cap)) and bool(cap["played"].iloc[0])
    for _, s in starters.iterrows():
        if s["played"]:
            mult = 2 if (s["role"] == "קפטן") or (not cap_played and len(vice) and s["s5_id"] == vice["s5_id"].iloc[0]) else 1
            total += mult * s["pts"]
        else:  # auto-sub: bench player of the same position comes in at 100%
            sub = bench[(bench["position"] == s["position"]) & bench["played"] & ~bench["s5_id"].isin(used)]
            if len(sub):
                used.add(sub["s5_id"].iloc[0]); total += sub["pts"].iloc[0]
    for _, b in bench.iterrows():
        if b["s5_id"] not in used:
            total += 0.5 * b["pts"]
    co = act[act["role"] == "מאמן"]; total += float(co["pts"].sum())
    pl = act[act["position"] != "Coach"]
    diag = {"dnp": int((~pl["played"]).sum()), "dnp_names": list(pl.loc[~pl["played"], "el_player"].fillna(pl["name"])),
            "pred_played": round(float((pl.loc[pl["played"], "pred"] * pl.loc[pl["played"], "role"].map(MULT)).sum()), 1),
            "act_played": round(float((pl.loc[pl["played"], "pts"] * pl.loc[pl["played"], "role"].map(MULT)).sum()), 1),
            "coach_pred": round(float(co["pred"].sum()), 1), "coach_act": round(float(co["pts"].sum()), 1)}
    return round(float(total), 1), diag


def shrink(p, k):
    """anti winner's-curse: pull each player's prediction toward the average of his position by factor k (1 = no change).
    Uncertain (short-history / wide-range) players are pulled harder."""
    if k >= 1:
        return p
    p = p.copy(); pl = (p["position"] != "Coach") & (p["pred"] > 0)
    mu = p[pl].groupby("position")["pred"].transform("mean")
    width = ((p.loc[pl, "high"] - p.loc[pl, "low"]) / p.loc[pl, "pred"].clip(lower=5)).fillna(2.0).clip(0.5, 3.0)
    kk = (k ** (width / width.median())).clip(0.3, 1.0)
    p.loc[pl, "pred"] = mu + kk * (p.loc[pl, "pred"] - mu)
    return p


def run(A=6, B=14, k=1.0, chase=0.25, write=False):
    rounds = [r for r in range(A, B + 1) if os.path.exists(os.path.join(D, f"predictions_round{r}.csv"))]
    cur, log, best_log = None, [], []
    for r in rounds:
        p = pd.read_csv(os.path.join(D, f"predictions_round{r}.csv"))
        p = shrink(p[p["pred"].notna()], k)
        a, g = actuals(r)
        if a.empty:
            continue
        # smart coach: cheap cap vs no cap, keep the higher expected total
        cands = []
        for cap in (7.0, 15.0):
            rec, _, st = O.solve(p.copy(), cur, None if cur is None else 3, chase, None, 0.0, cap)
            if st == "Optimal":
                cands.append((float((rec["pred"] * rec["role"].map(MULT)).sum()), rec))
        exp, rec = max(cands, key=lambda c: c[0])
        pts, diag = score_round(rec, a, g)
        moves = [] if cur is None else sorted(set(rec["s5_id"]) - set(cur))
        log.append({"round": r, "expected": round(exp, 1), "actual": pts, "transfers": len(moves),
                    "captain": rec.loc[rec["role"] == "קפטן", "el_player"].iloc[0] if (rec["role"] == "קפטן").any() else None, **diag})
        cur = list(rec["s5_id"])
        # hindsight best possible (same rules, any squad)
        bp = p.merge(a[["team", "player", "s5_pts"]], left_on=["team", "el_player"], right_on=["team", "player"], how="left").merge(g[["team", "coach_actual"]], on="team", how="left")
        bp["pred"] = np.where(bp["position"] == "Coach", bp["coach_actual"].fillna(-30), bp["s5_pts"].fillna(0))
        best, _, st = O.solve(bp, None, None, 0.0, None, 0.0, None)
        best_log.append(float((best["pred"] * best["role"].map(MULT)).sum()) if st == "Optimal" else None)
    L = json.load(open(sorted(glob.glob(os.path.join(HERE, "..", "materials", "friends-league-*.json")))[-1], encoding="utf-8"))
    pace = {t["name"].strip(): round(t["total"] / L["after_round"], 1) for t in L["teams"]}
    cv = [x["actual"] for x in log]
    out = {"rounds": log, "hindsight_best": [round(x, 1) if x else None for x in best_log],
           "cv_avg": round(float(np.mean(cv)), 1), "cv_total": round(float(np.sum(cv)), 1),
           "league_pace_per_round": pace, "n": len(cv)}
    if not write:
        return out
    json.dump(out, open(os.path.join(D, "backtest_system.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    md = ["# Court Vision – full-system backtest", "", f"Rounds {rounds[0]}–{rounds[-1]}, 3 transfers per round from round {rounds[0]+1}, pre-round predictions only, real Sport5 rules.", "",
          "| Round | Expected | Actual | Transfers | Captain | Best possible |", "|---|---|---|---|---|---|"]
    for x, b in zip(log, out["hindsight_best"]):
        md.append(f"| {x['round']} | {x['expected']} | {x['actual']} | {x['transfers']} | {x['captain']} | {b} |")
    md += ["", f"**Court Vision average: {out['cv_avg']} per round.** Friends league season pace per round: " + ", ".join(f"{k} {v}" for k, v in sorted(pace.items(), key=lambda kv: -kv[1]))]
    open(os.path.join(HERE, "backtest-system.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
    return out


def main(A=6, B=14):
    """grid over shrink k and style; the best setting is saved to data/selection.json and used live"""
    grid = []
    for k in (1.0, 0.85, 0.7, 0.55):
        for ch in (0.0, 0.25, 0.5):
            o = run(A, B, k, ch)
            grid.append({"k": k, "chase": ch, "avg": o["cv_avg"], "total": o["cv_total"]})
            print(f"k={k} chase={ch}: avg {o['cv_avg']}")
    best = max(grid, key=lambda g: g["avg"])
    json.dump({"grid": grid, "best": best, "baseline": next(g for g in grid if g["k"] == 1.0 and g["chase"] == 0.25)},
              open(os.path.join(D, "selection.json"), "w"), indent=1)
    run(A, B, best["k"], best["chase"], write=True)


if __name__ == "__main__":
    args = [int(x) for x in sys.argv[1:3]]
    main(*args) if args else main()
