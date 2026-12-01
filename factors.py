"""ניתוח גורמים נוספים (מעבר לפורמה ולעונה) – לשחקן ולקבוצה/מאמן. 8 עונות.
שיטה לשחקן: "שארית" = ניקוד בפועל פחות החיזוי של מודל הבסיס (פורמה+יריבה+בית). אם גורם מזיז את השארית – יש לו ערך מעבר למה שכבר יש.
שיטה לקבוצה: הפרש נקודות במשחק (זה מה שקובע ניקוד מאמן).
שימוש: python3 factors.py  → מדפיס טבלאות ושומר factors_report.md
"""
import os
import numpy as np
import pandas as pd
import model as M

HERE = M.HERE
df = M.load()
p = M.build_features(df)
d = p[p["n_prev"] >= 3].copy()
d[M.FEATURES] = d[M.FEATURES].fillna(d[M.FEATURES].median(numeric_only=True))
beta = M.fit(d[M.FEATURES].values, d["s5_pts"].values)
d["base_pred"] = M.predict(beta, d[M.FEATURES].values)
d["res"] = d["s5_pts"] - d["base_pred"]

# ---------- פיצ'רים נוספים לשחקן ----------
tg = df.drop_duplicates(["season", "game_code", "team"]).sort_values(["season", "team", "date"]).copy()
tg["rest_days"] = tg.groupby(["season", "team"])["date"].diff().dt.days
tg["prev_margin"] = (tg["team_score"] - tg["opp_score"]).groupby([tg["season"], tg["team"]]).shift(1)
tg["prev_win"] = tg.groupby(["season", "team"])["win"].shift(1)
tg["streak_l"] = tg.groupby(["season", "team"])["win"].transform(lambda s: (1 - s).groupby(s.cumsum()).cumcount().shift(1))
opp_rest = tg[["season", "game_code", "team", "rest_days"]].rename(columns={"team": "opponent", "rest_days": "opp_rest"})
d = d.merge(tg[["season", "game_code", "team", "rest_days", "prev_margin", "prev_win", "streak_l"]], on=["season", "game_code", "team"], how="left")
d = d.merge(opp_rest, on=["season", "game_code", "opponent"], how="left")

# היעדרות כוכב בקבוצה: 2 השחקנים עם הממוצע הגבוה בקבוצה עד אותו משחק – האם שיחקו?
allp = df.copy(); allp["played"] = (allp["minutes"] > 0).astype(int)
allp = allp.sort_values(["season", "date"])
allp["avg_before"] = allp.groupby(["season", "player_id"])["s5_pts"].transform(lambda s: s.shift(1).expanding().mean())
miss = []
for (season, team), grp in allp.groupby(["season", "team"]):
    for gc, gg in grp.groupby("game_code"):
        prev = grp[grp["date"] < gg["date"].iloc[0]]
        if prev.empty:
            continue
        top2 = prev.groupby("player_id")["s5_pts"].mean().nlargest(2).index
        present = set(gg.loc[gg["played"] == 1, "player_id"])
        miss.append((season, gc, team, sum(1 for t in top2 if t not in present)))
miss = pd.DataFrame(miss, columns=["season", "game_code", "team", "stars_missing"])
d = d.merge(miss, on=["season", "game_code", "team"], how="left")
d["prev_minutes"] = d.groupby("player_id")["minutes"].shift(1)
d["starter_prev"] = d.groupby("player_id")["starter"].shift(1)
d["stage"] = np.select([d["phase"] != "RS", d["round"] <= 5, d["round"] >= 30], ["פלייאוף", "תחילת עונה (1-5)", "סוף עונה (30+)"], "אמצע עונה")


def table(col, bins=None, labels=None, min_n=200):
    x = d[col] if bins is None else pd.cut(d[col], bins=bins, labels=labels)
    t = d.groupby(x, observed=True)["res"].agg(["mean", "count"])
    t = t[t["count"] >= min_n]
    t["mean"] = t["mean"].round(2)
    return t.rename(columns={"mean": "שארית ממוצעת (נק׳)", "count": "משחקים"})


report = ["# ניתוח גורמים נוספים – 8 עונות יורוליג (2019–2026)\n",
          "**איך לקרוא:** \"שארית\" היא ניקוד ספורט 5 בפועל פחות החיזוי של מודל הבסיס (פורמה, יריבה, בית). שארית +1.0 אומרת שהשחקנים קיבלו בממוצע נקודה אחת יותר ממה שהמודל ציפה, כלומר לגורם יש ערך שעוד לא נמצא במודל. כל דבר בטווח ±0.3 הוא רעש.\n"]
sections = [
    ("ימי מנוחה של הקבוצה (מהמשחק הקודם)", "rest_days", [0, 2, 3, 5, 8, 60], ["1-2 (שבוע כפול)", "3", "4-5", "6-8", "9+"]),
    ("ימי מנוחה של היריבה", "opp_rest", [0, 2, 3, 5, 8, 60], ["1-2", "3", "4-5", "6-8", "9+"]),
    ("תוצאת המשחק הקודם של הקבוצה (הפרש)", "prev_margin", [-100, -15, -5, 0, 5, 15, 100], ["הפסד 15+", "הפסד 5-14", "הפסד עד 4", "ניצחון עד 5", "ניצחון 5-14", "ניצחון 15+"]),
    ("רצף הפסדים של הקבוצה לפני המשחק", "streak_l", [-1, 0, 1, 2, 50], ["0", "1", "2", "3+"]),
    ("כוכבים חסרים בקבוצה (מתוך 2 המובילים)", "stars_missing", [-1, 0, 1, 2], ["0", "1", "2"]),
    ("דקות במשחק הקודם", "prev_minutes", [0, 15, 25, 32, 36, 60], ["<15", "15-25", "25-32", "32-36", "36+"]),
    ("פתח בחמישייה במשחק הקודם", "starter_prev", None, None),
    ("שלב בעונה", "stage", None, None),
    ("נגד האקסית", "vs_ex_team", None, None),
    ("דרבי", "derby", None, None),
    ("קרב ישיר בטבלה (הגדרה מצומצמת)", "direct_clash", None, None),
    ("מאבק פלייאוף/פליי-אין (הגדרה מצומצמת)", "playoff_race", None, None),
]
for title, col, bins, labels in sections:
    t = table(col, bins, labels)
    report.append(f"\n## {title}\n\n" + t.to_markdown())
    print("\n==", title); print(t.to_string())

# ---------- קבוצה / מאמן ----------
g = tg.copy()
g["margin"] = g["team_score"] - g["opp_score"]
g["coach_pts"] = g["margin"] + 5 * np.sign(g["margin"])
g["net_before"] = g.groupby(["season", "team"])["margin"].transform(lambda s: s.shift(1).expanding().mean())
o = g[["season", "game_code", "team", "net_before", "rest_days"]].rename(columns={"team": "opponent", "net_before": "opp_net_before", "rest_days": "opp_rest_t"})
g = g.merge(o, on=["season", "game_code", "opponent"], how="left")
gg = g.dropna(subset=["net_before", "opp_net_before"]).copy()
gg = gg[gg.groupby(["season", "team"]).cumcount() >= 0]
gg["diff"] = gg["net_before"] - gg["opp_net_before"]
# כיול: הפרש צפוי = a + b*diff + h*home
X = np.c_[np.ones(len(gg)), gg["diff"], gg["home"] * 2 - 1]
coef, *_ = np.linalg.lstsq(X, gg["margin"].values, rcond=None)
gg["exp_margin"] = X @ coef
resid_sd = (gg["margin"] - gg["exp_margin"]).std()
acc = (np.sign(gg["exp_margin"]) == np.sign(gg["margin"])).mean()
home_win = gg[gg["home"] == 1]["win"].mean()
team_lines = [
    f"- **יתרון ביתיות:** קבוצת הבית ניצחה ב-{home_win:.0%} מהמשחקים. במודל הכיול הביתיות שווה בערך {2*coef[2]:.1f} נקודות הפרש בין בית לחוץ, כלומר {coef[2]:+.1f} לכל צד.",
    f"- **כוח ההפרש המצטבר:** כל נקודה של פער ב\"הפרש ממוצע עד עכשיו\" בין הקבוצות שווה בערך {coef[1]:.2f} נקודות הפרש במשחק.",
    f"- **פיזור:** סטיית התקן של הטעות בחיזוי הפרש היא {resid_sd:.1f} נקודות. מכאן גם רוב הסיכון במאמן.",
    f"- **דיוק כיוון:** המודל צדק מי מנצח ב-{acc:.0%} מהמשחקים.",
]
# הימור המאמן: כמה נקודות מאמן מקבל לפי רמת העדיפות הצפויה
gg["fav_bucket"] = pd.cut(gg["exp_margin"], [-100, -10, -5, -2, 2, 5, 10, 100],
                          labels=["אנדרדוג כבד (-10)", "אנדרדוג (-5..-10)", "אנדרדוג קל", "שקול", "פייבוריט קל", "פייבוריט (5..10)", "פייבוריט כבד (10+)"])
cb = gg.groupby("fav_bucket", observed=True).agg(**{"ניקוד מאמן ממוצע": ("coach_pts", "mean"), "% ניצחון": ("win", "mean"),
                                                    "% ניצחון ב-10+": ("margin", lambda m: (m >= 10).mean()), "משחקים": ("win", "size")}).round(2)
print("\n== coach by favourite level"); print(cb.to_string()); print("\n".join(team_lines))
# מנוחה והפסד קודם → הפרש
gg["rest_adv"] = pd.cut(gg["rest_days"] - gg["opp_rest_t"], [-30, -2, 1, 30], labels=["פחות מנוחה (2+ ימים)", "שווה (±1)", "יותר מנוחה (2+ ימים)"])
gg["mres"] = gg["margin"] - gg["exp_margin"]
ra = gg.groupby("rest_adv", observed=True)["mres"].agg(["mean", "count"]).round(2)
pl_ = gg.groupby(pd.cut(gg["prev_margin"], [-100, -15, 0, 15, 100], labels=["אחרי הפסד 15+", "אחרי הפסד", "אחרי ניצחון", "אחרי ניצחון 15+"]), observed=True)["mres"].agg(["mean", "count"]).round(2)
print(ra.to_string()); print(pl_.to_string())
report.append("\n# קבוצה ומאמן\n\n" + "\n".join(team_lines))
report.append("\n## ניקוד מאמן לפי רמת עדיפות צפויה\n\n" + cb.to_markdown())
report.append("\n## הפרש בפועל מעל המצופה – לפי יתרון מנוחה\n\n" + ra.rename(columns={"mean": "הפרש מעל המצופה", "count": "משחקים"}).to_markdown())
report.append("\n## הפרש בפועל מעל המצופה – לפי תוצאת המשחק הקודם\n\n" + pl_.rename(columns={"mean": "הפרש מעל המצופה", "count": "משחקים"}).to_markdown())
pd.Series({"intercept": coef[0], "diff": coef[1], "home_half": coef[2], "sd": resid_sd}).to_csv(os.path.join(HERE, "data", "coach_model.csv"))
open(os.path.join(HERE, "factors_report.md"), "w", encoding="utf-8").write("\n".join(report) + "\n")
print("saved factors_report.md")
