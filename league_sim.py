"""Court Vision – friends-league simulator.
Monte Carlo of the rest of the regular season: every team scores per round ~ Normal(its pace, spread).
Pace = season average per round, pulled 30% toward the league average (luck evens out).
Spread = league-wide round-to-round SD (from the rounds we can see), scaled per strategy.
Answers: chance to finish 1st / top 3 for each team, the gap per round needed, and which style helps you most.
Usage: python3 league_sim.py   (reads the newest materials/friends-league-*.json)
"""
import glob, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOTAL_ROUNDS = 38
STYLES = {"safe": (0.85, 0.0), "balanced": (1.0, 0.0), "aggressive": (1.25, -3.0)}  # (spread x, pace change per round)


def load():
    f = sorted(glob.glob(os.path.join(HERE, "..", "materials", "friends-league-*.json")))[-1]
    return json.load(open(f, encoding="utf-8"))


def simulate(league=None, n=20000, seed=7, me_style=None, next_round_pred=None):
    L = league or load(); t = L["teams"]; played = L.get("after_round", 14); left = TOTAL_ROUNDS - played
    names = [x["name"].strip() for x in t]; tot = np.array([x["total"] for x in t], float)
    pace = tot / played; pace = 0.7 * pace + 0.3 * pace.mean()
    rounds = np.array([v for x in t for v in (x["round"], x["lastRound"])], float)
    sd = float(np.std(rounds, ddof=1)) if len(rounds) > 3 else 30.0
    rng = np.random.default_rng(seed)
    res = {}
    for style, (k, dm) in (STYLES.items() if me_style is None else [(me_style, STYLES[me_style])]):
        out = {}
        for me in ("TP23", "TP8"):
            if me not in names:
                continue
            i = names.index(me)
            mu = np.tile(pace, (n, 1)); s = np.full(len(names), sd)
            mu[:, i] += dm; s[i] *= k
            # sum of `left` independent rounds: mean = pace·left, SD = spread·√left
            final = tot + rng.normal(0, 1, size=(n, len(names))) * s * np.sqrt(left) + mu * left
            rank = (-final).argsort(axis=1).argsort(axis=1)
            out[me] = {"p_first": round(float((rank[:, i] == 0).mean()), 3), "p_top3": round(float((rank[:, i] <= 2).mean()), 3)}
        res[style] = out
    # baseline table for everyone (balanced)
    mu = pace * left; final = tot + rng.normal(0, 1, size=(n, len(names))) * sd * np.sqrt(left) + mu
    rank = (-final).argsort(axis=1).argsort(axis=1)
    table = [{"name": names[j], "total": int(tot[j]), "pace": round(float(tot[j] / played), 1),
              "proj": int(round(tot[j] + pace[j] * left)), "p_first": round(float((rank[:, j] == 0).mean()), 3),
              "p_top3": round(float((rank[:, j] <= 2).mean()), 3)} for j in range(len(names))]
    table.sort(key=lambda r: -r["total"])
    lead = table[0]
    need = {me: round((lead["total"] - tot[names.index(me)]) / left, 1) for me in ("TP23", "TP8") if me in names}
    best_style = {me: max(res, key=lambda s: res[s][me]["p_first"]) for me in need}
    return {"after_round": played, "rounds_left": left, "round_sd": round(sd, 1), "table": table, "styles": res,
            "per_round_to_catch_leader": need, "best_style": best_style, "leader": lead["name"]}


if __name__ == "__main__":
    print(json.dumps(simulate(), ensure_ascii=False, indent=1))
