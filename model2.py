"""Court Vision – prediction engine 2.0.
Adds role/usage/minutes/rest/pace features on top of model.py and a gradient-boosting model (scikit-learn),
then blends it with the linear model. Honest walk-forward test: for every round of E2024–E2026, train only
on games before that round. Writes data/model2_backtest.json and data/model2_choice.json ({"w": blend weight}).
Usage (Mac): .venv/bin/python model2.py
"""
import json, os, time
import numpy as np
import pandas as pd
import model as M
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = M.HERE; D = os.path.join(HERE, "data")
EXTRA = ["min_ewm3", "min_std5", "usage5", "ast5", "reb5", "tov5", "pf5", "fd5", "stl_blk5", "rest_days", "games7",
         "t_pace5", "o_pace5", "blowout", "starter_last"]


def add_extra(df, p):
    """extra features from the raw box scores (all shifted = past games only)"""
    raw = df[df["minutes"] > 0].copy()
    raw["usage"] = (raw["fg2a"] + raw["fg3a"] + 0.44 * raw["fta"] + raw["tov"]) / raw["minutes"].clip(lower=1)
    raw["stl_blk"] = raw["stl"] + raw["blk"]
    raw = raw.sort_values(["player_id", "date", "game_code"])
    g = raw.groupby("player_id")
    out = raw[["season", "game_code", "player_id"]].copy()
    ew = lambda col, span: g[col].shift(1).groupby(raw["player_id"]).transform(lambda s: s.ewm(span=span, min_periods=1).mean())
    out["min_ewm3"] = ew("minutes", 3)
    out["min_std5"] = g["minutes"].shift(1).groupby(raw["player_id"]).transform(lambda s: s.rolling(5, min_periods=2).std())
    for col, name in (("usage", "usage5"), ("ast", "ast5"), ("reb", "reb5"), ("tov", "tov5"), ("pf", "pf5"), ("fd", "fd5"), ("stl_blk", "stl_blk5")):
        out[name] = ew(col, 5)
    dts = pd.to_datetime(raw["date"])
    out["rest_days"] = (dts - dts.groupby(raw["player_id"]).shift(1)).dt.days.clip(upper=14)
    # games in the previous 7 days (fatigue in double-round weeks)
    def g7(s):
        s = pd.to_datetime(s).values.astype("datetime64[D]").astype(int)
        return pd.Series([int(((s[:i] >= s[i] - 7) & (s[:i] < s[i])).sum()) for i in range(len(s))])
    out["games7"] = raw.groupby("player_id")["date"].transform(lambda s: g7(s).values)
    out["starter_last"] = g["starter"].shift(1)
    # team pace proxy: possessions ≈ FGA + 0.44·FTA + TOV, per team-game, EWM of past games
    tg = df.groupby(["season", "game_code", "team", "opponent", "date"])[["fg2a", "fg3a", "fta", "tov"]].sum().reset_index()
    tg["poss"] = tg["fg2a"] + tg["fg3a"] + 0.44 * tg["fta"] + tg["tov"]
    tg = tg.sort_values(["team", "date"])
    tg["pace5"] = tg.groupby("team")["poss"].transform(lambda s: s.shift(1).ewm(span=5, min_periods=1).mean())
    tm = df.drop_duplicates(["season", "game_code", "team"])[["season", "game_code", "team", "date", "team_score", "opp_score"]].sort_values(["team", "date"])
    tm["mg5"] = (tm["team_score"] - tm["opp_score"]).groupby(tm["team"]).transform(lambda s: s.shift(1).ewm(span=8, min_periods=1).mean())
    p = p.merge(out, on=["season", "game_code", "player_id"], how="left")
    p = p.merge(tg[["season", "game_code", "team", "pace5"]].rename(columns={"pace5": "t_pace5"}), on=["season", "game_code", "team"], how="left")
    p = p.merge(tg[["season", "game_code", "team", "pace5"]].rename(columns={"team": "opponent", "pace5": "o_pace5"}), on=["season", "game_code", "opponent"], how="left")
    p = p.merge(tm[["season", "game_code", "team", "mg5"]], on=["season", "game_code", "team"], how="left")
    p = p.merge(tm[["season", "game_code", "team", "mg5"]].rename(columns={"team": "opponent", "mg5": "o_mg5"}), on=["season", "game_code", "opponent"], how="left")
    p["blowout"] = (p["mg5"] - p["o_mg5"]).abs()
    return p


def gbm():
    return HistGradientBoostingRegressor(max_iter=350, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=60,
                                         l2_regularization=1.0, random_state=7)


def walk_forward(p, from_year=2024, every=3):
    feats_lin = M.FEATURES + M.HUMAN; feats_g = feats_lin + EXTRA
    d = p[p["n_prev"] >= 3].copy()
    med = d[feats_lin].median(numeric_only=True); d[feats_lin] = d[feats_lin].fillna(med)
    d["key"] = d["season_year"] * 100 + d["round"]
    keys = sorted(k for k in d["key"].unique() if k // 100 >= from_year)
    res, model, beta, last_fit = [], None, None, None
    for i, k in enumerate(keys):
        train, test = d[d["key"] < k], d[d["key"] == k]
        if len(train) < 3000 or test.empty:
            continue
        if model is None or i % every == 0:
            beta = M.fit(train[feats_lin].values, train["s5_pts"].values)
            model = gbm().fit(train[feats_g].values, train["s5_pts"].values)
        res.append(test.assign(pred_lin=M.predict(beta, test[feats_lin].values), pred_gbm=model.predict(test[feats_g].values)))
    return pd.concat(res)


def score(r, col):
    err = r["s5_pts"] - r[col]
    sp = r.groupby("key").apply(lambda g: g[col].rank().corr(g["s5_pts"].rank())).mean()
    top = r.groupby("key").apply(lambda g: g.nlargest(15, col)["s5_pts"].mean()).mean()   # quality of the top picks
    return {"MAE": round(float(err.abs().mean()), 3), "rank_corr": round(float(sp), 4), "top15_actual": round(float(top), 2)}


if __name__ == "__main__":
    t0 = time.time()
    df = M.load(); p = M.build_features(df); p = add_extra(df, p)
    r = walk_forward(p)
    # choose the blend weight on the first part (E2024), report on the rest (E2025–E2026) = honest
    tune, hold = r[r["season_year"] < 2025], r[r["season_year"] >= 2025]
    best_w, best = 0.0, None
    for w in np.linspace(0, 1, 11):
        m = (tune["s5_pts"] - (w * tune["pred_gbm"] + (1 - w) * tune["pred_lin"])).abs().mean()
        if best is None or m < best:
            best_w, best = float(w), m
    for x in (tune, hold, r):
        x["pred_blend"] = best_w * x["pred_gbm"] + (1 - best_w) * x["pred_lin"]
    out = {"blend_w_gbm": best_w, "rows": int(len(r)), "seconds": round(time.time() - t0),
           "holdout_E2025_E2026": {c: score(hold, c) for c in ("pred_lin", "pred_gbm", "pred_blend")},
           "E2026_only": {c: score(r[r["season_year"] == 2026], c) for c in ("pred_lin", "pred_gbm", "pred_blend")}}
    json.dump(out, open(os.path.join(D, "model2_backtest.json"), "w"), indent=1)
    lin, bl = out["holdout_E2025_E2026"]["pred_lin"], out["holdout_E2025_E2026"]["pred_blend"]
    use = bl["MAE"] < lin["MAE"] and bl["rank_corr"] >= lin["rank_corr"]
    json.dump({"use": bool(use), "w": best_w}, open(os.path.join(D, "model2_choice.json"), "w"))
    print(json.dumps(out, indent=1)); print("USE ENGINE 2.0:", use)
