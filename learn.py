"""Court Vision – learning loop.
For every played round that has a pre-round prediction file (data/predictions_round<N>.csv):
  • model vs reality (MAE, bias, rank correlation, % inside the range, coaches)
  • the model's best lineup vs the best possible lineup in hindsight (both under Sport5 rules)
  • your real squads (data/squad_history.csv, if logged) vs the recommendation
Then fits a small per-position calibration (actual ≈ a + b·pred), keeps it only if it beats the raw model
on leave-one-round-out, and writes data/learning.json (+ learning-report.md). predict_next.py applies it.
Usage: python3 learn.py
"""
import glob, json, os, re
import numpy as np
import pandas as pd
import optimizer as O

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")
MULT = {"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1}


def actual_table():
    a = pd.read_csv(os.path.join(D, "player_games_E2026.csv"))
    g = a.drop_duplicates(["round", "game_code", "team"])[["round", "team", "team_score", "opp_score"]].copy()
    diff = g["team_score"] - g["opp_score"]
    g["coach_actual"] = diff + 5 * np.sign(diff)
    return a, g


def round_eval(r, a, g):
    pred = pd.read_csv(os.path.join(D, f"predictions_round{r}.csv"))
    act = a[a["round"] == r][["team", "player", "s5_pts", "minutes"]]
    if act.empty:
        return None, None
    pl = pred[pred["position"] != "Coach"].merge(act, left_on=["team", "el_player"], right_on=["team", "player"], how="left")
    played_teams = set(act["team"])
    pl = pl[pl["team"].isin(played_teams)].copy()
    pl["actual"] = pl["s5_pts"].fillna(0.0)                       # not dressed = 0 points
    co = pred[pred["position"] == "Coach"].merge(g[g["round"] == r][["team", "coach_actual"]], on="team", how="inner")
    co["actual"] = co["coach_actual"]
    ev = pl[pl["el_player"].notna() & ((pl["pred"] > 0) | (pl["actual"] != 0))]
    played = ev[ev["minutes"].fillna(0) > 0]
    err = ev["actual"] - ev["pred"]
    row = {"round": int(r), "n": int(len(ev)), "mae": round(float(err.abs().mean()), 2), "bias": round(float(err.mean()), 2),
           "rank_corr": round(float(played["pred"].rank().corr(played["actual"].rank())), 3) if len(played) > 5 else None,
           "in_range": round(float(((played["actual"] >= played["low"]) & (played["actual"] <= played["high"])).mean()), 3) if len(played) else None,
           "coach_mae": round(float((co["actual"] - co["pred"]).abs().mean()), 1) if len(co) else None,
           "coach_dir": round(float((np.sign(co["pred"]) == np.sign(co["actual"])).mean()), 3) if len(co) else None}
    for pos in ("G", "F", "C"):
        e = ev[ev["position"] == pos]
        row[f"bias_{pos}"] = round(float((e["actual"] - e["pred"]).mean()), 2) if len(e) else None
    # lineups under the real rules: model's pick vs the hindsight best
    pool = pd.concat([ev[["s5_id", "name", "team_id", "team", "position", "price_m", "pred", "low", "high", "actual"]],
                      co[["s5_id", "name", "team_id", "team", "position", "price_m", "pred", "actual"]]], ignore_index=True)
    try:
        mod, _, st1 = O.solve(pool.copy(), coach_max_price=None)
        best_df = pool.copy(); best_df["pred"] = best_df["actual"]
        best, _, st2 = O.solve(best_df, coach_max_price=None)
        if st1 == "Optimal" and st2 == "Optimal":
            row["model_lineup_pred"] = round(float((mod["pred"] * mod["role"].map(MULT)).sum()), 1)
            row["model_lineup_actual"] = round(float((mod["actual"] * mod["role"].map(MULT)).sum()), 1)
            row["best_possible"] = round(float((best["actual"] * best["role"].map(MULT)).sum()), 1)
    except Exception as ex:  # solver problems should not stop the report
        row["lineup_error"] = str(ex)[:80]
    misses = ev.assign(err=err).reindex(err.abs().sort_values(ascending=False).index).head(6)
    row["misses"] = [{"name": m["name"], "el": m["el_player"], "pred": round(float(m["pred"]), 1), "actual": float(m["actual"])} for _, m in misses.iterrows()]
    return row, ev.assign(round=r)


def fit_calibration(allev):
    """per position: actual ≈ a + b·pred, shrunk halfway to identity; kept only if it wins leave-one-round-out."""
    def fit(d):
        cal = {}
        for pos in ("G", "F", "C"):
            e = d[d["position"] == pos]
            if len(e) < 40:
                cal[pos] = {"a": 0.0, "b": 1.0}; continue
            b, a = np.polyfit(e["pred"], e["actual"], 1)
            cal[pos] = {"a": round(float(0.5 * a), 3), "b": round(float(1 + 0.5 * (b - 1)), 3)}
        return cal
    def apply(d, cal):
        return d.apply(lambda r: cal[r["position"]]["a"] + cal[r["position"]]["b"] * r["pred"] if r["pred"] > 0 else 0.0, axis=1)
    rounds = sorted(allev["round"].unique()); raw, adj = [], []
    for r in rounds:
        tr, te = allev[allev["round"] != r], allev[allev["round"] == r]
        if tr["round"].nunique() < 2:
            continue
        c = fit(tr)
        raw.append((te["actual"] - te["pred"]).abs().mean()); adj.append((te["actual"] - apply(te, c)).abs().mean())
    cal = fit(allev)
    mae_raw, mae_adj = (float(np.mean(raw)), float(np.mean(adj))) if raw else (None, None)
    use = bool(raw) and mae_adj < mae_raw * 0.99
    return {"by_position": cal, "applied": use, "loo_mae_raw": None if mae_raw is None else round(mae_raw, 3),
            "loo_mae_calibrated": None if mae_adj is None else round(mae_adj, 3), "rounds": [int(x) for x in rounds]}


def user_vs_model(a, g):
    """your real squads (logged each round) vs the recommendation, in actual points"""
    f = os.path.join(D, "squad_history.csv")
    if not os.path.exists(f):
        return []
    h = pd.read_csv(f); out = []
    for _, s in h.iterrows():
        r = int(s["round"]); pf = os.path.join(D, f"predictions_round{r}.csv")
        if not os.path.exists(pf) or a[a["round"] == r].empty:
            continue
        pred = pd.read_csv(pf); ids = [int(x) for x in str(s["s5_ids"]).split(",")]
        act = a[a["round"] == r][["team", "player", "s5_pts"]]
        p = pred.merge(act, left_on=["team", "el_player"], right_on=["team", "player"], how="left")
        p = p.merge(g[g["round"] == r][["team", "coach_actual"]], on="team", how="left")
        p["actual"] = np.where(p["position"] == "Coach", p["coach_actual"], p["s5_pts"]).astype(float)
        p["actual"] = p["actual"].fillna(0.0)
        mine = p[p["s5_id"].isin(ids)].copy()
        try:
            arr, _, _ = O.solve(mine.copy(), coach_max_price=None)          # best arrangement of your 9 by the model
            out.append({"round": r, "team": s["team"], "your_pred": round(float((arr["pred"] * arr["role"].map(MULT)).sum()), 1),
                        "your_actual_est": round(float((arr["actual"] * arr["role"].map(MULT)).sum()), 1),
                        "rec_actual": None})
        except Exception:
            pass
    return out


def main():
    a, g = actual_table()
    files = sorted(glob.glob(os.path.join(D, "predictions_round[0-9]*.csv")), key=lambda x: int(re.findall(r"\d+", os.path.basename(x))[0]))
    played_rounds = set(a["round"].unique())
    rows, evs = [], []
    for f in files:
        r = int(re.findall(r"\d+", os.path.basename(f))[0])
        if r not in played_rounds:
            continue
        row, ev = round_eval(r, a, g)
        if row:
            rows.append(row); evs.append(ev)
    if not rows:
        print("no played rounds with predictions yet"); return
    allev = pd.concat(evs, ignore_index=True)
    cal = fit_calibration(allev)
    json.dump(cal, open(os.path.join(D, "calibration.json"), "w"), indent=1)
    lessons = []; lessons_en = []
    last = rows[-1]
    for pos, he in (("G", "גארדים"), ("F", "פורוורדים"), ("C", "סנטרים")):
        b = np.mean([r[f"bias_{pos}"] for r in rows if r.get(f"bias_{pos}") is not None])
        if abs(b) >= 1.0:
            lessons.append(f"ה{he} {'מקבלים יותר' if b > 0 else 'מקבלים פחות'} ממה שהמודל צופה (בממוצע {b:+.1f} למחזור)")
            lessons_en.append(f"{ {'G': 'Guards', 'F': 'Forwards', 'C': 'Centers'}[pos] } score {'more' if b > 0 else 'less'} than predicted ({b:+.1f} per player per round)")
    eff = [r["model_lineup_actual"] / r["best_possible"] for r in rows if r.get("best_possible")]
    if eff:
        lessons.append(f"ההרכב של המודל השיג בממוצע {np.mean(eff):.0%} מהמקסימום האפשרי בדיעבד")
        lessons_en.append(f"The model's lineup reached {np.mean(eff):.0%} of the best possible score in hindsight")
    cd = [r["coach_dir"] for r in rows if r.get("coach_dir") is not None]
    if cd:
        lessons.append(f"כיוון ניצחון/הפסד של המאמנים נכון ב-{np.mean(cd):.0%} מהמשחקים")
        lessons_en.append(f"Coach win/loss calls were right in {np.mean(cd):.0%} of games (now boosted by bookmaker odds)")
    lessons.append("כיול לפי עמדה " + ("הופעל – משפר את הדיוק" if cal["applied"] else "לא הופעל – לא שיפר את הדיוק בבדיקה"))
    lessons_en.append("Position calibration " + ("is on – it improves accuracy" if cal["applied"] else "is off – it didn't improve accuracy in testing"))
    out = {"rounds": rows, "calibration": cal, "lessons": lessons, "lessons_en": lessons_en, "you": user_vs_model(a, g), "updated": pd.Timestamp.now().isoformat(timespec="minutes")}
    json.dump(out, open(os.path.join(D, "learning.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    md = ["# Court Vision – דוח למידה", "", f"עודכן: {out['updated']}", "", "| מחזור | MAE | הטיה | מתאם דירוג | בטווח | הרכב המודל (בפועל) | מקסימום בדיעבד | מאמנים: כיוון |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['round']} | {r['mae']} | {r['bias']:+} | {r['rank_corr']} | {r['in_range']} | {r.get('model_lineup_actual','')} | {r.get('best_possible','')} | {r.get('coach_dir','')} |")
    md += ["", "## לקחים", *[f"- {l}" for l in lessons]]
    open(os.path.join(HERE, "learning-report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
