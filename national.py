"""National race (Operation Champion): reads the latest data/national/top100_round*.txt (read-only snapshot of Sport5's
national table + the top-100 squads) and gives effective ownership (EO) and the title targets for TP23 / TP8."""
import glob, json, os, re
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data", "national")
MY = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")))["my_teams"] if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")) else {}
TOTAL_ROUNDS = 38


def latest(kind="top100", n=1):
    fs = sorted(glob.glob(os.path.join(D, f"{kind}_round*.txt")), key=lambda f: int(re.findall(r"round(\d+)", f)[0]))
    return (fs[-1] if fs else None) if n == 1 else fs[-n:]


def load(f=None, kind="top100"):
    f = f or latest(kind)
    if not f:
        return None, None
    rows = []
    for l in open(f, encoding="utf-8"):
        if not l[:1].isdigit():
            continue
        u, pos, tot, rs, cap, vice, bon, ids = l.strip().split("|")[:8]
        rows.append({"user_id": int(u), "pos": int(pos), "total": int(tot), "round_pts": int(rs or 0), "captain": int(cap), "vice": int(vice),
                     "bonuses": [b for b in bon.split(";") if b], "ids": [int(x.rstrip("r")) for x in ids.split(",") if x],
                     "bench": [int(x[:-1]) for x in ids.split(",") if x.endswith("r")]})
    return pd.DataFrame(rows), int(re.findall(r"round(\d+)", f)[0])


def eo_sample(kind="friends", exclude=MY.values()):
    """EO in another sample: 'friends' (friends league, without my two teams) – same definition as eo()"""
    df, _ = load(kind=kind)
    if df is None:
        return pd.DataFrame(columns=["s5_id", "own", "cap", "eo"])
    df = df[~df["user_id"].isin(list(exclude))]; n = len(df)
    own = pd.Series([i for ids in df["ids"] for i in ids]).value_counts() / n
    cap = df["captain"].value_counts() / n
    out = pd.DataFrame({"own": own}).join(pd.DataFrame({"cap": cap}), how="outer").fillna(0.0)
    out["eo"] = out["own"] + out["cap"]
    return out.rename_axis("s5_id").reset_index()


def trend():
    """ownership movers in the top 100 between the last two snapshots (who the crowd is buying / selling)"""
    fs = latest("top100", 2)
    if len(fs) < 2:
        return None
    a, ra = load(fs[0]); b, rb = load(fs[1])
    def own(df):
        t = df[df["pos"] <= 100]; return pd.Series([i for ids in t["ids"] for i in ids]).value_counts() / len(t)
    oa, ob = own(a), own(b); d = (ob.reindex(oa.index.union(ob.index)).fillna(0) - oa.reindex(oa.index.union(ob.index)).fillna(0))
    return {"from_round": ra, "to_round": rb, "risers": d.sort_values(ascending=False).head(8).round(2).to_dict(), "fallers": d.sort_values().head(8).round(2).to_dict()}


def eo():
    """own = share of the top 100 holding the player; cap = share captaining him; eo = own + cap (a captain counts twice)"""
    df, _ = load()
    if df is None:
        return pd.DataFrame(columns=["s5_id", "own_top100", "cap_top100", "eo_top100"])
    top = df[df["pos"] <= 100]; n = len(top)
    own = pd.Series([i for ids in top["ids"] for i in ids]).value_counts() / n
    cap = top["captain"].value_counts() / n
    out = pd.DataFrame({"own_top100": own}).join(pd.DataFrame({"cap_top100": cap}), how="outer").fillna(0.0)
    out["eo_top100"] = out["own_top100"] + out["cap_top100"]
    return out.rename_axis("s5_id").reset_index()


def targets():
    df, rnd = load()
    if df is None:
        return None
    top = df[df["pos"] <= 100]; left = TOTAL_ROUNDS - rnd
    lead = int(top["total"].max()); t10 = int(top.nsmallest(10, "pos")["total"].min()); t100 = int(top["total"].min())
    out = {"after_round": rnd, "rounds_left": left, "leader": lead, "top10": t10, "top100": t100,
           "top100_bonuses_left_avg": round(float((4 - top["bonuses"].apply(len)).mean()), 2), "teams": {}}
    for t, uid in MY.items():
        r = df[df["user_id"] == uid]
        if r.empty:
            continue
        r = r.iloc[0]
        out["teams"][t] = {"pos": int(r["pos"]), "total": int(r["total"]), "gap_1st": lead - int(r["total"]), "gap_top10": t10 - int(r["total"]),
                           "gap_top100": t100 - int(r["total"]), "need_per_round": round((lead - int(r["total"])) / max(left, 1), 1),
                           "bonuses_left": 4 - len(r["bonuses"]), "captain": int(r["captain"])}
    return out


def field_squads(k=10):
    """the k national leaders' squads (as of the snapshot) – the field TP23/TP8 must outscore"""
    df, _ = load()
    return [] if df is None else [{"user_id": int(r["user_id"]), "pos": int(r["pos"]), "total": int(r["total"]), "ids": r["ids"], "captain": int(r["captain"])}
                                  for _, r in df[df["pos"] <= 100].nsmallest(k, "pos").iterrows()]


if __name__ == "__main__":
    e = eo(); e.to_csv(os.path.join(D, "eo_latest.csv"), index=False)
    t = targets(); json.dump(t, open(os.path.join(D, "targets_latest.json"), "w"), indent=1)
    print(json.dumps(t, indent=1)); print(e.sort_values("eo_top100", ascending=False).head(10).to_string(index=False))
