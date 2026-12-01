"""אופטימייזר הרכב לפנטזי יורוליג של ספורט 5 (תכנון בשלמים, PuLP).
קלט: data/predictions_next.csv  (s5_id, name, team_id, position[G/F/C/Coach], price_m, pred)
אופציונלי: --current <s5_id,...> + --max-transfers 3  → החלפה מהסגל הנוכחי
הרצה (במק): .venv/bin/python optimizer.py [--current ...] [--max-transfers 3]
"""
import argparse, os
import pandas as pd
import pulp

HERE = os.path.dirname(os.path.abspath(__file__))
BUDGET = 100.0
START_BOUNDS = {"G": (1, 3), "F": (1, 3), "C": (1, 2)}
BENCH = {"G": 1, "F": 1, "C": 1}
MAX_PER_TEAM = 2


def solve(df, current=None, max_transfers=None, chase=0.0, avoid=None, avoid_weight=0.0, coach_max_price=None, no_captain=None):
    df = df.reset_index(drop=True)
    P = range(len(df))
    m = pulp.LpProblem("sport5_fantasy", pulp.LpMaximize)
    s = pulp.LpVariable.dicts("start", P, cat="Binary")    # בחמישייה
    b = pulp.LpVariable.dicts("bench", P, cat="Binary")    # בספסל
    k = pulp.LpVariable.dicts("coach", P, cat="Binary")    # מאמן
    c = pulp.LpVariable.dicts("captain", P, cat="Binary")  # קפטן (ניקוד כפול = +1 פעם נוספת)
    pos = df["position"].tolist(); pred = df["pred"].tolist(); price = df["price_m"].tolist()
    # מטרה: חמישייה 100%, ספסל 50%, מאמן 100%, קפטן +100%
    # מצב "רדיפה" (chase>0): בונוס על שונוּת שלא משותפת ליריבים = chase * sd * (1 - בעלות).
    #   שחקן שכולם מחזיקים (וזנקוב) לא מקרב ולא מרחיק אותך מהיריבים, גם אם הוא חזק.
    #   chase<0 = מצב "הגנה" על יתרון: מעדיף שחקנים שכולם מחזיקים ופחות סיכון.
    sd = ((df["high"] - df["low"]) / 2).fillna(0).tolist()
    own = df["own"].fillna(0).tolist() if "own" in df.columns else [0.0] * len(df)
    # בידול מקבוצה אחרת שלך (למשל TP23): קנס על כל שחקן משותף = avoid_weight * החיזוי שלו
    av = set(avoid or [])
    ids = df["s5_id"].tolist()
    # Sport5 rules: a starter who doesn't play is auto-replaced by the bench player of his position at 100%,
    # and the vice-captain takes the captaincy if the captain doesn't play → doubtful players lose less than 0 points.
    pp = df["p_play"].fillna(1.0).clip(0, 1).tolist() if "p_play" in df.columns else [1.0] * len(df)
    SUB, VICE = 4.0, 18.0
    m += pulp.lpSum(pred[i] * (s[i] + 0.5 * b[i] + k[i] + c[i]) + (1 - pp[i]) * (SUB * s[i] + VICE * c[i]) + chase * sd[i] * (1 - own[i]) * (s[i] + c[i])
                    - (avoid_weight * pred[i] * (s[i] + b[i] + k[i]) if ids[i] in av else 0) for i in P)
    for i in P:
        if pos[i] == "Coach":
            m += s[i] == 0; m += b[i] == 0; m += c[i] == 0
        else:
            m += k[i] == 0
            m += s[i] + b[i] <= 1
        m += c[i] <= s[i]
    m += pulp.lpSum(k[i] for i in P) == 1
    if coach_max_price is not None:  # "מאמן זול שמביא נקודות"
        for i in P:
            # מאמן יקר חסום – חוץ מהמאמן הנוכחי (אחרת אין הרכב חוקי בלי חילופים)
            if pos[i] == "Coach" and price[i] > coach_max_price and not (current and df.at[i, "s5_id"] in set(current)):
                m += k[i] == 0
    m += pulp.lpSum(c[i] for i in P) == 1
    for i in P:
        if no_captain and df.at[i, "s5_id"] in set(no_captain):
            m += c[i] == 0
    m += pulp.lpSum(s[i] for i in P) == 5
    for p_, (lo, hi) in START_BOUNDS.items():
        idx = [i for i in P if pos[i] == p_]
        m += pulp.lpSum(s[i] for i in idx) >= lo
        m += pulp.lpSum(s[i] for i in idx) <= hi
        m += pulp.lpSum(b[i] for i in idx) == BENCH[p_]
    m += pulp.lpSum(price[i] * (s[i] + b[i] + k[i]) for i in P) <= BUDGET
    for t in df["team_id"].unique():
        idx = [i for i in P if df.at[i, "team_id"] == t]
        m += pulp.lpSum(s[i] + b[i] + k[i] for i in idx) <= MAX_PER_TEAM
    if current is not None and max_transfers is not None:
        cur = [i for i in P if df.at[i, "s5_id"] in set(current)]
        # חילוף = שחקן מהסגל הנוכחי שלא נשאר (כולל מאמן)
        m += pulp.lpSum(1 - (s[i] + b[i] + k[i]) for i in cur) <= max_transfers
    m.solve(pulp.PULP_CBC_CMD(msg=False))
    role = []
    for i in P:
        if k[i].value() > 0.5: role.append("מאמן")
        elif s[i].value() > 0.5: role.append("קפטן" if c[i].value() > 0.5 else "חמישייה")
        elif b[i].value() > 0.5: role.append("ספסל")
        else: role.append(None)
    out = df.assign(role=role).dropna(subset=["role"])
    order = {"קפטן": 0, "חמישייה": 1, "ספסל": 2, "מאמן": 3}
    out = out.sort_values(by="role", key=lambda r: r.map(order))
    return out, pulp.value(m.objective), pulp.LpStatus[m.status]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--current", default=None, help="s5 ids מופרדים בפסיק")
    ap.add_argument("--max-transfers", type=int, default=None)
    ap.add_argument("--input", default="predictions_next.csv")
    ap.add_argument("--chase", type=float, default=0.0, help="0=ממקסם תוחלת; 0.3–0.5=רודף (מבדל); שלילי=מגן על יתרון")
    ap.add_argument("--coach-max-price", type=float, default=None, help="מחיר מקסימלי למאמן (למשל 7)")
    ap.add_argument("--overrides", default="overrides.csv", help="התאמות ידניות שלך: s5_id,mult,note (mult=0 → לא לבחור)")
    ap.add_argument("--avoid", default=None, help="s5 ids של קבוצה אחרת שלך – לבדל ממנה")
    ap.add_argument("--avoid-weight", type=float, default=0.15)
    ap.add_argument("--ownership", default=None, help="CSV עם s5_id,own (0–1) – אחוז המחזיקים (למשל בליגה הפרטית)")
    ap.add_argument("--save", default=None, help="שמירת ההרכב ל-CSV")
    a = ap.parse_args()
    df = pd.read_csv(os.path.join(HERE, "data", a.input))
    ov_path = os.path.join(HERE, "data", a.overrides)
    if a.overrides and os.path.exists(ov_path):
        ov = pd.read_csv(ov_path)
        df = df.merge(ov[["s5_id", "mult"]], on="s5_id", how="left")
        df["pred"] = df["pred"] * df["mult"].fillna(1.0)
        for r in ov.itertuples():
            print(f"override: {r.s5_id} ×{r.mult} – {r.note}")
    if a.ownership:
        df = df.merge(pd.read_csv(os.path.join(HERE, "data", a.ownership)), on="s5_id", how="left")
    cur = [int(x) for x in a.current.split(",")] if a.current else None
    avoid = [int(x) for x in a.avoid.split(",")] if a.avoid else None
    team, obj, status = solve(df, cur, a.max_transfers, a.chase, avoid, a.avoid_weight, a.coach_max_price)
    exp_pts = (team["pred"] * team["role"].map({"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1})).sum()
    print("status:", status, "| expected points:", round(exp_pts, 1), "| cost:", team["price_m"].sum())
    cols = ["role", "name", "team", "opponent", "position", "price_m", "pred", "low", "high"] + (["own"] if "own" in team.columns else [])
    print(team[cols].to_string(index=False))
    if cur:
        out_ = df[df["s5_id"].isin(cur) & ~df["s5_id"].isin(team["s5_id"])][["name", "position", "pred"]]
        in_ = team[~team["s5_id"].isin(cur)][["name", "position", "pred"]]
        print("OUT:", ", ".join(f"{r.name} ({r.pred})" for r in out_.itertuples()), "| IN:", ", ".join(f"{r.name} ({r.pred})" for r in in_.itertuples()))
    # --- בדיקת חוקיות מול חוקי ספורט 5 ---
    roles = team["role"].tolist()
    st = team[team["role"].isin(["קפטן", "חמישייה"])]; bn = team[team["role"] == "ספסל"]
    checks = {
        "תקציב ≤ 100M": team["price_m"].sum() <= BUDGET + 1e-9,
        "8 שחקנים + מאמן": len(team) == 9 and roles.count("מאמן") == 1,
        "חמישייה: 1-3 G, 1-3 F, 1-2 C": all(START_BOUNDS[p][0] <= (st["position"] == p).sum() <= START_BOUNDS[p][1] for p in START_BOUNDS),
        "ספסל: G+F+C": sorted(bn["position"]) == ["C", "F", "G"],
        "עד 2 מכל קבוצה (כולל מאמן)": team.groupby("team_id").size().max() <= MAX_PER_TEAM,
        "קפטן בחמישייה": roles.count("קפטן") == 1,
    }
    if cur:
        n_tr = len(set(cur) - set(team["s5_id"]))
        cur_cost = df[df["s5_id"].isin(cur)]["price_m"].sum()
        checks[f"חילופים: {n_tr} (מותר {a.max_transfers})"] = a.max_transfers is None or n_tr <= a.max_transfers
        print(f"עלות סגל נוכחי {cur_cost:.0f}M → סגל חדש {team['price_m'].sum():.0f}M (נשאר {BUDGET - team['price_m'].sum():.0f}M). מחירים קבועים כל העונה, כך שמכירה = מחיר קנייה.")
    for k_, v_ in checks.items():
        print(("✅ " if v_ else "❌ ") + k_)
    if a.save:
        team.to_csv(os.path.join(HERE, "data", a.save), index=False, encoding="utf-8-sig")
