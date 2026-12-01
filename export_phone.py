"""Court Vision – מייצא את ההמלצה השבועית לקבצי JSON עבור דף הטלפון (Claude Data dashboard).
שימוש (במק): .venv/bin/python export_phone.py  → data/phone/{summary,lineups,bonus,injuries}.json
"""
import glob, json, os
import pandas as pd
import optimizer as O
from explain import reasons, TEAM_HE

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
OUT = os.path.join(D, "phone"); os.makedirs(OUT, exist_ok=True)
MULT = {"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1}

pred = pd.read_csv(os.path.join(D, "predictions_next.csv"))
if os.path.exists(os.path.join(D, "ownership.csv")):
    pred = pred.merge(pd.read_csv(os.path.join(D, "ownership.csv")), on="s5_id", how="left")
ov = os.path.join(D, "overrides.csv")
if os.path.exists(ov):
    o = pd.read_csv(ov); pred = pred.merge(o[["s5_id", "mult"]], on="s5_id", how="left")
    pred["pred"] = pred["pred"] * pred["mult"].fillna(1.0); pred = pred.drop(columns="mult")
squads = pd.read_csv(os.path.join(D, "squads.csv"))
rnd = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
next_round = min(g["round"] for g in rnd if g["phaseType"]["code"] == "RS" and not g["played"])

summary, lineups = [], []
for _, sq in squads.iterrows():
    cur = [int(x) for x in str(sq["s5_ids"]).split(",")]
    other = [int(x) for s in squads[squads["team"] != sq["team"]]["s5_ids"] for x in str(s).split(",")]
    base, _, _ = O.solve(pred, cur, 0, 0.0)
    rec, _, st = O.solve(pred, cur, 3, 0.5, other, 0.15, 7)
    e0 = (base["pred"] * base["role"].map(MULT)).sum(); e1 = (rec["pred"] * rec["role"].map(MULT)).sum()
    ins = rec[~rec["s5_id"].isin(cur)]; outs = pred[pred["s5_id"].isin(cur) & ~pred["s5_id"].isin(rec["s5_id"])]
    summary.append({"team": sq["team"], "round": next_round, "expected_now": round(e0, 1), "expected_recommended": round(e1, 1),
                    "gain": round(e1 - e0, 1), "transfers": len(ins), "in": ", ".join(ins["name"]), "out": ", ".join(outs["name"]),
                    "captain": rec.loc[rec["role"] == "קפטן", "name"].iloc[0], "budget": float(rec["price_m"].sum()), "status": st})
    for _, r in rec.iterrows():
        lineups.append({"key": f"{sq['team']}-{r['s5_id']}", "team": sq["team"], "role": r["role"], "player": r["name"], "pos": r["position"],
                        "price": float(r["price_m"]), "opponent": TEAM_HE.get(r["opponent"], "") if isinstance(r["opponent"], str) else "",
                        "pred": round(float(r["pred"]), 1), "new": int(r["s5_id"] not in cur), "why": reasons(r)})
    for _, r in outs.iterrows():
        lineups.append({"key": f"{sq['team']}-{r['s5_id']}", "team": sq["team"], "role": "יוצא", "player": r["name"], "pos": r["position"],
                        "price": float(r["price_m"]), "opponent": "", "pred": round(float(r["pred"]), 1), "new": 0, "why": reasons(r)})

bp = pd.read_csv(os.path.join(D, "bonus_plan.csv"))
bonus = bp[["round", "captain", "triple_gain", "stack_gain", "top8_sum", "cheap_coach", "cheap_coach_pts"]].to_dict("records")
inj_files = sorted(glob.glob(os.path.join(D, "injury", "status_round*.csv")))
inj = []
if inj_files:
    i = pd.read_csv(inj_files[-1])
    mine = set(pred[pred["s5_id"].isin([int(x) for s in squads["s5_ids"] for x in str(s).split(",")])]["el_player"].dropna())
    i = i[i["status"].isin(["OUT", "GTD", "RETURN"]) | i["player"].isin(mine)]
    i["mine"] = i["player"].isin(mine).astype(int)
    inj = i[["player", "team", "status", "mine", "text"]].sort_values(["mine", "status"], ascending=[False, True]).to_dict("records")
for name, rows in (("summary", summary), ("lineups", lineups), ("bonus", bonus), ("injuries", inj)):
    json.dump(rows, open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("exported", {k: len(v) for k, v in (("summary", summary), ("lineups", lineups), ("bonus", bonus), ("injuries", inj))}, "round", next_round)
