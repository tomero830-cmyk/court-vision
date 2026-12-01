"""Court Vision – שרת מקומי לממשק (ספרייה סטנדרטית + המודל הקיים).
הרצה: .venv/bin/python server.py  → http://localhost:8502
ממליץ בלבד – לא מבצע שום פעולה בחשבון ספורט 5.
"""
import glob, itertools, json, os, re, subprocess, datetime as dt
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import pandas as pd
import optimizer as O
from explain import reasons, reasons_en, TEAM_HE

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
UI = os.path.join(HERE, "ui")
MULT = {"קפטן": 2, "חמישייה": 1, "ספסל": 0.5, "מאמן": 1}


def clean(v):
    if isinstance(v, float) and (v != v):
        return None
    return v


FUT = {}  # future rounds' predictions: {round: DataFrame[s5_id, pred, opponent]}


def load_future():
    FUT.clear()
    try:
        r0 = round_info()["round"]
    except Exception:
        return FUT
    for k in (1, 2):
        f = os.path.join(D, f"predictions_round{r0 + k}.csv")
        if os.path.exists(f):
            FUT[r0 + k] = pd.read_csv(f)[["s5_id", "pred", "opponent"]].drop_duplicates("s5_id").set_index("s5_id")
    return FUT


def load_pred():
    load_future()
    p = pd.read_csv(os.path.join(D, "predictions_next.csv"))
    if os.path.exists(os.path.join(D, "ownership.csv")):
        p = p.merge(pd.read_csv(os.path.join(D, "ownership.csv")), on="s5_id", how="left")
    ov = os.path.join(D, "overrides.csv")
    if os.path.exists(ov):
        o = pd.read_csv(ov)
        p = p.merge(o[["s5_id", "mult", "note"]].rename(columns={"note": "my_note"}), on="s5_id", how="left")
        p["pred"] = p["pred"] * p["mult"].fillna(1.0)
    # anti winner's-curse shrink, tuned by the full-system backtest (backtest_system.py → data/selection.json)
    sel = os.path.join(D, "selection.json")
    if os.path.exists(sel):
        try:
            import backtest_system as BT
            p = BT.shrink(p, float(json.load(open(sel))["best"]["k"]))
        except Exception as ex:
            print("shrink skipped:", ex)
    return p


def _team_en():
    try:
        g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
        return {x[k]["club"]["code"]: x[k]["club"]["abbreviatedName"] for x in g for k in ("local", "road")}
    except Exception:
        return {}


TEAM_EN = _team_en()


def _coach_en():
    """latest head coach per club, from the boxscores ("LAST, FIRST" → "First Last")"""
    out = {}
    files = sorted(glob.glob(os.path.join(D, "raw_v3", "E2026", "[0-9]*.json")), key=lambda f: -int(re.findall(r"\d+", os.path.basename(f))[0]))
    gm = {}
    try:
        for x in json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]:
            gm[x["gameCode"]] = (x["local"]["club"]["code"], x["road"]["club"]["code"])
    except Exception:
        return out
    for f in files:
        code = int(re.findall(r"\d+", os.path.basename(f))[0])
        if code not in gm:
            continue
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for side, team in zip(("local", "road"), gm[code]):
            c = (d.get(side) or {}).get("coach") or {}
            if team not in out and c.get("name"):
                last, _, first = c["name"].partition(",")
                out[team] = f"{first.strip().title()} {last.strip().title()}".strip()
        if len(out) >= len(TEAM_EN):
            break
    return out


COACH_EN = _coach_en()


_ODDS = {}


def coach_odds():
    try:
        rn = round_info()["round"]
    except Exception:
        return {}
    f = os.path.join(D, "odds", f"odds_round{rn}.csv")
    if not os.path.exists(f):
        return {}
    m = os.path.getmtime(f)
    if _ODDS.get("m") != m:
        d = pd.read_csv(f)
        _ODDS.clear(); _ODDS["m"] = m; _ODDS["t"] = {r["team"]: r for _, r in d.iterrows() if pd.notna(r.get("p_win"))}
    return _ODDS["t"]


def name_en(r):
    if r.get("position") == "Coach":
        return COACH_EN.get(r["team"], f"{TEAM_EN.get(r['team'], r['team'])} coach")
    el = r.get("el_player")
    if isinstance(el, str) and el:
        last, _, first = el.partition(",")
        fix = lambda w: w.upper() if len(w) <= 2 else w.title()
        return " ".join(fix(w) for w in f"{first.strip()} {last.strip()}".split())
    return r["name"]


def log_squad(team, ids, roles=None):
    """keeps the squad you actually play each round (for the learning loop: your choices vs the recommendation)"""
    try:
        rnd = round_info()["round"]; f = os.path.join(D, "squad_history.csv")
        h = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=["round", "team", "s5_ids", "saved", "roles"])
        h = h[~((h["round"] == rnd) & (h["team"] == team))]
        h = pd.concat([h, pd.DataFrame([{"round": rnd, "team": team, "s5_ids": ",".join(str(int(x)) for x in ids), "saved": dt.datetime.now().isoformat(timespec="minutes"),
                                         "roles": json.dumps(roles or {})}])])
        h.to_csv(f, index=False)
    except Exception as ex:
        print("squad log failed:", ex)


def log_instinct(team, ids, note=""):
    """instinct log: what you actually played vs what the app recommended, plus your one-line why"""
    try:
        rec = LAST_REC.get(team)
        if not rec:
            return
        mine = [int(x) for x in ids]; f = os.path.join(D, "instincts.csv")
        row = {"round": round_info()["round"], "team": team, "rec_ids": ",".join(map(str, rec)), "my_ids": ",".join(map(str, mine)),
               "kept_out": ",".join(str(x) for x in rec if x not in mine), "my_own": ",".join(str(x) for x in mine if x not in rec),
               "followed": int(set(rec) == set(mine)), "note": note or "", "saved": dt.datetime.now().isoformat(timespec="minutes")}
        h = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=list(row))
        h = h[~((h["round"] == row["round"]) & (h["team"] == team))]
        pd.concat([h, pd.DataFrame([row])]).to_csv(f, index=False)
    except Exception as ex:
        print("instinct log failed:", ex)


def squads():
    return pd.read_csv(os.path.join(D, "squads.csv"))


def round_info():
    g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
    rs = [x for x in g if x["phaseType"]["code"] == "RS" and not x["played"]]
    r = min(x["round"] for x in rs)
    games = sorted([x for x in rs if x["round"] == r], key=lambda x: x["utcDate"])
    first = dt.datetime.fromisoformat(games[0]["utcDate"].replace("Z", "+00:00"))
    return {"round": r, "first_game_utc": first.isoformat(), "deadline_utc": (first - dt.timedelta(minutes=30)).isoformat(),
            "games": [{"home": x["local"]["club"]["code"], "away": x["road"]["club"]["code"], "home_he": TEAM_HE.get(x["local"]["club"]["code"]),
                       "away_he": TEAM_HE.get(x["road"]["club"]["code"]), "utc": x["utcDate"]} for x in games]}


_STREAK = {}


def streak_info():
    """per player (EuroLeague name): games played this season + streak tag from the 44k-game study (research.md part I):
    minutes-driven streaks persist, shooting-only streaks fade back to the average"""
    if _STREAK:
        return _STREAK
    try:
        g = pd.concat([pd.read_csv(os.path.join(D, f"player_games_E{y}.csv")) for y in (2025, 2026)])
        g = g[g["minutes"] > 0].sort_values(["player", "date"])
        for pl, x in g.groupby("player"):
            n_season = int((x["season"] == "E2026").sum())
            if len(x) < 8:
                _STREAK[pl] = {"games": n_season, "tag": None}; continue
            hist, last = x.iloc[:-3], x.iloc[-3:]
            base = hist["s5_pts"].ewm(span=20).mean().iloc[-1]; bmin = hist["minutes"].ewm(span=20).mean().iloc[-1]; sd = hist["s5_pts"].tail(20).std()
            dp, dm = last["s5_pts"].mean() - base, last["minutes"].mean() - bmin
            tag = None
            if dp > 0.5 * sd:
                tag = "Minutes streak – likely real" if dm > 3 else "Shooting streak – expect his average"
            elif dp < -0.5 * sd:
                tag = "Minutes down – real dip" if dm < -3 else "Cold shooting – expect a bounce back"
            _STREAK[pl] = {"games": n_season, "tag": tag, "base": round(float(base), 1), "last3": round(float(last["s5_pts"].mean()), 1)}
    except Exception as ex:
        print("streak info failed:", ex)
    return _STREAK


def player_row(r):
    why_en = reasons_en(r)
    if r.get("position") == "Coach":
        o = coach_odds().get(r["team"])
        if o is not None:
            why_en = f"Bookmakers: {o['p_win'] * 100:.0f}% to win" + (f", by {o['exp_margin']:+.1f}" if pd.notna(o.get("exp_margin")) else "") + (f" vs {TEAM_EN.get(o['opponent'], o['opponent'])}" if isinstance(o.get("opponent"), str) else "") + (" · " + why_en if why_en else "")
    return {"id": int(r["s5_id"]), "name": r["name"], "name_en": name_en(r), "why_en": why_en, "team": r["team"], "team_he": TEAM_HE.get(r["team"], r["team"]),
            "pos": r["position"], "price": float(r["price_m"]), "pred": round(float(r["pred"]), 1),
            "low": clean(r.get("low")), "high": clean(r.get("high")), "opp": TEAM_HE.get(r.get("opponent"), "") if isinstance(r.get("opponent"), str) else "",
            "home": clean(r.get("why_home")), "own": clean(r.get("own")), "injury": r.get("injury") if isinstance(r.get("injury"), str) else None,
            "why": reasons(r), "note": r.get("my_note") if isinstance(r.get("my_note"), str) else None, "el": r.get("el_player") if isinstance(r.get("el_player"), str) else None,
            "games": (streak_info().get(r.get("el_player")) or {}).get("games"), "streak": (streak_info().get(r.get("el_player")) or {}).get("tag"),
            "base": (streak_info().get(r.get("el_player")) or {}).get("base"), "last3": (streak_info().get(r.get("el_player")) or {}).get("last3"),
            "team_en": TEAM_EN.get(r["team"], r["team"]), "opp_en": TEAM_EN.get(r.get("opponent"), "") if isinstance(r.get("opponent"), str) else "",
            "next": [{"round": int(rn), "opp": TEAM_HE.get(fp.at[r["s5_id"], "opponent"], "") if r["s5_id"] in fp.index and isinstance(fp.at[r["s5_id"], "opponent"], str) else "",
                      "opp_en": TEAM_EN.get(fp.at[r["s5_id"], "opponent"], "") if r["s5_id"] in fp.index and isinstance(fp.at[r["s5_id"], "opponent"], str) else "",
                      "pred": round(float(fp.at[r["s5_id"], "pred"]) * (float(r["mult"]) if "mult" in r and pd.notna(r.get("mult")) else 1.0), 1) if r["s5_id"] in fp.index else None}
                     for rn, fp in sorted(FUT.items())]}


def beat_rival(team, p):
    """the leader you are chasing (highest total among teams above you), with his best arrangement this round"""
    rv = os.path.join(D, "rivals.csv")
    if not os.path.exists(rv):
        return None
    r = pd.read_csv(rv); r = r[r["above_of"].astype(str).str.split(",").apply(lambda a: team in a)]
    if r.empty:
        return None
    top = r.sort_values("total", ascending=False).iloc[0]
    ids = [int(x) for x in str(top["s5_ids"]).split(",")]
    arr, _, st_ = O.solve(p, ids, 0, 0.0)
    if st_ != "Optimal":
        return None
    return {"team": top["team"], "lineup": arr, "exp": float((arr["pred"] * arr["role"].map(MULT)).sum())}


def p_beat(mine, rival, p, margin=0.0):
    """P(my round score > rival's): normal approx. Shared players with the same role cancel out;
    spread per player = (high-low)/2.56 (10–90% range), coaches ~12 (margin SD)."""
    import math
    w_me = dict(zip(mine["s5_id"], mine["role"].map(MULT))); w_r = dict(zip(rival["lineup"]["s5_id"], rival["lineup"]["role"].map(MULT)))
    pi = p.drop_duplicates("s5_id").set_index("s5_id")
    mu, var = 0.0, 0.0
    for sid in set(w_me) | set(w_r):
        c = w_me.get(sid, 0) - w_r.get(sid, 0)
        if c == 0 or sid not in pi.index:
            continue
        row = pi.loc[sid]
        sd = 12.1 if row["position"] == "Coach" else (float(row["high"]) - float(row["low"])) / 2.56 if pd.notna(row.get("high")) and pd.notna(row.get("low")) else 0.45 * max(float(row["pred"]), 4)
        mu += c * float(row["pred"]); var += (c * sd) ** 2
    mu -= margin
    if var <= 0:
        return 1.0 if mu > 0 else 0.0 if mu < 0 else 0.5
    return 0.5 * (1 + math.erf(mu / math.sqrt(2 * var)))


LAST_REC = {}


def national_field(p):
    """the 10 national leaders, each in his best arrangement this round (from the latest read-only snapshot)"""
    import national as N
    out = []
    for f in N.field_squads(10):
        arr, _, st_ = O.solve(p, f["ids"], 0, 0.0)
        if st_ == "Optimal":
            out.append({"team": f"#{f['pos']}", "lineup": arr, "exp": float((arr["pred"] * arr["role"].map(MULT)).sum())})
    return out


def p_title(r_, field, p, need):
    """chance this round to gain at least `need` points on the national leaders (avg over the top 10)"""
    return sum(p_beat(r_, f, p, need) for f in field) / len(field) if field else None


def confidence(r):
    """trust layer: Safe / Medium / Risky from the 10–90% range and the chance he plays"""
    pred = max(float(r.get("pred") or 0), 1.0); lo, hi = r.get("low"), r.get("high")
    spread = (float(hi) - float(lo)) / pred if pd.notna(lo) and pd.notna(hi) else 1.2
    pp = float(r.get("p_play")) if pd.notna(r.get("p_play")) else 1.0
    if r.get("position") == "Coach":
        return "Medium"
    if pp < 0.75 or spread > 1.6:
        return "Risky"
    return "Safe" if spread < 1.0 and pp >= 0.9 else "Medium"


def devils_advocate(rec, cur, p, eo=None):
    """the second opinion: the strongest arguments against this recommendation"""
    pts = []
    pi = p.drop_duplicates("s5_id").set_index("s5_id")
    cap = rec[rec["role"] == "קפטן"].iloc[0]
    st = rec[rec["role"].isin(["חמישייה"])].sort_values("pred", ascending=False)
    if len(st) and float(st.iloc[0]["pred"]) > 0.85 * float(cap["pred"]):
        pts.append(f"Captain is close: {name_en(cap)} {cap['pred']:.1f} vs {name_en(st.iloc[0])} {st.iloc[0]['pred']:.1f}. One bad night flips it.")
    new = rec[~rec["s5_id"].isin(cur)]
    for _, r in new.iterrows():
        c = confidence(r)
        if c == "Risky":
            pts.append(f"{name_en(r)} is a risky buy (range {r['low']:.0f}–{r['high']:.0f}" + (f", {float(r['p_play']) * 100:.0f}% to play" if pd.notna(r.get('p_play')) and float(r['p_play']) < 0.95 else "") + ").")
    if eo is not None:
        hot = eo[eo["eo_top100"] >= 0.9]
        for _, e in hot.iterrows():
            sid = int(e["s5_id"])
            if sid not in set(rec["s5_id"]) and sid in pi.index:
                pts.append(f"You don't own {name_en(pi.loc[sid])} – {e['own_top100'] * 100:.0f}% of the national top 100 do. If he scores {pi.loc[sid]['pred']:.0f}+, you fall further behind.")
    sold = p[p["s5_id"].isin(cur) & ~p["s5_id"].isin(rec["s5_id"])]
    for _, r in sold.iterrows():
        if pd.notna(r.get("high")) and float(r["high"]) >= 30:
            pts.append(f"Selling {name_en(r)} leaves upside behind: his ceiling is {r['high']:.0f}.")
    return pts[:4] or ["No strong argument against it this round. The main risk is ordinary variance."]


def track_record():
    """how the model's own lineups scored vs what it predicted (learning loop), plus the system backtest"""
    out = {}
    try:
        L = json.load(open(os.path.join(D, "learning.json")))
        rs = L["rounds"][-5:]
        out["rounds"] = [{"round": r["round"], "pred": r.get("model_lineup_pred"), "actual": r.get("model_lineup_actual"), "in_range": r.get("in_range"), "mae": r.get("mae")} for r in rs]
        out["in_range"] = round(sum(r.get("in_range") or 0 for r in rs) / len(rs), 2)
    except Exception:
        pass
    try:
        out["backtest_avg"] = json.load(open(os.path.join(D, "selection.json")))["best"].get("avg")
    except Exception:
        pass
    return out


def vice_of(lineup):
    """Sport5: a vice-captain (in the five) takes over if the captain doesn't play – pick the best other starter who is likely to play"""
    st = lineup[lineup["role"] == "חמישייה"].copy()
    if st.empty:
        return None
    pp = st["p_play"].fillna(1.0) if "p_play" in st.columns else 1.0
    st["v"] = st["pred"] * pp
    return int(st.sort_values("v", ascending=False).iloc[0]["s5_id"])


def recommend(q):
    p = load_pred(); sq = squads()
    team = q.get("team", ["TP8"])[0]
    cur = [int(x) for x in str(sq.loc[sq["team"] == team, "s5_ids"].iloc[0]).split(",")]
    tr = int(q.get("tr", ["3"])[0]); chase = float(q.get("chase", ["0.5"])[0]); coach = float(q.get("coach", ["7"])[0])
    avoid = []
    if q.get("avoid", ["1"])[0] == "1":
        for s in sq.loc[sq["team"] != team, "s5_ids"]:
            avoid += [int(x) for x in str(s).split(",")]
    rv = os.path.join(D, "rivals.csv")
    if q.get("rivals", ["1"])[0] == "1" and os.path.exists(rv):
        for _, r in pd.read_csv(rv).iterrows():
            if team in str(r["above_of"]).split(","):
                avoid += [int(x) for x in str(r["s5_ids"]).split(",")]
    base, _, _ = O.solve(p, cur, 0, 0.0)
    h = int(q.get("h", ["1"])[0]); horizon = None
    nocap = [int(x) for x in q.get("nocap", [""])[0].split(",") if x]

    def pick(cap, ch):
        if h > 1 and FUT:
            # plan for the next rounds too: this round + 0.8·next + 0.6·the one after (later rounds are less certain)
            pobj = p.copy(); mult = p["mult"].fillna(1.0) if "mult" in p.columns else 1.0
            for w, (rn, fp) in zip((0.8, 0.6), sorted(FUT.items())):
                pobj["pred"] = pobj["pred"] + w * p["s5_id"].map(fp["pred"]).fillna(0.0) * mult
            pk, _, st_ = O.solve(pobj, cur, tr, ch, avoid, 0.15, cap)
            if st_ != "Optimal":
                return None
            r_, _, st_ = O.solve(p, list(pk["s5_id"]), 0, 0.0)  # best five/captain THIS round with the chosen 9
        else:
            r_, _, st_ = O.solve(p, cur, tr, ch, avoid, 0.15, cap, nocap)
        return r_ if st_ == "Optimal" else None

    ev = lambda r_: float((r_["pred"] * r_["role"].map(MULT)).sum())
    # smart coach: also try the big-win coaches (no price cap) and keep whichever lineup scores more
    caps = [coach] + ([15.0] if q.get("smart", ["1"])[0] == "1" and coach < 14 else [])
    rival = beat_rival(team, p)
    goal = q.get("goal", ["points"])[0]
    chases = [chase] if goal != "beat" or not rival else sorted({chase, -0.5, 0.0, 0.25, 0.5, 1.0})
    title = None; field = []; eo = None
    try:
        import national as N
        eo = N.eo(); tg = N.targets()
    except Exception:
        tg = None
    if goal == "title" and tg and team in tg["teams"]:
        # differentials are measured against the national top 100, not the friends league
        p = p.drop(columns=[c for c in ("own",) if c in p.columns]).merge(eo[["s5_id", "own_top100"]].rename(columns={"own_top100": "own"}), on="s5_id", how="left")
        field = national_field(p); need = tg["teams"][team]["need_per_round"]
        chases = sorted({chase, 0.0, 0.25, 0.5, 1.0, 1.5})
    cands = []
    for cap in caps:
        for ch in chases:
            r_ = pick(cap, ch)
            if r_ is not None:
                cands.append((cap, ch, r_, ev(r_), p_title(r_, field, p, need) if field else p_beat(r_, rival, p) if rival else None))
    if not cands:
        return {"status": "Infeasible"}
    # the "Coach up to" bar is a hard limit; the big-win coach only shows up as a tip (coach_note)
    allowed = [c for c in cands if c[0] == coach] or cands
    if (goal == "beat" and rival) or (goal == "title" and field):
        cap_used, ch_used, rec, _, _ = max(allowed, key=lambda c: (c[4], c[3]))
    else:
        cap_used, ch_used, rec, _, _ = max(allowed, key=lambda c: c[3])
    coach_note = None
    if len(caps) > 1:
        same_ch = [c for c in cands if c[1] == ch_used]
        cheap = next((c for c in same_ch if c[0] == coach), None); big = next((c for c in same_ch if c[0] == 15.0), None)
        if cheap is not None and big is not None:
            ck = lambda r_: r_[r_["role"] == "מאמן"].iloc[0]
            cc, bc = ck(cheap[2]), ck(big[2])
            if int(cc["s5_id"]) != int(bc["s5_id"]):
                d = big[3] - cheap[3]
                coach_note = {"cheap": name_en(cc), "cheap_price": float(cc["price_m"]), "big": name_en(bc), "big_price": float(bc["price_m"]),
                              "diff": round(d, 1), "chosen": "big" if cap_used == 15.0 else "cheap"}
    beat = None
    if rival:
        beat = {"rival": rival["team"], "rival_exp": round(rival["exp"], 1), "p_beat": round(p_beat(rec, rival, p), 3),
                "goal": goal, "chase_used": ch_used}
    if field:
        cap_r = rec[rec["role"] == "קפטן"].iloc[0]; ev_ = eo.set_index("s5_id")
        diffs = [name_en(r) for _, r in rec.iterrows() if int(r["s5_id"]) in ev_.index and ev_.at[int(r["s5_id"]), "own_top100"] < 0.1 and r["role"] != "ספסל"]
        t = tg["teams"][team]
        title = {"pos": t["pos"], "total": t["total"], "gap_1st": t["gap_1st"], "need": need, "rounds_left": tg["rounds_left"], "bonuses_left": t["bonuses_left"],
                 "field_bonuses_left": tg["top100_bonuses_left_avg"], "p_round": round(p_title(rec, field, p, need), 3),
                 "p_round_now": round(p_title(base, field, p, need), 3), "field_exp": round(sum(f["exp"] for f in field) / len(field), 1),
                 "captain_eo": round(float(ev_.at[int(cap_r["s5_id"]), "cap_top100"]) if int(cap_r["s5_id"]) in ev_.index else 0.0, 2),
                 "differentials": diffs, "chase_used": ch_used, "after_round": tg["after_round"]}
    # risk-aware captain: every starter as captain – expected points vs the chance it gives in the race (title or friends-league leader)
    captains = []
    try:
        import national as N
        fe = N.eo_sample("friends").set_index("s5_id"); te = (eo if eo is not None else N.eo()).set_index("s5_id")
        st_ = rec[rec["role"].isin(["קפטן", "חמישייה"])]
        for _, c in st_.iterrows():
            alt = rec.copy(); alt.loc[alt["role"] == "קפטן", "role"] = "חמישייה"; alt.loc[alt["s5_id"] == c["s5_id"], "role"] = "קפטן"
            sid = int(c["s5_id"])
            captains.append({"id": sid, "name": name_en(c), "ev": round(float((alt["pred"] * alt["role"].map(MULT)).sum()), 1),
                             "cap_top100": round(float(te.at[sid, "cap_top100"]) if sid in te.index else 0.0, 2),
                             "cap_friends": round(float(fe.at[sid, "cap"]) if sid in fe.index else 0.0, 2),
                             "p_race": round(p_title(alt, field, p, need), 3) if field else (round(p_beat(alt, rival, p), 3) if rival else None),
                             "chosen": bool(c["role"] == "קפטן")})
        captains.sort(key=lambda x: -(x["p_race"] if x["p_race"] is not None else x["ev"]))
    except Exception as ex:
        print("captain options failed:", ex)
    if FUT:
        def squad_value(ids, frame):
            d = p[["s5_id", "name", "team_id", "team", "position", "price_m", "high", "low"]].copy(); d["pred"] = p["s5_id"].map(frame["pred"]).fillna(0.0) * (p["mult"].fillna(1.0) if "mult" in p.columns else 1.0)
            a, _, st_ = O.solve(d, list(ids), 0, 0.0)
            return float((a["pred"] * a["role"].map(MULT)).sum()) if st_ == "Optimal" else None
        per = [{"round": round_info()["round"], "now": round(float((base["pred"] * base["role"].map(MULT)).sum()), 1), "rec": round(float((rec["pred"] * rec["role"].map(MULT)).sum()), 1)}]
        for rn, fp in sorted(FUT.items()):
            a, b = squad_value(cur, fp), squad_value(rec["s5_id"], fp)
            per.append({"round": int(rn), "now": None if a is None else round(a, 1), "rec": None if b is None else round(b, 1)})
        horizon = {"per_round": per, "now": round(sum(x["now"] or 0 for x in per), 1), "rec": round(sum(x["rec"] or 0 for x in per), 1), "mode": h}
    e0 = float((base["pred"] * base["role"].map(MULT)).sum()); e1 = float((rec["pred"] * rec["role"].map(MULT)).sum())
    roles = dict(zip(rec["s5_id"], rec["role"]))
    lineup = [dict(player_row(r), role=roles[r["s5_id"]], new=int(r["s5_id"] not in cur), conf=confidence(r)) for _, r in rec.iterrows()]
    LAST_REC[team] = [int(x) for x in rec["s5_id"]]
    outs = [player_row(r) for _, r in p[p["s5_id"].isin(cur) & ~p["s5_id"].isin(rec["s5_id"])].iterrows()]
    st = rec[rec["role"].isin(["קפטן", "חמישייה"])]; bn = rec[rec["role"] == "ספסל"]
    checks = [
        {"label": "תקציב", "ok": bool(rec["price_m"].sum() <= 100), "detail": f"{rec['price_m'].sum():.0f}M מתוך 100M"},
        {"label": "עמדות בחמישייה", "ok": all(O.START_BOUNDS[k][0] <= (st["position"] == k).sum() <= O.START_BOUNDS[k][1] for k in O.START_BOUNDS), "detail": "1–3 גארדים, 1–3 פורוורדים, 1–2 סנטרים"},
        {"label": "ספסל", "ok": sorted(bn["position"]) == ["C", "F", "G"], "detail": "גארד, פורוורד וסנטר"},
        {"label": "עד 2 מכל קבוצה", "ok": bool(rec.groupby("team_id").size().max() <= 2), "detail": "כולל המאמן"},
        {"label": "חילופים", "ok": len(outs) <= tr, "detail": f"{len(outs)} מתוך {tr}"},
    ]
    if os.path.exists(rv):
        for _, r in pd.read_csv(rv).iterrows():
            if team not in str(r["above_of"]).split(","):
                continue
            ids = {int(x) for x in str(r["s5_ids"]).split(",")}
            mine = set(int(x) for x in rec["s5_id"])
            diff = rec[~rec["s5_id"].isin(ids)]
            gain = float((diff["pred"] * diff["role"].map(MULT)).sum())
            checks.append({"label": f"מול {r['team']}: {len(mine - ids)} שונים, {len(mine & ids)} משותפים", "ok": True,
                           "detail": f"צפי נקודות מהשחקנים שאין לו: {gain:.0f}. הסגל שלו לפני חילופי המחזור (נקרא {r['read_on']})"})
    return {"status": "ok", "team": team, "now": round(e0, 1), "rec": round(e1, 1), "lineup": lineup, "out": outs, "checks": checks,
            "budget": float(rec["price_m"].sum()), "horizon": horizon, "coach_note": coach_note, "beat": beat,
            "vice": vice_of(rec), "title": title, "captains": captains,
            "trust": {"against": devils_advocate(rec, cur, p, eo), "record": track_record()}}


def players(q):
    p = load_pred()
    return [player_row(r) for _, r in p.sort_values("pred", ascending=False).iterrows()]


def player_form(q):
    el = q.get("el", [""])[0]
    pg = pd.read_csv(os.path.join(D, "player_games_E2026.csv"))
    g = pg[(pg["player"] == el)].sort_values("round")
    return [{"round": int(r["round"]), "pts": int(r["s5_pts"]), "min": round(float(r["minutes"]), 0), "opp": TEAM_HE.get(r["opponent"], r["opponent"]), "home": int(r["home"])} for _, r in g.iterrows()]


def injuries(q):
    f = sorted(glob.glob(os.path.join(D, "injury", "status_round[0-9]*.csv")), key=lambda x: int(re.findall(r"\d+", os.path.basename(x))[0]))
    if not f:
        return {"round": None, "rows": []}
    i = pd.read_csv(f[-1]).drop_duplicates("player_id"); p = load_pred(); sq = squads()
    mine = {}
    for _, s in sq.iterrows():
        for x in str(s["s5_ids"]).split(","):
            el = p.loc[p["s5_id"] == int(x), "el_player"]
            if len(el) and isinstance(el.iloc[0], str):
                mine.setdefault(el.iloc[0], []).append(s["team"])
    g = lambda r, k: (None if k not in r or pd.isna(r[k]) else (int(r[k]) if isinstance(r[k], float) and float(r[k]).is_integer() else r[k]))
    rows = [{"player": r["player"], "team_he": TEAM_HE.get(r["team"], r["team"]), "team_en": TEAM_EN.get(r["team"], r["team"]), "status": r["status"], "text": r["text"], "mine": mine.get(r["player"], []),
             "injury": g(r, "injury"), "since_round": g(r, "since_round"), "since_date": g(r, "since_date"), "return_from": g(r, "return_from"),
             "return_to": g(r, "return_to"), "return_note": g(r, "return_note"), "next_round": g(r, "next_round"), "next_status": g(r, "next_status")}
            for _, r in i.iterrows()]
    rd = i["report_date"].iloc[0] if "report_date" in i.columns and len(i) else None
    return {"round": os.path.basename(f[-1]).replace("status_round", "").replace(".csv", ""), "report_date": None if pd.isna(rd) else rd, "rows": rows}


def evaluate(q):
    """Your own plan: any 9-man squad (8 players + coach) → best five/bench/captain inside it, expected points and rule checks."""
    p = load_pred(); sq = squads()
    team = q.get("team", ["TP8"])[0]
    cur = [int(x) for x in str(sq.loc[sq["team"] == team, "s5_ids"].iloc[0]).split(",")]
    ids = [int(x) for x in q.get("ids", [""])[0].split(",") if x]
    cap = int(q.get("captain", ["0"])[0] or 0); tr = int(q.get("tr", ["3"])[0])
    d = p[p["s5_id"].isin(ids)].drop_duplicates("s5_id")
    coach = d[d["position"] == "Coach"]; pl = d[d["position"] != "Coach"].reset_index(drop=True)
    best = None
    for combo in itertools.combinations(range(len(pl)), 5):
        st = pl.iloc[list(combo)]; bn = pl.drop(st.index)
        cnt = st["position"].value_counts()
        if not all(lo <= cnt.get(k, 0) <= hi for k, (lo, hi) in O.START_BOUNDS.items()):
            continue
        if sorted(bn["position"]) != sorted(k for k, n in O.BENCH.items() for _ in range(n)):
            continue
        if cap and cap in set(pl["s5_id"]) and cap not in set(st["s5_id"]):
            continue
        c = cap if cap in set(st["s5_id"]) else int(st.loc[st["pred"].idxmax(), "s5_id"])
        tot = st["pred"].sum() + st.loc[st["s5_id"] == c, "pred"].sum() + 0.5 * bn["pred"].sum() + coach["pred"].sum()
        if best is None or tot > best[0]:
            best = (float(tot), st, bn, c)
    outs = [player_row(r) for _, r in p[p["s5_id"].isin(cur) & ~p["s5_id"].isin(ids)].iterrows()]
    n_tr = len(outs)
    checks = [
        {"label": "9 בסגל (8 שחקנים + מאמן)", "ok": len(pl) == 8 and len(coach) == 1, "detail": f"{len(pl)} שחקנים, {len(coach)} מאמנים"},
        {"label": "תקציב", "ok": bool(d["price_m"].sum() <= O.BUDGET + 1e-9), "detail": f"{d['price_m'].sum():.0f}M מתוך 100M"},
        {"label": "עמדות (חמישייה + ספסל G/F/C)", "ok": best is not None, "detail": "1–3 גארדים, 1–3 פורוורדים, 1–2 סנטרים; ספסל גארד+פורוורד+סנטר"},
        {"label": "עד 2 מכל קבוצה", "ok": bool(d.groupby("team_id").size().max() <= O.MAX_PER_TEAM) if len(d) else True, "detail": "כולל המאמן"},
        {"label": "חילופים", "ok": n_tr <= tr, "detail": f"{n_tr} מתוך {tr}"},
    ]
    if best is None:
        lineup = [dict(player_row(r), role="ספסל", new=int(r["s5_id"] not in cur)) for _, r in d.iterrows()]
        return {"status": "invalid", "total": None, "lineup": lineup, "out": outs, "checks": checks, "budget": float(d["price_m"].sum()), "transfers": n_tr}
    tot, st, bn, c = best
    roles = {int(x): ("קפטן" if int(x) == c else "חמישייה") for x in st["s5_id"]}
    roles.update({int(x): "ספסל" for x in bn["s5_id"]}); roles.update({int(x): "מאמן" for x in coach["s5_id"]})
    lineup = [dict(player_row(r), role=roles[int(r["s5_id"])], new=int(r["s5_id"] not in cur)) for _, r in d.iterrows()]
    order = {"קפטן": 0, "חמישייה": 1, "ספסל": 2, "מאמן": 3}; lineup.sort(key=lambda x: order[x["role"]])
    vice = max(((float(x["pred"]), int(x["s5_id"])) for _, x in st.iterrows() if int(x["s5_id"]) != c), default=(0, None))[1]
    return {"status": "ok" if all(x["ok"] for x in checks) else "rules", "total": round(tot, 1), "lineup": lineup, "out": outs, "vice": vice,
            "checks": checks, "budget": float(d["price_m"].sum()), "transfers": n_tr}


def sim(q):
    import league_sim
    return league_sim.simulate()


def learning(q):
    f = os.path.join(D, "learning.json")
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {"rounds": []}


def planner(q):
    """Season planner: fixture difficulty for your squad over the next 12 rounds, double weeks, bonus rounds."""
    team = q.get("team", ["TP8"])[0]; p = load_pred(); sq = squads()
    ids = [int(x) for x in str(sq.loc[sq["team"] == team, "s5_ids"].iloc[0]).split(",")]
    g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
    rs = [x for x in g if x["phaseType"]["code"] == "RS"]
    r0 = min(x["round"] for x in rs if not x["played"]); rounds = [r for r in range(r0, min(r0 + 12, 39))]
    fx, rdate = {}, {}
    for x in rs:
        if x["round"] in rounds:
            h, a = x["local"]["club"]["code"], x["road"]["club"]["code"]
            fx[(x["round"], h)] = (a, 1); fx[(x["round"], a)] = (h, 0)
            d = dt.date.fromisoformat(x["utcDate"][:10]); rdate[x["round"]] = min(rdate.get(x["round"], d), d)
    wk = {}
    for r, d in rdate.items():
        wk.setdefault(d.isocalendar()[:2], []).append(r)
    double = {r for v in wk.values() if len(v) > 1 for r in v}
    pg = pd.read_csv(os.path.join(D, "player_games_E2026.csv"))
    pg = pg[pg["minutes"] > 0]
    allowed = pg.groupby(["game_code", "opponent"])["s5_pts"].sum().groupby("opponent").mean()
    soft = (allowed / allowed.mean()).to_dict()                      # >1 = gives up more fantasy points
    tg = pg.drop_duplicates(["game_code", "team"]); margin = (tg["team_score"] - tg["opp_score"]).groupby(tg["team"]).mean()
    pi = p.drop_duplicates("s5_id").set_index("s5_id")
    rows = []
    for sid in ids:
        if sid not in pi.index:
            continue
        r = pi.loc[sid]; base = float(r["pred"]) if r["pred"] > 0 else 0.0
        cells = []
        for rn in rounds:
            o = fx.get((rn, r["team"]))
            if not o:
                cells.append(None); continue
            opp, home = o
            if r["position"] == "Coach":
                m = 0.49 * (margin.get(r["team"], 0) - margin.get(opp, 0)) + (3.9 if home else -3.9)
                f = max(0.5, min(1.5, 1 + m / 20)); val = round(m + (5 if m > 0 else -5), 1)
            else:
                f = float(soft.get(opp, 1.0)) * (1.03 if home else 0.97); val = round(base * f, 1)
            cells.append({"round": rn, "opp": TEAM_EN.get(opp, opp), "home": home, "f": round(f, 3), "val": val})
        rows.append({"id": int(sid), "name": name_en(r), "pos": r["position"], "team": TEAM_EN.get(r["team"], r["team"]), "cells": cells})
    tot = {rn: round(sum(c["val"] for rw in rows for c in rw["cells"] if c and c["round"] == rn), 1) for rn in rounds}
    bp = os.path.join(D, "bonus_plan.csv")
    bonus_top = []
    if os.path.exists(bp):
        b = pd.read_csv(bp); bonus_top = [int(x) for x in b.sort_values("stack_gain", ascending=False)["round"].head(3)]
    srt = sorted(rounds, key=lambda rn: tot[rn])
    tips = []
    if srt:
        tips.append(f"Hardest stretch for your squad: round {srt[0]} – a good week to spend transfers")
        tips.append(f"Easiest: round {srt[-1]} – your squad's fixtures are soft; consider the captain bonuses there")
    if double:
        tips.append("Double-round weeks: " + ", ".join(str(r) for r in sorted(double)) + " – transfers happen the same morning; plan players who play twice")
    if bonus_top:
        tips.append("Best bonus rounds (triple + double captain): " + ", ".join(str(r) for r in bonus_top))
    return {"team": team, "rounds": rounds, "dates": {r: rdate[r].isoformat() for r in rounds if r in rdate}, "double": sorted(double),
            "rows": rows, "totals": tot, "bonus": bonus_top, "tips": tips}


def radar(q):
    """Rival radar: what the leader is likely to sell and buy this round, and what it means for you."""
    team = q.get("team", ["TP8"])[0]; p = load_pred(); sq = squads()
    rv = os.path.join(D, "rivals.csv")
    if not os.path.exists(rv):
        return {"rival": None}
    r = pd.read_csv(rv); r = r[r["above_of"].astype(str).str.split(",").apply(lambda a: team in a)]
    if r.empty:
        return {"rival": None}
    top = r.sort_values("total", ascending=False).iloc[0]
    rid = [int(x) for x in str(top["s5_ids"]).split(",")]
    mine = set(int(x) for x in str(sq.loc[sq["team"] == team, "s5_ids"].iloc[0]).split(","))
    pi = p.drop_duplicates("s5_id").set_index("s5_id")
    squad = [pi.loc[i] for i in rid if i in pi.index]
    # likely sells: injured/doubtful, weak expected points, or a coach expected to lose
    sells = []
    for x in squad:
        why = None
        if isinstance(x.get("injury"), str) and x["injury"] in ("OUT", "GTD"):
            why = "injury report"
        elif x["position"] == "Coach" and x["pred"] < 0:
            why = "his team is expected to lose"
        elif x["position"] != "Coach" and x["pred"] < 9 and float(x["price_m"]) > 5:
            why = "low expected points"
        if why:
            sells.append({"name": name_en(x), "pos": x["position"], "pred": round(float(x["pred"]), 1), "why": why, "price": float(x["price_m"])})
    sells = sorted(sells, key=lambda z: z["pred"])[:3]
    free = 100 - sum(float(x["price_m"]) for x in squad)
    buys = []
    for z in sells:
        pos, budget = z["pos"], free + z["price"]          # one-for-one swap
        c = p[(p["position"] == pos) & (~p["s5_id"].isin(rid)) & (p["price_m"] <= budget) & (p["pred"] > 0) & p["el_player"].notna() | ((p["position"] == pos) & (pos == "Coach") & (~p["s5_id"].isin(rid)) & (p["price_m"] <= budget))].copy()
        c = c[~c["s5_id"].isin([b.get("id") for b in buys])]
        c["score"] = c["pred"] * (1 + 0.5 * c["own"].fillna(0)) if "own" in c.columns else c["pred"]
        for _, y in c.sort_values("score", ascending=False).head(2).iterrows():
            buys.append({"id": int(y["s5_id"]), "for": z["name"], "name": name_en(y), "pos": pos, "pred": round(float(y["pred"]), 1), "price": float(y["price_m"]),
                         "own": None if pd.isna(y.get("own")) else round(float(y["own"]), 3), "you_have": int(y["s5_id"]) in mine})
    shared = [name_en(pi.loc[i]) for i in rid if i in mine and i in pi.index]
    cap = pi.loc[int(top["captain"])] if int(top["captain"]) in pi.index else None
    notes = []
    for b in buys[:3]:
        notes.append(f"If {top['team']} buys {b['name']} ({b['pred']}), " + ("you already have him – that move won't gain on you." if b["you_have"] else "owning him too would neutralise it."))
    return {"rival": top["team"], "total": int(top["total"]), "read_on": top.get("read_on"), "captain": name_en(cap) if cap is not None else None,
            "sells": sells, "buys": buys, "shared": shared, "notes": notes,
            "bonuses_used": None if pd.isna(top.get("bonuses_used")) else str(top.get("bonuses_used"))}


def recap(q):
    f = sorted(glob.glob(os.path.join(UI, "recaps", "round*.json")), key=lambda x: int(re.findall(r"\d+", os.path.basename(x))[0]))
    return json.load(open(f[-1], encoding="utf-8")) if f else {}


def bonus(q):
    return json.loads(pd.read_csv(os.path.join(D, "bonus_plan.csv")).to_json(orient="records", force_ascii=False))


def league(q):
    f = sorted(glob.glob(os.path.join(HERE, "..", "materials", "friends-league-*.md")))
    rows = []
    if f:
        for line in open(f[-1], encoding="utf-8"):
            c = [x.strip().strip("*") for x in line.strip().strip("|").split("|")]
            if len(c) == 5 and c[0].isdigit():
                rows.append({"pos": int(c[0]), "team": c[1], "user": c[2], "pts": int(c[3].replace(",", "")), "gap": c[4]})
    return rows


def done_this_round(team):
    """the squad you saved for the current round (after 'I made the changes'), or None"""
    f = os.path.join(D, "squad_history.csv")
    if not os.path.exists(f):
        return None
    h = pd.read_csv(f); rnd = round_info()["round"]
    r = h[(h["round"] == rnd) & (h["team"] == team)]
    if r.empty:
        return None
    r = r.iloc[-1]; roles = {}
    try:
        roles = json.loads(r["roles"]) if "roles" in r and isinstance(r["roles"], str) else {}
    except Exception:
        pass
    return {"round": int(rnd), "ids": [int(x) for x in str(r["s5_ids"]).split(",")], "saved": r["saved"],
            "roles": {int(k): v for k, v in roles.items() if str(k).lstrip("-").isdigit()}, "vice": int(roles["_vice"]) if roles.get("_vice") else None}


def my_team(q):
    """your saved lineup for this round (home screen after the transfers): saved roles, or the best arrangement of the saved 9"""
    team = q.get("team", ["TP8"])[0]; d = done_this_round(team)
    if not d:
        return {"done": False}
    p = load_pred(); a = O.solve(p, d["ids"], 0, 0.0)[0]
    he = {"captain": "קפטן", "starter": "חמישייה", "bench": "ספסל", "coach": "מאמן"}
    if d["roles"] and len(d["roles"]) == len(d["ids"]):
        a = a.assign(role=a["s5_id"].map(lambda i: he.get(d["roles"].get(int(i)), None))).dropna(subset=["role"])
    vice = d.get("vice") or vice_of(a)
    rows = [dict(player_row(r), role=r["role"]) for _, r in a.iterrows()]
    return {"done": True, "round": d["round"], "saved": d["saved"], "lineup": rows, "vice": vice, "roles_saved": bool(d["roles"]),
            "exp": round(float((a["pred"] * a["role"].map(MULT)).sum()), 1)}


def state(q):
    sq = squads(); p = load_pred(); names = p.set_index("s5_id")["name"].to_dict()
    pm = os.path.getmtime(os.path.join(D, "predictions_next.csv"))
    return {"round": round_info(), "squads": [{"team": r["team"], "ids": [int(x) for x in str(r["s5_ids"]).split(",")], "note": r.get("note"), "updated": r.get("updated"),
            "names": [names.get(int(x), x) for x in str(r["s5_ids"]).split(",")]} for _, r in sq.iterrows()],
            "updated": dt.datetime.fromtimestamp(pm).isoformat(timespec="minutes")}


def mc_either(p, l23, l8, field, need23, need8, n=4000, seed=7):
    """Monte Carlo with shared player outcomes: P(TP23 gains need23 OR TP8 gains need8 on a national leader), averaged over the top 10"""
    import numpy as np
    pi = p.drop_duplicates("s5_id").set_index("s5_id")
    ids = sorted(set(l23["s5_id"]) | set(l8["s5_id"]) | {int(x) for f in field for x in f["lineup"]["s5_id"]})
    ids = [i for i in ids if i in pi.index]; ix = {i: k for k, i in enumerate(ids)}
    mu = np.array([float(pi.at[i, "pred"]) for i in ids])
    sd = np.array([12.1 if pi.at[i, "position"] == "Coach" else ((float(pi.at[i, "high"]) - float(pi.at[i, "low"])) / 2.56 if pd.notna(pi.at[i, "high"]) and pd.notna(pi.at[i, "low"]) else 0.45 * max(float(pi.at[i, "pred"]), 4)) for i in ids])
    X = np.random.default_rng(seed).normal(mu, sd, size=(n, len(ids)))
    def score(l):
        w = np.zeros(len(ids))
        for sid, role in zip(l["s5_id"], l["role"]):
            if sid in ix: w[ix[sid]] += MULT[role]
        return X @ w
    a, b = score(l23), score(l8)
    ea, eb, eit = [], [], []
    for f in field:
        s = score(f["lineup"]); ga, gb = a - s >= need23, b - s >= need8
        ea.append(ga.mean()); eb.append(gb.mean()); eit.append((ga | gb).mean())
    return float(np.mean(ea)), float(np.mean(eb)), float(np.mean(eit))


def title_race(q):
    """Operation Champion: both teams in title mode; picks TP8's captain so the PAIR has the best chance that at least one gains ground"""
    import national as N
    tg = N.targets(); tr23 = q.get("tr23", ["3"])[0]; tr8 = q.get("tr8", ["3"])[0]
    base = {"goal": ["title"], "smart": ["1"], "avoid": ["1"], "rivals": ["0"]}
    r23 = recommend(dict(base, team=["TP23"], tr=[tr23]))
    cap23 = next(x["id"] for x in r23["lineup"] if x["role"] == "קפטן")
    opts = [("same captain allowed", recommend(dict(base, team=["TP8"], tr=[tr8]))),
            ("different captain", recommend(dict(base, team=["TP8"], tr=[tr8], nocap=[str(cap23)])))]
    p = load_pred(); e = N.eo()
    p = p.drop(columns=[c for c in ("own",) if c in p.columns]).merge(e[["s5_id", "own_top100"]].rename(columns={"own_top100": "own"}), on="s5_id", how="left")
    field = national_field(p)
    tol = lambda r: pd.DataFrame([{"s5_id": x["id"], "role": x["role"]} for x in r["lineup"]])
    best = None
    for label, r8 in opts:
        if r8.get("status") != "ok":
            continue
        pa, pb, pe = mc_either(p, tol(r23), tol(r8), field, tg["teams"]["TP23"]["need_per_round"], tg["teams"]["TP8"]["need_per_round"])
        row = {"option": label, "p_tp23": round(pa, 3), "p_tp8": round(pb, 3), "either": round(pe, 3), "r8": r8}
        if best is None or row["either"] > best["either"] + 0.005:
            best = row
    cap = lambda r: next((x["name_en"] for x in r["lineup"] if x["role"] == "קפטן"), None)
    r8 = best["r8"]
    return {"after_round": tg["after_round"], "rounds_left": tg["rounds_left"], "chosen": best["option"],
            "TP23": {"exp": r23["rec"], "captain": cap(r23), "p_round": best["p_tp23"], "need": tg["teams"]["TP23"]["need_per_round"], "gap": tg["teams"]["TP23"]["gap_1st"], "pos": tg["teams"]["TP23"]["pos"]},
            "TP8": {"exp": r8["rec"], "captain": cap(r8), "p_round": best["p_tp8"], "need": tg["teams"]["TP8"]["need_per_round"], "gap": tg["teams"]["TP8"]["gap_1st"], "pos": tg["teams"]["TP8"]["pos"],
                    "moves_in": [x["name_en"] for x in r8["lineup"] if x["new"]], "moves_out": [x["name_en"] for x in r8["out"]]},
            "either": best["either"], "overlap": len({x["id"] for x in r23["lineup"]} & {x["id"] for x in r8["lineup"]})}


def ghost_api(q):
    """Ghost of #1: the national leader's likely lineup vs yours, the swing players, and the live score when games are on"""
    import ghost as G
    team = q.get("team", ["TP8"])[0]; p = load_pred()
    rnd = int(q.get("round", [round_info()["round"]])[0])
    sq = squads(); ids = [int(x) for x in str(sq.loc[sq["team"] == team, "s5_ids"].iloc[0]).split(",")]
    L, gh = G.ghost_lineup(p); mine = G.arrange(p, ids)
    dn = done_this_round(team); he = {"captain": "קפטן", "starter": "חמישייה", "bench": "ספסל", "coach": "מאמן"}
    if dn and dn["roles"] and len(dn["roles"]) == len(dn["ids"]):
        mine = G.arrange(p, dn["ids"]); mine = mine.assign(role=mine["s5_id"].map(lambda i: he.get(dn["roles"].get(int(i))))).dropna(subset=["role"])
    me, him = G.score_lineup(mine, p, rnd, name_en), G.score_lineup(gh, p, rnd, name_en)
    cap = lambda l: name_en(l[l["role"] == "קפטן"].iloc[0])
    gh_in = [name_en(r) for _, r in gh.iterrows() if int(r["s5_id"]) not in set(L["ids"])]
    import national as N
    df, _ = N.load(); top = df[df["pos"] <= 100]
    t100_pace = round(float(top["round_pts"].mean()), 1)  # what the top 100 scored last round (pace to keep up)
    left = lambda x: sum(1 for r_ in x["rows"] if r_["status"] != "final" and r_["role"] != "coach")
    safety = {"top100_pace": t100_pace, "beat_ghost": him["proj"], "you_left": left(me), "ghost_left": left(him),
              "need_more_vs_pace": round(max(0.0, t100_pace - me["live"]), 1), "need_more_vs_ghost": round(max(0.0, him["proj"] - me["live"]), 1)}
    return {"round": rnd, "team": team, "leader_total": L["total"], "snapshot_after": L["after_round"], "safety": safety,
            "me": dict(me, captain=cap(mine)), "ghost": dict(him, captain=cap(gh), likely_buys=gh_in),
            "swing": G.swing(mine, gh, p, name_en)[:10], "gap_exp": round(me["exp"] - him["exp"], 1),
            "gap_live": round(me["live"] - him["live"], 1), "gap_proj": round(me["proj"] - him["proj"], 1)}


GET = {"/api/myteam": my_team, "/api/ghost": ghost_api, "/api/title": title_race, "/api/state": state, "/api/recommend": recommend, "/api/evaluate": evaluate, "/api/sim": sim, "/api/recap": recap, "/api/planner": planner, "/api/radar": radar, "/api/intro": lambda q: music_intro(), "/api/intro_stop": lambda q: music_stop(), "/api/learning": learning, "/api/players": players, "/api/form": player_form,
       "/api/injuries": injuries, "/api/bonus": bonus, "/api/league": league}


VOICE = os.environ.get("CV_VOICE", "Daniel (Enhanced)")
INTRO_TRACK = os.environ.get("CV_INTRO_TRACK", "Should I Stay or Should I Go")


def music_stop():
    """Esc in the app: pause the intro song if it is playing"""
    subprocess.run(["osascript", "-e", 'tell application "Music" to if player state is playing then pause'], capture_output=True, timeout=10)
    return {"ok": True}


def music_intro(seconds=7):
    """Plays your intro song in the Music app (your own library, e.g. Apple Music), then fades out and pauses."""
    import threading, time
    esc = INTRO_TRACK.replace('"', '\\"')
    start = f'''tell application "Music"
  set t to (first track of library playlist 1 whose name contains "{esc}")
  set oldVol to sound volume
  set sound volume to 75
  play t
  return oldVol
end tell'''
    r = subprocess.run(["osascript", "-e", start], capture_output=True, text=True, timeout=15)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "Music app did not start the track")
    old = int((r.stdout or "60").strip() or 60)

    def fade():
        time.sleep(seconds)
        subprocess.run(["osascript", "-e", f'''tell application "Music"
  repeat with v from 75 to 5 by -10
    set sound volume to v
    delay 0.08
  end repeat
  pause
  set sound volume to {old}
end tell'''], capture_output=True, timeout=15)
    threading.Thread(target=fade, daemon=True).start()
    return {"ok": True, "track": INTRO_TRACK, "seconds": seconds}


VOICE_FX = "jarvis-v3"
VOICE_RATE, NAME_RATE = 188, 178  # names a touch slower  # tuning notes: ../research.md part G


def jarvis_fx(wav_in, wav_out):
    """Light 'AI butler' colour on Daniel: low-cut, faint doubled sheen, small room, gentle level"""
    import wave, numpy as np
    with wave.open(wav_in) as w:
        sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    y = np.zeros_like(x); a = 0.985  # one-pole high-pass ~100 Hz: thinner, cleaner 'speaker' tone
    prev_x = prev_y = 0.0
    for i in range(len(x)):
        prev_y = a * (prev_y + x[i] - prev_x); prev_x = x[i]; y[i] = prev_y
    out = y.copy()
    def d(ms): return int(sr * ms / 1000)
    for ms, g in ((9, 0.22), (31, 0.10), (47, 0.07)):  # doubling sheen + two short reflections
        k = d(ms); out[k:] += g * y[:-k]
    tail = np.zeros(d(120), dtype=np.float32); out = np.concatenate([out, tail])
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.82
    with wave.open(wav_out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((out * 32767).astype(np.int16).tobytes())


def pronounce(text, slow=False):
    """players and coaches said the way they say their own names (data/pronounce.json, longest match first)"""
    import re
    try:
        d = {k: v for k, v in json.load(open(os.path.join(D, "pronounce.json"), encoding="utf-8")).items() if not k.startswith("_")}
    except Exception:
        return text
    for k in sorted(d, key=len, reverse=True):
        text = re.sub(r"(?<![\w-])" + re.escape(k) + r"(?![\w-])", lambda m, v=d[k]: (f"[[rate {NAME_RATE}]] {v} [[rate {VOICE_RATE}]]" if slow else v), text, flags=re.I)
    return text


def jarvis_text(text):
    """Measured delivery: native name pronunciations, a beat after each sentence and before 'sir'"""
    import re
    text = pronounce(text, slow=True)
    t = re.sub(r"([.!?])\s+", r"\1 [[slnc 170]] ", text)
    t = re.sub(r",\s+sir\b", r", [[slnc 70]] sir", t)
    return t


def mac_speak(text):
    """macOS `say` (Daniel Enhanced) + Jarvis tuning; cached by text"""
    import hashlib, tempfile
    text = text[:1200]
    h = hashlib.md5((VOICE + VOICE_FX + pronounce(text)).encode()).hexdigest()[:16]
    d = os.path.join(tempfile.gettempdir(), "cv_voice"); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, h + ".m4a")
    if not os.path.exists(out):
        raw, fx = os.path.join(d, h + "_raw.wav"), os.path.join(d, h + ".wav")
        subprocess.run(["say", "-v", VOICE, "-r", str(VOICE_RATE), "--file-format=WAVE", "--data-format=LEI16@22050", "-o", raw, jarvis_text(text)], check=True, timeout=60)
        try:
            jarvis_fx(raw, fx)
        except Exception:  # noqa – fall back to the plain voice
            fx = raw
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", fx, out], check=True, timeout=60)
        for f in (raw, fx):
            if os.path.exists(f): os.remove(f)
    return open(out, "rb").read()


class H(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # always serve the latest UI files
        super().end_headers()

    def __init__(self, *a, **k):
        super().__init__(*a, directory=UI, **k)

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False, default=lambda o: None).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/speak":  # the Mac's own voice (Daniel Enhanced) → audio for the browser
            try:
                b = mac_speak(parse_qs(u.query).get("text", [""])[0])
                self.send_response(200); self.send_header("Content-Type", "audio/mp4"); self.send_header("Content-Length", str(len(b)))
                self.end_headers(); self.wfile.write(b); return
            except Exception as e:  # noqa
                return self._json({"error": str(e)}, 500)
        if u.path in GET:
            try:
                return self._json(GET[u.path](parse_qs(u.query)))
            except Exception as e:  # noqa
                return self._json({"error": str(e)}, 500)
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/snapshot":
            # read-only Sport5 snapshot pushed from the browser tab on fantasyeuroleague.sport5.co.il (text/plain, no preflight)
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8")
            try:
                meta, _, txt = raw.partition("\n")
                m = json.loads(meta); kind = m["kind"]; rnd = int(m["round"]); stamp = m.get("stamp", "")
                assert kind in ("top100", "friends") and txt.strip()
                d = os.path.join(D, "national"); os.makedirs(os.path.join(d, "snapshots"), exist_ok=True)
                f = os.path.join(d, f"{kind}_round{rnd}.txt")
                open(f, "w", encoding="utf-8").write(txt)
                open(os.path.join(d, "snapshots", f"{kind}_round{rnd}_{stamp or dt.datetime.now().strftime('%Y%m%d-%H%M')}.txt"), "w", encoding="utf-8").write(txt)
                out = {"ok": True, "file": os.path.basename(f), "lines": txt.count("\n")}
            except Exception as ex:
                out = {"ok": False, "error": str(ex)}
            b = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or b"{}") or b"{}")
        try:
            if u.path == "/api/squad":
                sq = squads()
                sq.loc[sq["team"] == body["team"], ["s5_ids", "updated"]] = [",".join(str(int(x)) for x in body["ids"]), dt.date.today().isoformat()]
                sq.to_csv(os.path.join(D, "squads.csv"), index=False)
                log_squad(body.get("team"), body.get("ids"), body.get("roles"))
                log_instinct(body.get("team"), body.get("ids"), body.get("note", ""))
                return self._json({"ok": True})
            if u.path == "/api/override":
                f = os.path.join(D, "overrides.csv")
                ov = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=["s5_id", "mult", "note"])
                ov = ov[ov["s5_id"] != int(body["id"])]
                if body.get("mult") is not None and float(body["mult"]) != 1.0:
                    ov = pd.concat([ov, pd.DataFrame([{"s5_id": int(body["id"]), "mult": float(body["mult"]), "note": body.get("note", "")}])])
                ov.to_csv(f, index=False)
                return self._json({"ok": True})
            if u.path == "/api/refresh":
                r = subprocess.run(["bash", "run_round.sh"], cwd=HERE, capture_output=True, text=True, timeout=900)
                return self._json({"ok": r.returncode == 0, "log": (r.stdout + r.stderr)[-2000:]})
        except Exception as e:  # noqa
            return self._json({"error": str(e)}, 500)
        self._json({"error": "unknown"}, 404)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8502))
    print(f"Court Vision → http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
