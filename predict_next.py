"""חיזוי למחזור הבא + קובץ קלט לאופטימייזר.
1. בונה שורות 'עתידיות' לכל שחקן שמשחק העונה, לפי לוח המשחקים של המחזור הבא.
2. מחשב פיצ'רים (אותו קוד של model.py) ומאמן על כל העבר.
3. מתאים לשחקני ספורט 5 (קבוצה + מספר חולצה) ומוסיף חיזוי למאמנים.
פלט: data/predictions_next.csv
שימוש: python3 predict_next.py [round]   (ברירת מחדל: המחזור הראשון שעוד לא שוחק כלל)
"""
import json, math, os, sys
import numpy as np
import pandas as pd
import model as M

HERE = M.HERE
SEASON = "E2026"
S5_FILE = os.environ.get("S5_FILE", "sport5-players-raw-2026-11-28.json")  # צילום מצב עדכני של ספורט 5
S5_TEAM = {216: "IST", 218: "BAS", 219: "RED", 220: "DUB", 221: "MIL", 222: "BAR", 223: "MUN", 224: "ULK",
           225: "HTA", 226: "ASV", 227: "TEL", 228: "OLY", 229: "PAN", 230: "PRS", 231: "PAR", 232: "MAD",
           233: "PAM", 234: "VIR", 235: "ZAL", 295: "BES"}
S5_POS = {1: "G", 2: "F", 3: "C", 4: "Coach"}
# כיול מ-8 עונות (factors.py): הפרש צפוי = 0.49 * פער ההפרש הממוצע + 3.9 לקבוצת הבית; סטיית תקן 12.1
MARGIN_SLOPE = 0.49
SIGMA_MARGIN = 12.1
HOME_ADV = 3.9


def fixtures(rnd=None):
    """משחקי המחזור. ברירת מחדל: המחזור הראשון שעוד לא שוחק בו אף משחק."""
    games = json.load(open(os.path.join(HERE, "data", "raw_v3", SEASON, "_games.json"), encoding="utf-8"))["data"]
    rs = [g for g in games if g["phaseType"]["code"] == "RS"]
    if rnd is None:
        rnd = min(g["round"] for g in rs if not g["played"] and not any(h["played"] for h in rs if h["round"] == g["round"]))
    fx = [g for g in rs if g["round"] == rnd]
    return rnd, fx


def main(rnd=None, out_name="predictions_next.csv"):
    df = M.load()
    rnd, fx = fixtures(rnd)
    # חיזוי "כאילו לפני המחזור": מסירים את המחזור הזה ואילך מהעונה הנוכחית (לבדיקה מול המציאות)
    df = df[~((df["season"] == SEASON) & (df["round"] >= rnd))].copy()
    cur = df[df["season"] == SEASON]
    last = cur.sort_values("date").groupby("player_id").tail(1)  # הקבוצה האחרונה + מספר חולצה של כל שחקן
    fut = []
    for g in fx:
        h, a = g["local"]["club"]["code"], g["road"]["club"]["code"]
        for team, opp, home in ((h, a, 1), (a, h, 0)):
            for _, r in last[last["team"] == team].iterrows():
                fut.append({**{c: np.nan for c in df.columns}, "season": SEASON, "phase": "RS", "round": rnd,
                            "game_code": 100000 + g["gameCode"], "date": pd.to_datetime(g["date"][:10]),
                            "team": team, "opponent": opp, "home": home, "win": 0, "team_score": 0, "opp_score": 0,
                            "player_id": r["player_id"], "player": r["player"], "dorsal": r["dorsal"],
                            "position": r.get("position"), "minutes": 1.0, "season_year": int(SEASON[1:])})
    fut = pd.DataFrame(fut)
    # כוכבים חסרים במחזור הבא: 2 המובילים של כל קבוצה (ממוצע עונה, 3+ משחקים) – האם ספורט 5 מסמן אותם פצועים/חסרים
    s5 = json.load(open(os.path.join(HERE, "..", "materials", S5_FILE), encoding="utf-8"))["data"]
    out_status = {}
    for t in s5:
        for pl in t["players"]:
            out_status[(S5_TEAM[t["id"]], str(pl["shirtNumber"]))] = bool(pl["injuredStatus"]) or pl["missingStatus"] == 2
    cs = cur[cur["minutes"] > 0].groupby(["team", "player_id"]).agg(avg=("s5_pts", "mean"), n=("s5_pts", "size")).reset_index()
    cs = cs[cs["n"] >= 3]
    dors = last.set_index("player_id")["dorsal"].astype(str).str.replace(r"\.0$", "", regex=True).str.lstrip("0")
    sm = {}
    for team, grp in cs.groupby("team"):
        top2 = grp.nlargest(2, "avg")["player_id"]
        sm[team] = sum(1 for pid in top2 if out_status.get((team, dors.get(pid, "")), False))
    fut["stars_missing_future"] = fut["team"].map(sm).fillna(0)
    allrows = pd.concat([df, fut], ignore_index=True).sort_values(["date", "game_code"]).reset_index(drop=True)
    p = M.build_features(allrows)
    known = p[p["s5_pts"].notna() & (p["n_prev"] >= 3)].copy()
    feats = M.FEATURES + M.HUMAN
    med = known[feats].median(numeric_only=True)
    known[feats] = known[feats].fillna(med)
    beta = M.fit(known[feats].values, known["s5_pts"].values)
    # תוספת אנושית: לפי ההחלטה – תמיד אי-שלילית
    names = ["intercept"] + feats
    for f in ("vs_ex_team", "derby", "direct_clash", "playoff_race"):
        j = names.index(f)
        beta[j] = max(beta[j], 0.0)
    f = p[p["game_code"] >= 100000].copy()
    # יריבה בשורות עתידיות: הערך האחרון הידוע של היריבה
    last_opp = known.sort_values("date").groupby("opponent")["opp_factor"].last()
    f["opp_factor"] = f["opponent"].map(last_opp).fillna(1.0)
    f[feats] = f[feats].fillna(med)
    f["pred"] = M.predict(beta, f[feats].values)
    # engine 2.0 (model2.py): gradient boosting on extra role/usage/rest/pace features, blended with the linear model
    ch = os.path.join(HERE, "data", "model2_choice.json")
    if os.path.exists(ch) and json.load(open(ch)).get("use"):
        try:
            import model2 as M2
            w = float(json.load(open(ch))["w"])
            p2 = M2.add_extra(allrows, p)
            k2 = p2[p2["s5_pts"].notna() & (p2["n_prev"] >= 3)].copy(); k2[feats] = k2[feats].fillna(med)
            g2 = M2.gbm().fit(k2[feats + M2.EXTRA].values, k2["s5_pts"].values)
            f2 = p2[p2["game_code"] >= 100000].copy(); f2[feats] = f2[feats].fillna(med)
            gp = pd.Series(g2.predict(f2[feats + M2.EXTRA].values), index=f2.set_index(["player_id", "game_code"]).index)
            key = pd.MultiIndex.from_arrays([f["player_id"], f["game_code"]])
            gv = gp.reindex(key).values
            f["pred"] = np.where(np.isnan(gv), f["pred"], w * gv + (1 - w) * f["pred"])
            print(f"engine 2.0 blend applied (w={w})")
        except Exception as ex:  # never block the pipeline
            print("engine 2.0 skipped:", ex)
    # דוח פציעות: הדוח האחרון שקיים (עד המחזור הזה). אם יש next_status (injury_details.py) – לפיו, אחרת לפי הסטטוס הגולמי
    import glob, re as _re
    cands = [(int(_re.findall(r"\d+", os.path.basename(p))[0]), p) for p in glob.glob(os.path.join(HERE, "data", "injury", "status_round[0-9]*.csv"))]
    cands = [c for c in cands if c[0] <= int(rnd)]
    f["injury"] = None
    if cands:
        inj_path = max(cands)[1]
        inj = pd.read_csv(inj_path).drop_duplicates("player_id").set_index("player_id")
        f["injury"] = f["player_id"].map(inj["status"])
        nr = int(inj["next_round"].dropna().iloc[0]) if "next_round" in inj.columns and inj["next_round"].notna().any() else None
        if "next_status" in inj.columns and nr == int(rnd):
            # the report's outlook for exactly this round
            f["inj_next"] = f["player_id"].map(inj["next_status"])
            mult = {"Out": 0.0, "Doubtful": 0.6, "Unlikely": 0.35, "Likely back": 0.85}
            f["pred"] = f["pred"] * f["inj_next"].map(mult).fillna(1.0)
            f["p_play"] = f["inj_next"].map({"Out": 0.0, "Doubtful": 0.5, "Unlikely": 0.3, "Likely back": 0.85}).fillna(1.0)
            f.loc[f["inj_next"].isin(["Out"]), "injury"] = "OUT"
            f.loc[f["inj_next"].isin(["Doubtful", "Unlikely"]), "injury"] = "GTD"
        elif "next_status" in inj.columns and nr is not None and int(rnd) > nr:
            # a later round: only long absences still count (expected return after this round's date)
            rdate = pd.to_datetime(fx[0]["date"][:10]) if fx else None
            ret = pd.to_datetime(f["player_id"].map(inj["return_from"]), errors="coerce")
            ns = f["player_id"].map(inj["next_status"])
            long_out = (ns == "Out") & ((ret > rdate) | ret.isna() & f["player_id"].map(inj["return_note"]).fillna("").str.contains("season|months", case=False))
            later = (ns == "Out") & ret.isna() & ~long_out
            f["pred"] = f["pred"] * (1 - long_out.astype(float)) * (1 - 0.4 * later.astype(float)) * (1 - 0.3 * (ns == "Unlikely").astype(float))
            f.loc[long_out, "injury"] = "OUT"; f.loc[later, "injury"] = "GTD"
        else:
            mult = {"OUT": 0.0, "GTD": 0.6, "INACTIVE": 0.7}
            f["pred"] = f["pred"] * f["injury"].map(mult).fillna(1.0)
            f["p_play"] = f["injury"].map({"OUT": 0.0, "GTD": 0.5, "INACTIVE": 0.6}).fillna(1.0)
        print(f"injury report applied: {inj_path} ({f['injury'].notna().sum()} players)")
    # שחקן עם פחות מ-3 משחקים: הרגרסיה לא אמינה (פיצ'רים הושלמו בחציון) → ממוצע אישי מכווץ לאפס
    few = f["n_prev"].fillna(0) < 3
    f.loc[few, "pred"] = f.loc[few, "career_mean"].fillna(0) * f.loc[few, "n_prev"].fillna(0) / 3
    # טווח: סטיית תקן של השאריות של השחקן, מכווצת לסטיית התקן הכללית
    known["err"] = known["s5_pts"] - M.predict(beta, known[feats].values)
    g_sd = known["err"].std()
    sd = known.groupby("player_id")["err"].agg(["std", "count"])
    sd["sd"] = (sd["std"].fillna(g_sd) * sd["count"] + g_sd * 10) / (sd["count"] + 10)
    f = f.merge(sd["sd"], left_on="player_id", right_index=True, how="left").fillna({"sd": g_sd})
    f["low"] = (f["pred"] - f["sd"]).round(1); f["high"] = (f["pred"] + f["sd"]).round(1)

    # --- מאמנים: ניקוד = הפרש עם סימן + 5*סימן ---
    tg = cur.drop_duplicates(["game_code", "team"])
    margin = (tg["team_score"] - tg["opp_score"]).groupby(tg["team"]).mean()
    coach = {}; model_margin = {}
    for g in fx:
        h, a = g["local"]["club"]["code"], g["road"]["club"]["code"]
        mexp = MARGIN_SLOPE * (margin.get(h, 0) - margin.get(a, 0)) + HOME_ADV
        pw = 0.5 * (1 + math.erf(mexp / (SIGMA_MARGIN * math.sqrt(2))))
        coach[h] = mexp + 5 * (2 * pw - 1)
        coach[a] = -mexp + 5 * (2 * (1 - pw) - 1)
        model_margin[h] = mexp; model_margin[a] = -mexp

    # bookmaker odds (odds.py → data/odds/odds_round<N>.csv): the market spread is the sharpest margin estimate we can get
    oddsf = os.path.join(HERE, "data", "odds", f"odds_round{rnd}.csv")
    f["why_odds"] = None
    if os.path.exists(oddsf):
        od = pd.read_csv(oddsf)
        avg_pts = tg.groupby("team")["team_score"].mean()
        for _, o in od.iterrows():
            t = o["team"]
            if pd.notna(o.get("exp_margin")):
                m = 0.75 * float(o["exp_margin"]) + 0.25 * model_margin.get(t, float(o["exp_margin"]))
                pw = float(o["p_win"]) if pd.notna(o.get("p_win")) else 0.5 * (1 + math.erf(m / (SIGMA_MARGIN * math.sqrt(2))))
                coach[t] = m + 5 * (2 * pw - 1)
            if pd.notna(o.get("implied_pts")) and t in avg_pts.index and avg_pts[t] > 0:
                fac = min(1.12, max(0.88, (float(o["implied_pts"]) / float(avg_pts[t])) ** 0.7))
                f.loc[f["team"] == t, "pred"] = f.loc[f["team"] == t, "pred"] * fac
                f.loc[f["team"] == t, "why_odds"] = round(fac, 3)
        print(f"odds applied: {oddsf} ({len(od)} team-games)")

    # --- התאמה לספורט 5 ---
    f["dorsal_s"] = f["dorsal"].astype(str).str.replace(r"\.0$", "", regex=True).str.lstrip("0").replace("", "0")
    rows = []
    for t in s5:
        code = S5_TEAM[t["id"]]
        for pl in t["players"]:
            pos = S5_POS[pl["position"]]
            base = {"s5_id": pl["id"], "name": pl["name"].strip(), "team_id": t["id"], "team": code, "position": pos,
                    "price_m": pl["price"] / 1e6, "injured": pl["injuredStatus"], "missing": pl["missingStatus"]}
            if pos == "Coach":
                pr = coach.get(code)
                rows.append({**base, "pred": round(pr, 1) if pr is not None else 0.0, "low": None, "high": None,
                             "opponent": None, "vs_ex_team": 0, "important_game": 0, "el_player": None})
                continue
            m = f[(f["team"] == code) & (f["dorsal_s"] == str(pl["shirtNumber"]))]
            if len(m) == 1 and not pl["injuredStatus"] and pl["missingStatus"] != 2:
                r = m.iloc[0]
                rows.append({**base, "pred": round(r["pred"], 1), "low": r["low"], "high": r["high"], "opponent": r["opponent"],
                             "vs_ex_team": int(r["vs_ex_team"]), "important_game": int(r["important_game"]), "el_player": r["player"],
                             # נימוקים (Court Vision מציג אותם ליד כל המלצה)
                             "why_last3": round(r["ewm3"], 1) if pd.notna(r["ewm3"]) else None,
                             "why_season": round(r["season_mean"], 1) if pd.notna(r["season_mean"]) else None,
                             "why_min5": round(r["min_ewm5"], 1) if pd.notna(r["min_ewm5"]) else None,
                             "why_opp": round(r["opp_factor"], 2), "why_home": int(r["home"]),
                             "why_derby": int(r["derby"]), "why_stars_missing": int(r["stars_missing"]),
                             "why_starter": round(r["starter_rate5"], 2) if pd.notna(r["starter_rate5"]) else None,
                             "injury": r["injury"], "why_odds": r.get("why_odds"), "p_play": r.get("p_play", 1.0)})
            else:
                rows.append({**base, "pred": 0.0, "low": None, "high": None, "opponent": None,
                             "vs_ex_team": 0, "important_game": 0, "el_player": None if len(m) != 1 else m.iloc[0]["player"]})
    out = pd.DataFrame(rows)
    # learning loop: per-position calibration from learn.py, only when it proved better out-of-sample
    calf = os.path.join(HERE, "data", "calibration.json")
    if os.path.exists(calf):
        cal = json.load(open(calf))
        if cal.get("applied"):
            for pos, c in cal["by_position"].items():
                mk = (out["position"] == pos) & (out["pred"] > 0)
                out.loc[mk, "pred"] = (c["a"] + c["b"] * out.loc[mk, "pred"]).clip(lower=0).round(1)
            print("calibration applied:", cal["by_position"])
    out.to_csv(os.path.join(HERE, "data", out_name), index=False, encoding="utf-8-sig")
    matched = out[(out["position"] != "Coach") & out["el_player"].notna()]
    print(f"round {rnd} | fixtures {len(fx)} | sport5 players matched: {len(matched)}/{(out['position'] != 'Coach').sum()}")
    print(pd.Series(beta, index=names).round(2).to_string())
    for pos in ("G", "F", "C", "Coach"):
        top = out[out["position"] == pos].nlargest(5, "pred")[["name", "team", "price_m", "pred", "low", "high", "vs_ex_team"]]
        print(f"\nTop 5 {pos}:\n" + top.to_string(index=False))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        r = int(sys.argv[1]); main(r, f"predictions_round{r}.csv")
    else:
        main()
