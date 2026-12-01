"""מנוע חיזוי – גרסה 1.
בונה פיצ'רים לכל שחקן-משחק רק מנתוני עבר (בלי דליפה), מאמן רגרסיה ליניארית ומריץ backtest מתגלגל.
שימוש: python3 model.py   (קורא את כל data/player_games_*.csv)
דורש: pandas, numpy
"""
import glob, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DERBIES = {frozenset(p) for p in [("OLY", "PAN"), ("TEL", "HTA"), ("RED", "PAR"), ("MAD", "BAR"),
                                   ("ULK", "IST"), ("ULK", "BES"), ("IST", "BES"), ("MUN", "ALB")]}
SHRINK_K = 8          # כיווץ: כמה "משחקים מדומים" של ממוצע 0 מוסיפים לאפקט מול יריבה
HUMAN_BONUS_W = 1.0   # משקל הגורם האנושי (נקבע ב-backtest; לפי ההחלטה – תמיד חיובי וקטן)


def load():
    files = sorted(glob.glob(os.path.join(HERE, "data", "player_games_*.csv")))
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["date"] = pd.to_datetime(df["date"])
    df["season_year"] = df["season"].str[1:].astype(int)
    return df.sort_values(["date", "game_code"]).reset_index(drop=True)


def team_form(df):
    """מאזן כל קבוצה לפני כל משחק (באותה עונה) – לזיהוי קרב ישיר ומאבק פלייאוף."""
    g = df.drop_duplicates(["season", "game_code", "team"])[["season", "game_code", "date", "round", "phase", "team", "win"]]
    g = g.sort_values(["season", "date", "game_code"])
    g["wins_before"] = g.groupby(["season", "team"])["win"].cumsum() - g["win"]
    g["games_before"] = g.groupby(["season", "team"]).cumcount()
    g["wpct_before"] = (g["wins_before"] / g["games_before"]).where(g["games_before"] > 0, 0.5)
    # דירוג לפני המחזור
    g["rank_before"] = g.groupby(["season", "round"])["wpct_before"].rank(ascending=False, method="min")
    return g[["season", "game_code", "team", "wpct_before", "games_before", "rank_before"]]


def build_features(df):
    df = df.copy()
    df["played"] = (df["minutes"] > 0).astype(int)
    p = df[df["played"] == 1].copy()
    p = p.sort_values(["player_id", "date", "game_code"])
    gp = p.groupby("player_id")
    sh = gp["s5_pts"].shift(1)
    # --- פורמה ומגמה (רק משחקי עבר) ---
    for span in (3, 5, 10):
        p[f"ewm{span}"] = sh.groupby(p["player_id"]).transform(lambda s: s.ewm(span=span, min_periods=1).mean())
    p["career_mean"] = sh.groupby(p["player_id"]).transform(lambda s: s.expanding().mean())
    p["season_mean"] = gp["s5_pts"].transform(lambda s: s.shift(1).expanding().mean()) \
        if False else p.groupby(["player_id", "season"])["s5_pts"].transform(lambda s: s.shift(1).expanding().mean())
    p["min_last"] = gp["minutes"].shift(1)  # דקות במשחק הקודם – תופס מהר שינוי תפקיד (למשל חתימה חדשה בעמדה)
    p["min_ewm5"] = gp["minutes"].shift(1).groupby(p["player_id"]).transform(lambda s: s.ewm(span=5, min_periods=1).mean())
    p["pts_per_min"] = (p["career_mean"] / p.groupby("player_id")["minutes"].shift(1).groupby(p["player_id"]).transform(lambda s: s.expanding().mean())).replace([np.inf, -np.inf], np.nan)

    def slope(s):
        # שיפוע רגרסיה על 5 משחקים אחרונים, בנוסחה סגורה (מהיר)
        w = np.array([-2, -1, 0, 1, 2]) / 10.0
        return s.rolling(5).apply(lambda y: float(np.dot(w, y)), raw=True)
    p["trend5"] = sh.groupby(p["player_id"]).transform(slope)
    p["n_prev"] = gp.cumcount()

    # --- יריבה: כמה נקודות ספורט5 היריבה מספגת למשחק-שחקן, ביחס לממוצע (עונה נוכחית, עבר בלבד) ---
    allowed = p.groupby(["season", "game_code", "opponent"])["s5_pts"].sum().reset_index()
    allowed = allowed.merge(p.drop_duplicates(["season", "game_code"])[["season", "game_code", "date"]], on=["season", "game_code"])
    allowed = allowed.sort_values("date")
    allowed["opp_allowed_before"] = allowed.groupby(["season", "opponent"])["s5_pts"].transform(lambda s: s.shift(1).expanding().mean())
    league_avg = allowed.groupby("season")["s5_pts"].transform(lambda s: s.shift(1).expanding().mean())
    allowed["opp_factor"] = (allowed["opp_allowed_before"] / league_avg).fillna(1.0)
    p = p.merge(allowed[["season", "game_code", "opponent", "opp_factor"]], on=["season", "game_code", "opponent"], how="left")

    # --- גורם אנושי ---
    p = p.sort_values(["player_id", "date", "game_code"]).reset_index(drop=True)
    # נגד האקסית: השחקן שיחק בעבר בקבוצת היריבה (כל עונה קודמת או מוקדם יותר העונה)
    teams_seen = {}
    ex = []
    for pid, team, opp in zip(p["player_id"], p["team"], p["opponent"]):
        seen = teams_seen.setdefault(pid, set())
        ex.append(int(opp in seen and opp != team))
        seen.add(team)
    p["vs_ex_team"] = ex
    # ביצועים היסטוריים מול היריבה – שארית (מעל הפורמה) מכווצת
    p["resid"] = p["s5_pts"] - p["ewm10"]
    grp = p.groupby(["player_id", "opponent"])["resid"]
    cum_sum = grp.cumsum() - p["resid"].fillna(0)
    cum_n = grp.cumcount()
    p["vs_opp_effect"] = (cum_sum / (cum_n + SHRINK_K)).fillna(0)
    # משחק חשוב: דרבי / קרב ישיר / מאבק פלייאוף
    tf = team_form(df)
    p = p.merge(tf.rename(columns=lambda c: c if c in ("season", "game_code", "team") else "t_" + c), on=["season", "game_code", "team"], how="left")
    p = p.merge(tf.rename(columns={"team": "opponent"}).rename(columns=lambda c: c if c in ("season", "game_code", "opponent") else "o_" + c),
                on=["season", "game_code", "opponent"], how="left")
    p["derby"] = [int(frozenset((a, b)) in DERBIES) for a, b in zip(p["team"], p["opponent"])]
    # הגדרה מצומצמת (2026-11-28): בעבר כשליש מהמשחקים סומנו "חשובים" – רחב מדי
    # קרב ישיר: מחזור 10+, שתי הקבוצות בטופ 12, מרחק של עד 2 מקומות בטבלה
    p["direct_clash"] = ((p["round"] >= 10) & (p["phase"] == "RS") &
                         (p["t_rank_before"] <= 12) & (p["o_rank_before"] <= 12) &
                         ((p["t_rank_before"] - p["o_rank_before"]).abs() <= 2)).astype(int)
    # מאבק פלייאוף/פליי-אין: 8 המחזורים האחרונים של העונה הסדירה, קבוצה סביב קו 6 או קו 10
    max_rs = p["season"].map(p[p["phase"] == "RS"].groupby("season")["round"].max())
    late = p["round"] >= max_rs - 7
    near_line = p["t_rank_before"].between(5, 7) | p["t_rank_before"].between(9, 11)
    p["playoff_race"] = (late & near_line & (p["phase"] == "RS")).astype(int)
    p["important_game"] = ((p["derby"] + p["direct_clash"] + p["playoff_race"]) > 0).astype(int)

    # --- גורמים נוספים (ניתוח 2026-11-28, factors_report.md) ---
    p = p.sort_values(["player_id", "date", "game_code"]).reset_index(drop=True)
    # תפקיד: שיעור פתיחה בחמישייה ב-5 המשחקים האחרונים
    p["starter_rate5"] = p.groupby("player_id")["starter"].transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    # מצב הקבוצה: רצף הפסדים, הפסד גדול במשחק הקודם
    tg = df.drop_duplicates(["season", "game_code", "team"]).sort_values(["season", "team", "date"])[["season", "game_code", "team", "win", "team_score", "opp_score"]].copy()
    tg["loss_streak"] = tg.groupby(["season", "team"])["win"].transform(lambda s: (1 - s).groupby(s.cumsum()).cumcount().shift(1)).fillna(0)
    tg["prev_margin"] = (tg["team_score"] - tg["opp_score"]).groupby([tg["season"], tg["team"]]).shift(1)
    tg["loss_streak3"] = (tg["loss_streak"] >= 3).astype(int)
    tg["after_big_loss"] = (tg["prev_margin"] <= -15).astype(int)
    p = p.merge(tg[["season", "game_code", "team", "loss_streak3", "after_big_loss"]], on=["season", "game_code", "team"], how="left")
    p["playoffs"] = (p["phase"] != "RS").astype(int)
    # כוכב חסר: כמה מ-2 המובילים של הקבוצה (לפי ממוצע עונה עד המשחק) לא שיחקו
    p["stars_missing"] = stars_missing(df).reindex(pd.MultiIndex.from_arrays([p["season"], p["game_code"], p["team"]])).fillna(0).values
    if "stars_missing_future" in p.columns:  # שורות עתידיות: לפי דיווחי פציעה של ספורט 5
        fut = p["s5_pts"].isna() & p["stars_missing_future"].notna()
        p.loc[fut, "stars_missing"] = p.loc[fut, "stars_missing_future"]
    return p


def stars_missing(df):
    a = df.copy(); a["played"] = (a["minutes"] > 0).astype(int)
    a = a[a["s5_pts"].notna()].sort_values(["season", "date", "game_code"])
    out = {}
    for (season, team), grp in a.groupby(["season", "team"]):
        cum = {}
        for gc, gg in grp.groupby("game_code", sort=False):
            if cum:
                means = sorted(((v[0] / v[1], k) for k, v in cum.items() if v[1] >= 3), reverse=True)[:2]
                present = set(gg.loc[gg["played"] == 1, "player_id"])
                out[(season, gc, team)] = sum(1 for _, k in means if k not in present)
            for pid, pts, pl in zip(gg["player_id"], gg["s5_pts"], gg["played"]):
                if pl:
                    c = cum.setdefault(pid, [0.0, 0]); c[0] += pts; c[1] += 1
    return pd.Series(out)


FEATURES = ["ewm3", "ewm5", "ewm10", "season_mean", "career_mean", "min_ewm5", "min_last", "trend5", "opp_factor", "home",
            "starter_rate5", "stars_missing", "loss_streak3", "after_big_loss", "playoffs"]
HUMAN = ["vs_ex_team", "vs_opp_effect", "derby", "direct_clash", "playoff_race"]


def fit(X, y):
    X1 = np.c_[np.ones(len(X)), X]
    beta, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return beta


def predict(beta, X):
    return np.c_[np.ones(len(X)), X] @ beta


def backtest(p, min_prev=3, from_year=2024):
    """לכל מחזור בעונה הנוכחית (ובעונות קודמות אם יש): מאמנים על כל מה שקרה לפני, חוזים את המחזור."""
    d = p[(p["n_prev"] >= min_prev)].copy()
    d[FEATURES + HUMAN] = d[FEATURES + HUMAN].fillna(d[FEATURES + HUMAN].median(numeric_only=True))
    d["key"] = d["season_year"] * 100 + d["round"]
    keys = sorted(d["key"].unique())
    res = []
    for k in keys:
        train, test = d[d["key"] < k], d[d["key"] == k]
        if k // 100 < from_year or len(train) < 1500 or test.empty:
            continue
        b_base = fit(train[FEATURES].values, train["s5_pts"].values)
        b_full = fit(train[FEATURES + HUMAN].values, train["s5_pts"].values)
        test = test.assign(pred_ewm=test["ewm10"],
                           pred_base=predict(b_base, test[FEATURES].values),
                           pred_full=predict(b_full, test[FEATURES + HUMAN].values))
        res.append(test)
    r = pd.concat(res)
    out = {}
    for c in ("pred_ewm", "pred_base", "pred_full"):
        err = r["s5_pts"] - r[c]
        # דיוק דירוג: האם הטופ 5 החזויים בכל מחזור באמת בטופ? (Spearman בתוך מחזור)
        sp = r.groupby("key").apply(lambda g: g[c].rank().corr(g["s5_pts"].rank())).mean()  # Spearman בלי scipy
        out[c] = {"MAE": round(err.abs().mean(), 2), "RMSE": round(np.sqrt((err ** 2).mean()), 2), "rank_corr": round(sp, 3)}
    return r, pd.DataFrame(out).T


if __name__ == "__main__":
    df = load()
    p = build_features(df)
    print("rows (played):", len(p), "| seasons:", sorted(p["season"].unique()))
    print("vs_ex_team games:", int(p["vs_ex_team"].sum()), "| important games:", int(p["important_game"].sum()), "| derby:", int(p["derby"].sum()))
    r, summary = backtest(p)
    print(summary)
    d = p[p["n_prev"] >= 3].copy(); d[FEATURES + HUMAN] = d[FEATURES + HUMAN].fillna(d[FEATURES + HUMAN].median(numeric_only=True))
    beta = fit(d[FEATURES + HUMAN].values, d["s5_pts"].values)
    print(pd.Series(beta, index=["intercept"] + FEATURES + HUMAN).round(3))
    # אפקט גולמי של נגד האקסית: שארית ממוצעת מעל הפורמה
    print("mean residual vs ex-team:", round(p.loc[p["vs_ex_team"] == 1, "resid"].mean(), 2), "| others:", round(p.loc[p["vs_ex_team"] == 0, "resid"].mean(), 2))
    p.to_csv(os.path.join(HERE, "data", "features.csv"), index=False)
    summary.to_csv(os.path.join(HERE, "data", "backtest_summary.csv"))
