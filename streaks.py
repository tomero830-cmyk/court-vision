"""Streak research (hot hand in Sport5 fantasy points), EuroLeague 2019-20 → 2026-27 box scores.
Question: after k straight games ABOVE a player's own baseline, is the next game still above it – more than usual?
Strict setup: baseline uses ONLY earlier games (no look-ahead); only games actually played (minutes > 0);
players with >= 10 earlier games; streak = consecutive games above baseline right before the game we score."""
import glob, json, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")
df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(D, "player_games_E20*.csv")))])
df = df[df["minutes"] > 0].sort_values(["player_id", "date", "game_code"]).copy()
g = df.groupby("player_id")
df["n_before"] = g.cumcount()
# baselines, earlier games only: long (career-to-date, recency-weighted span 20) and season-to-date
df["base"] = g["s5_pts"].transform(lambda s: s.shift(1).ewm(span=20, min_periods=5).mean())
df["base_min"] = g["minutes"].transform(lambda s: s.shift(1).ewm(span=20, min_periods=5).mean())
df["sd"] = g["s5_pts"].transform(lambda s: s.shift(1).rolling(20, min_periods=8).std())
df["above"] = (df["s5_pts"] > df["base"]).astype(float)
df["big"] = (df["s5_pts"] > df["base"] + 0.5 * df["sd"]).astype(float)
df["ewm3"] = g["s5_pts"].transform(lambda s: s.shift(1).ewm(span=3, min_periods=1).mean())
df["min_last3"] = g["minutes"].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())

def streak_before(flags):
    out, run = [], 0
    for f in flags:
        out.append(run); run = run + 1 if f == 1 else 0
    return out
df["streak"] = g["above"].transform(lambda s: pd.Series(streak_before(s.values), index=s.index))
df["big_streak"] = g["big"].transform(lambda s: pd.Series(streak_before(s.values), index=s.index))
d = df[(df["n_before"] >= 10) & df["base"].notna() & df["sd"].notna()].copy()
d["resid"] = d["s5_pts"] - d["base"]
d["resid_vs_ewm3"] = d["s5_pts"] - d["ewm3"]
d["min_up"] = d["min_last3"] > d["base_min"] + 3   # streak came with more minutes (role change), not just shooting

def table(col, cap=5, sub=None):
    x = d if sub is None else d[sub]
    x = x.assign(k=x[col].clip(upper=cap))
    t = x.groupby("k").agg(n=("resid", "size"), p_above=("above", "mean"), avg_vs_base=("resid", "mean"), avg_vs_last3=("resid_vs_ewm3", "mean"))
    return t.round(3)

out = {"games": int(len(d)), "players": int(d["player_id"].nunique()), "base_rate_above": round(float(d["above"].mean()), 3)}
t_all = table("streak"); t_big = table("big_streak")
t_minup = table("streak", sub=d["min_up"]); t_minflat = table("streak", sub=~d["min_up"])
print("ALL games", out)
print("\nA) streak = straight games above own baseline (before this game)\n", t_all)
print("\nB) streak of BIG games (> baseline + 0.5 SD)\n", t_big)
print("\nC) streaks WITH more minutes (last 3 games > usual +3 min)\n", t_minup)
print("\nD) streaks with the SAME minutes (hot shooting only)\n", t_minflat)
# Hifi
h = d[d["player"].str.contains("HIFI", na=False)]
print("\nHIFI, NADIR:", len(h), "games"); print(h.assign(k=h["streak"].clip(upper=4)).groupby("k").agg(n=("resid", "size"), p_above=("above", "mean"), avg_vs_base=("resid", "mean")).round(2))
print(h[["date", "opponent", "minutes", "s5_pts", "base", "streak"]].tail(6).round(1).to_string(index=False))
# per-player persistence: does a player's streakiness repeat? correlation of next-game resid with last-3 resid by player
d["resid_last3"] = d.groupby("player_id")["resid"].transform(lambda s: s.shift(1).rolling(3, min_periods=3).mean())
c = d.dropna(subset=["resid_last3"])
print("\nCorrelation: avg of last 3 residuals vs next residual =", round(float(c[["resid_last3", "resid"]].corr().iloc[0, 1]), 3))
json.dump({"summary": out, "A": t_all.reset_index().to_dict("records"), "B": t_big.reset_index().to_dict("records"),
           "C_minutes_up": t_minup.reset_index().to_dict("records"), "D_same_minutes": t_minflat.reset_index().to_dict("records"),
           "corr_last3_next": round(float(c[["resid_last3", "resid"]].corr().iloc[0, 1]), 3)}, open(os.path.join(D, "streaks.json"), "w"), indent=1)
