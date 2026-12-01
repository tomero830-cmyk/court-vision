"""Ghost of #1 + live round.
ghost: the national leader's squad (latest read-only snapshot) → his most likely lineup this round (3 transfers, max expected points).
live: Sport5 points from the EuroLeague live box scores for this round, for my team and the ghost, with a projected final."""
import json, os, subprocess, time
import pandas as pd
import fetch_boxscores as FB
import national as N
import optimizer as O

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")
MULT = {"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1}
ROLE_EN = {"קפטן": "captain", "חמישייה": "starter", "ספסל": "bench", "מאמן": "coach"}
_CACHE = {}


def leader():
    df, rnd = N.load()
    r = df[df["pos"] == 1].iloc[0]
    return {"user_id": int(r["user_id"]), "total": int(r["total"]), "ids": r["ids"], "captain": int(r["captain"]), "after_round": rnd}


def ghost_lineup(p):
    L = leader()
    pk, _, st = O.solve(p, L["ids"], 3, 0.0, None, 0.0, 15.0)
    return L, pk


def arrange(p, ids):
    a, _, st = O.solve(p, ids, 0, 0.0); return a


def _get(url, ttl=55):
    now = time.time()
    if url in _CACHE and now - _CACHE[url][0] < ttl:
        return _CACHE[url][1]
    try:
        raw = subprocess.run(["curl", "-s", "-f", "-m", "20", url], capture_output=True, check=True).stdout
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        data = None
    _CACHE[url] = (now, data)
    return data


def live_points(rnd, season="E2026"):
    """{EL player name: live sport5 pts, minutes} + {team code: margin, status} for every game of the round"""
    games = _get(FB.GAMES_URL.format(s=season), ttl=120)
    games = (games or {}).get("data") or json.load(open(os.path.join(D, "raw_v3", season, "_games.json"), encoding="utf-8"))["data"]
    games = [g for g in games if g["phaseType"]["code"] == "RS" and g["round"] == rnd]
    pts, teams = {}, {}
    for g in games:
        home, away = g["local"]["club"]["code"], g["road"]["club"]["code"]
        cached = os.path.join(D, "raw_v3", season, f"{g['gameCode']}.json")
        box = json.load(open(cached, encoding="utf-8")) if g.get("played") and os.path.exists(cached) else _get(FB.BOX_URL.format(s=season, g=g["gameCode"]))
        if not box:
            teams[home] = teams[away] = {"status": "not started", "margin": 0, "frac": 0.0}; continue
        rows = FB.v3_to_rows(box, home, away)
        mins = {home: 0.0, away: 0.0}; score = {home: 0, away: 0}
        for r in rows:
            m = FB.minutes(r["Minutes"]); mins[r["Team"]] += m; score[r["Team"]] += r["Points"]
            pts[r["Player"]] = {"pts": FB.sport5_points(r, True), "min": round(m, 1)}
        frac = min(1.0, max(mins.values()) / 200.0)
        done = bool(g.get("played")) or frac >= 0.999
        st = "final" if done else ("live" if frac > 0 else "not started")
        teams[home] = {"status": st, "margin": score[home] - score[away], "frac": 1.0 if done else frac, "opp": away}
        teams[away] = {"status": st, "margin": score[away] - score[home], "frac": 1.0 if done else frac, "opp": home}
    return pts, teams


def score_lineup(lineup, p, rnd, name=None):
    """live + projected final for a lineup (roles from the optimizer arrangement)"""
    lp, tm = live_points(rnd)
    rows, live_tot, proj_tot = [], 0.0, 0.0
    for _, r in lineup.iterrows():
        w = MULT[r["role"]]; t = tm.get(r["team"], {"status": "not started", "frac": 0.0, "margin": 0})
        if r["position"] == "Coach":
            m = t["margin"]; now = (5 + abs(m)) * (1 if m > 0 else -1) if t["status"] == "final" and m != 0 else 0.0
            proj = now if t["status"] == "final" else float(r["pred"])
        else:
            x = lp.get(r.get("el_player"), {"pts": 0, "min": 0}); now = float(x["pts"])
            proj = now if t["status"] == "final" else now + float(r["pred"]) * (1 - t["frac"])
        live_tot += w * now; proj_tot += w * proj
        rows.append({"id": int(r["s5_id"]), "name": name(r) if name else r["name"], "role": ROLE_EN[r["role"]], "pred": round(float(r["pred"]), 1), "now": round(float(now), 1), "proj": round(float(proj), 1), "status": t["status"]})
    return {"live": round(live_tot, 1), "proj": round(proj_tot, 1), "exp": round(float((lineup["pred"] * lineup["role"].map(MULT)).sum()), 1), "rows": rows,
            "games_done": sum(1 for v in tm.values() if v["status"] == "final") // 2, "games": len(tm) // 2}


def swing(mine, gh, p, name):
    """players whose points move the gap: weight in my lineup minus weight in the ghost's"""
    wm = dict(zip(mine["s5_id"], mine["role"].map(MULT))); wg = dict(zip(gh["s5_id"], gh["role"].map(MULT)))
    pi = p.drop_duplicates("s5_id").set_index("s5_id"); out = []
    for sid in set(wm) | set(wg):
        d = wm.get(sid, 0) - wg.get(sid, 0)
        if d == 0 or sid not in pi.index:
            continue
        out.append({"id": int(sid), "name": name(pi.loc[sid]), "weight": d, "exp": round(d * float(pi.at[sid, "pred"]), 1),
                    "side": "yours" if d > 0 else "his"})
    return sorted(out, key=lambda x: -abs(x["exp"]))
