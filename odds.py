"""Court Vision – bookmaker odds (The Odds API, sport key basketball_euroleague).
Market point spread = the best public estimate of the final margin (→ coach picks),
market total + spread = each team's implied points (→ small pace/scoring adjustment for its players).
Key: data/odds_api_key.txt (not in git). Without a key everything falls back to the model.
Usage: python3 odds.py [round]   → data/odds/odds_round<N>.csv
"""
import datetime as dt, json, os, re, statistics as st, subprocess, sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "data")
KEYF = os.path.join(D, "odds_api_key.txt")
URL = "https://api.the-odds-api.com/v4/sports/basketball_euroleague/odds?regions=eu&markets=h2h,spreads,totals&oddsFormat=decimal&apiKey={key}"


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    for w in ("basketball", "bc", "kk", "fc", "sk", "pbc", "bk", "b.c.", "club"):
        s = re.sub(r"\b" + re.escape(w) + r"\b", " ", s)
    return re.sub(r"[^a-z ]", "", s).strip()


def club_names():
    g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
    out = {}
    for x in g:
        for k in ("local", "road"):
            c = x[k]["club"]
            out[c["code"]] = {norm(c["name"]), norm(c["abbreviatedName"])}
    # common bookmaker spellings
    extra = {"ULK": {"fenerbahce", "fenerbahce beko"}, "IST": {"anadolu efes", "efes"}, "RED": {"crvena zvezda", "red star", "red star belgrade"},
             "PAR": {"partizan", "partizan belgrade"}, "TEL": {"maccabi tel aviv", "maccabi"}, "HTA": {"hapoel tel aviv"},
             "MAD": {"real madrid"}, "BAR": {"barcelona"}, "PAN": {"panathinaikos"}, "OLY": {"olympiacos", "olympiakos"},
             "MUN": {"bayern munich", "bayern"}, "MIL": {"olimpia milano", "milan", "armani milan"}, "VIR": {"virtus bologna"},
             "ZAL": {"zalgiris", "zalgiris kaunas"}, "BAS": {"baskonia", "saski baskonia"}, "PAM": {"valencia"}, "ASV": {"asvel", "ldlc asvel"},
             "PRS": {"paris"}, "DUB": {"dubai"}, "BES": {"besiktas"}, "MCO": {"monaco", "as monaco"}}
    for k, v in extra.items():
        out.setdefault(k, set()).update(v)
    return out


def code_for(name, names):
    n = norm(name)
    for code, vs in names.items():
        if n in vs:
            return code
    for code, vs in names.items():  # partial match ("Maccabi Playtika Tel Aviv")
        if any(v and (v in n or n in v) for v in vs):
            return code
    # token overlap on distinctive words ("Virtus Segafredo Bologna" ~ "virtus bologna", "KK Partizan NIS" ~ "partizan")
    common = {"tel", "aviv", "basket", "real", "as", "j", "k", "sk", "fc"}
    toks = set(n.split()) - common
    best = max(names.items(), key=lambda kv: max(len(toks & (set(v.split()) - common)) for v in kv[1]) if kv[1] else 0)
    if max(len(toks & (set(v.split()) - common)) for v in best[1]) >= 1:
        return best[0]
    return None


def fetch():
    if not os.path.exists(KEYF):
        return None
    cache = os.path.join(D, "odds", f"raw_{dt.date.today()}.json")
    if os.path.exists(cache):  # one API call per day (each call uses ~3 of the free monthly credits)
        return json.load(open(cache))
    key = open(KEYF).read().strip()
    r = subprocess.run(["curl", "-s", "-m", "30", URL.format(key=key)], capture_output=True, text=True)
    data = json.loads(r.stdout or "[]")
    if isinstance(data, dict):  # error message from the API
        print("odds API:", data.get("message", data)); return None
    os.makedirs(os.path.join(D, "odds"), exist_ok=True)
    json.dump(data, open(os.path.join(D, "odds", f"raw_{dt.date.today()}.json"), "w"), indent=1)
    return data


def parse(events, names=None):
    names = names or club_names(); rows = []
    for e in events:
        h, a = code_for(e["home_team"], names), code_for(e["away_team"], names)
        if not h or not a:
            print("unmatched:", e["home_team"], "-", e["away_team"]); continue
        spreads, totals, ph = [], [], []
        for b in e.get("bookmakers", []):
            for m in b.get("markets", []):
                oc = {o["name"]: o for o in m["outcomes"]}
                if m["key"] == "spreads" and e["home_team"] in oc and "point" in oc[e["home_team"]]:
                    spreads.append(-float(oc[e["home_team"]]["point"]))
                elif m["key"] == "totals" and "Over" in oc:
                    totals.append(float(oc["Over"]["point"]))
                elif m["key"] == "h2h" and e["home_team"] in oc and e["away_team"] in oc:
                    ih, ia = 1 / float(oc[e["home_team"]]["price"]), 1 / float(oc[e["away_team"]]["price"])
                    ph.append(ih / (ih + ia))
        if not spreads and not ph:
            continue
        margin = st.median(spreads) if spreads else None
        total = st.median(totals) if totals else None
        p_home = st.median(ph) if ph else None
        for team, opp, home, sign in ((h, a, 1, 1), (a, h, 0, -1)):
            mg = None if margin is None else sign * margin
            rows.append({"team": team, "opponent": opp, "home": home, "commence": e["commence_time"], "exp_margin": mg, "exp_total": total,
                         "implied_pts": None if total is None or mg is None else round((total + mg) / 2, 1),
                         "p_win": None if p_home is None else round(p_home if home else 1 - p_home, 3), "books": len(e.get("bookmakers", []))})
    return pd.DataFrame(rows)


def for_round(rnd):
    g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
    games = {(x["local"]["club"]["code"], x["road"]["club"]["code"]) for x in g if x["phaseType"]["code"] == "RS" and x["round"] == rnd}
    ev = fetch()
    if ev is None:
        return None
    df = parse(ev)
    if df.empty:
        return df
    df = df[[(r.team, r.opponent) in games or (r.opponent, r.team) in games for r in df.itertuples()]]
    df.to_csv(os.path.join(D, "odds", f"odds_round{rnd}.csv"), index=False)
    return df


if __name__ == "__main__":
    if len(sys.argv) > 1:
        rnd = int(sys.argv[1])
    else:
        g = json.load(open(os.path.join(D, "raw_v3", "E2026", "_games.json"), encoding="utf-8"))["data"]
        rnd = min(x["round"] for x in g if x["phaseType"]["code"] == "RS" and not x["played"])
    for r in (rnd, rnd + 1, rnd + 2):  # this round + the planning horizon
        df = for_round(r)
        if df is None:
            print("no API key (data/odds_api_key.txt) – skipped"); break
        print(f"round {r}: {len(df)} team-games with odds")
