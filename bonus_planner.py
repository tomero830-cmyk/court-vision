"""Court Vision – תכנון בונוסים לכל העונה.
לכל מחזור עתידי בעונה הסדירה: חיזוי גס לשחקנים המובילים לפי לוח המשחקים (חוזק הגנת היריבה + בית/חוץ),
ומזה – כמה כל בונוס צפוי להוסיף, ובאיזה מחזור הכי שווה להפעיל.
שימוש: python3 bonus_planner.py   → data/bonus_plan.csv + הדפסה
הנחות: מקדמי הרגרסיה (יריבה ≈ 7.6 לכל יחידת opp_factor, בית ≈ +1.06) מ-model.py; כושר השחקנים = הנוכחי (לא חוזים פציעות).
"""
import json, math, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OPP_COEF, HOME_COEF = 7.6, 1.06
MARGIN_SLOPE, HOME_ADV, SIGMA = 0.49, 3.9, 12.1

pred = pd.read_csv(os.path.join(HERE, "data", "predictions_next.csv"))
games = json.load(open(os.path.join(HERE, "data", "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
pg = pd.read_csv(os.path.join(HERE, "data", "player_games_E2026.csv"))

# חוזק הגנה: נקודות ספורט5 שכל קבוצה מספגת למשחק, ביחס לממוצע
allowed = pg.groupby(["game_code", "opponent"])["s5_pts"].sum().groupby("opponent").mean()
opp_factor = (allowed / allowed.mean()).to_dict()
tg = pg.drop_duplicates(["game_code", "team"])
margin = (tg["team_score"] - tg["opp_score"]).groupby(tg["team"]).mean().to_dict()

# בסיס לשחקן = החיזוי למחזור הבא בלי אפקט היריבה/בית של המחזור הבא
nxt = {}
for g in games:
    if g["phaseType"]["code"] == "RS" and g["round"] == int(pred.get("round", pd.Series([None])).iloc[0] or 0):
        pass
rs = [g for g in games if g["phaseType"]["code"] == "RS" and not g["played"]]
next_round = min(g["round"] for g in rs)
fix = {}
for g in rs:
    h, a = g["local"]["club"]["code"], g["road"]["club"]["code"]
    fix[(g["round"], h)] = (a, 1); fix[(g["round"], a)] = (h, 0)
pl = pred[(pred["position"] != "Coach") & (pred["pred"] > 0)].copy()
pl["opp_n"] = [fix.get((next_round, t), (None, 0))[0] for t in pl["team"]]
pl["home_n"] = [fix.get((next_round, t), (None, 0))[1] for t in pl["team"]]
pl["base"] = pl["pred"] - OPP_COEF * (pl["opp_n"].map(opp_factor).fillna(1) - 1) - HOME_COEF * pl["home_n"]
top = pl.nlargest(40, "base")  # מועמדים ריאליים לקפטן/חמישייה

rows = []
for r in sorted({g["round"] for g in rs}):
    p = top.copy()
    p["opp"] = [fix.get((r, t), (None, 0))[0] for t in p["team"]]
    p["home"] = [fix.get((r, t), (None, 0))[1] for t in p["team"]]
    p = p[p["opp"].notna()]
    p["pr"] = p["base"] + OPP_COEF * (p["opp"].map(opp_factor).fillna(1) - 1) + HOME_COEF * p["home"]
    p = p.sort_values("pr", ascending=False)
    c1, c2 = p.iloc[0], p.iloc[1]
    # מאמן זול (עד 7M) הכי משתלם במחזור
    coaches = pred[(pred["position"] == "Coach") & (pred["price_m"] <= 7)]
    best_c, best_v = None, -99
    for _, c in coaches.iterrows():
        f = fix.get((r, c["team"]))
        if not f: continue
        opp, home = f
        mexp = MARGIN_SLOPE * (margin.get(c["team"], 0) - margin.get(opp, 0)) + (HOME_ADV if home else -HOME_ADV)
        pw = 0.5 * (1 + math.erf(mexp / (SIGMA * math.sqrt(2))))
        v = mexp + 5 * (2 * pw - 1)
        if v > best_v: best_c, best_v = f"{c['name']} ({c['price_m']:.0f}M) מול {opp}", v
    rows.append({"round": r, "captain": f"{c1['name']} ({c1['team']}{' בית' if c1['home'] else ''} מול {c1['opp']})",
                 "triple_gain": round(c1["pr"], 1), "vice": c2["name"], "double_gain": round(c2["pr"], 1),
                 "top8_sum": round(p["pr"].head(8).sum(), 1), "cheap_coach": best_c, "cheap_coach_pts": round(best_v, 1),
                 "stack_gain": round(c1["pr"] * 2 + c2["pr"], 1)})  # טריפל (+2x) + דאבל (+1x) באותו מחזור

plan = pd.DataFrame(rows)
plan.to_csv(os.path.join(HERE, "data", "bonus_plan.csv"), index=False, encoding="utf-8-sig")
print(plan.to_string(index=False))
print("\nTop rounds for triple captain:", plan.nlargest(3, "triple_gain")["round"].tolist())
print("Top rounds for stacking (triple+double, round-king):", plan.nlargest(3, "stack_gain")["round"].tolist())
print("Top rounds for full-squad (top8 strength):", plan.nlargest(3, "top8_sum")["round"].tolist())
