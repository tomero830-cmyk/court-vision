"""בדיקת חיזוי מול מציאות למחזור שכבר שוחק.
שימוש: python3 evaluate_round.py 14   (צריך data/predictions_round14.csv)
"""
import os, sys
import numpy as np
import pandas as pd
import model as M

rnd = int(sys.argv[1])
HERE = M.HERE
pred = pd.read_csv(os.path.join(HERE, "data", f"predictions_round{rnd}.csv"))
act = pd.read_csv(os.path.join(HERE, "data", "player_games_E2026.csv"))
act = act[act["round"] == rnd].copy()
act["dorsal_s"] = act["dorsal"].astype(str).str.replace(r"\.0$", "", regex=True).str.lstrip("0").replace("", "0")
pl = pred[pred["position"] != "Coach"].copy()
pl["dorsal_s"] = None
# התאמה: קבוצה + שם יורוליג (שנשמר בחיזוי)
m = pl.merge(act[["team", "player", "s5_pts", "minutes"]], left_on=["team", "el_player"], right_on=["team", "player"], how="left")
m = m[m["el_player"].notna() & m["s5_pts"].notna()]
played = m[m["minutes"] > 0]
err = played["s5_pts"] - played["pred"]
print(f"round {rnd} | players compared (played): {len(played)}")
print(f"MAE {err.abs().mean():.2f} | bias (actual-pred) {err.mean():+.2f} | within range: {((played['s5_pts']>=played['low'])&(played['s5_pts']<=played['high'])).mean():.0%}")
print(f"rank corr: {played['pred'].rank().corr(played['s5_pts'].rank()):.3f}")
for pos in ("G", "F", "C"):
    d = played[played["position"] == pos]
    tp = set(d.nlargest(5, "pred")["name"]); ta = set(d.nlargest(5, "s5_pts")["name"])
    print(f"{pos}: top5 predicted that were actually top5: {len(tp & ta)}/5 | predicted top5 actual avg {d[d['name'].isin(tp)]['s5_pts'].mean():.1f} vs position avg {d['s5_pts'].mean():.1f}")
# מאמנים: ניקוד אמיתי = הפרש עם סימן + 5*סימן
g = act.drop_duplicates(["game_code", "team"])[["team", "team_score", "opp_score"]]
g["coach_actual"] = (g["team_score"] - g["opp_score"]) + 5 * np.sign(g["team_score"] - g["opp_score"])
co = pred[pred["position"] == "Coach"].merge(g, on="team")
print("\ncoaches: MAE", round((co["coach_actual"] - co["pred"]).abs().mean(), 1), "| win/loss direction correct:",
      f"{(np.sign(co['pred']) == np.sign(co['coach_actual'])).mean():.0%}")
print(co.sort_values("pred", ascending=False)[["name", "team", "price_m", "pred", "coach_actual"]].to_string(index=False))
m.to_csv(os.path.join(HERE, "data", f"evaluation_round{rnd}.csv"), index=False, encoding="utf-8-sig")
